# CampusHire

A clash-free, concurrency-safe **Campus Placement Interview Scheduling Platform** built with **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.0**, and **React + Vite + Tailwind CSS**.

---

## Problem
During campus placement drives, dozens or hundreds of students click **Book** on the same interview slots at the exact same moment. Naive web apps suffer from two race-condition bugs:
1. **Overbooking** — two or more students read `seats_taken < capacity` simultaneously and book the same last seat.
2. **Clashing interviews** — one student opens two tabs and books overlapping slots or two slots in the same round.

CampusHire prevents both at the **database and transaction level** — even under heavy concurrent traffic.

---

## Features

### Release 1 (Completed — Phases 1–8)
- **Authentication & RBAC:** Argon2id password hashing, 15-minute JWT access tokens kept in JS memory, 7-day HttpOnly refresh cookies with rotation + reuse detection, cross-tab serialization via Web Locks + `BroadcastChannel`, student-only public registration, and admin bootstrap script.
- **Profiles, Companies & Verification:** Students manage academic profiles; once verified, `register_no`, `branch`, `cgpa`, and `graduation_year` are locked on both server (`409 PROFILE_LOCKED`) and UI. Admins can unverify or apply audited corrections with a written reason.
- **Drives, Eligibility, Rounds & Slots:** Recruiters manage only their own company's drives, rounds, and slots. Only admins can publish drives. Eligibility rules lock after publishing (`409 ELIGIBILITY_LOCKED`). Past slots are rejected (`422 SLOT_IN_PAST`). Timestamps are stored in UTC (`TIMESTAMPTZ`) and displayed in **India Standard Time (`IST`, `Asia/Kolkata`)**.
- **Concurrency-Safe Booking Engine:** 5-minute holds, confirm, cancel (12h student cutoff), idempotency keys (`Idempotency-Key` header), lazy hold expiry inside the locked transaction, live seat counts, slot time/capacity guards, and atomic slot/drive cancellation.
- **Attendance, Results & Multi-Round Gating:** Attendance is marked only on `confirmed` bookings after `slot.start_time`. Results (`selected` / `rejected`) are set only on `attended` bookings. Round `N` requires **all** earlier rounds (`sequence < N`) to be `selected`. Admin `selected` → `rejected` overrides after later rounds are processed require `override=true` + written `reason`, preserve attended history, audit everything, and block further rounds.
- **Transactional Outbox & Audit Logs:** Notification rows (`status='pending'`) and `audit_logs` are written inside the **same database transaction** as every state change — Release 1 works with **zero** dependency on Celery or Redis.

### Release 2 (Planned — Phases 9–12)
- FIFO waitlist with Celery + Redis promotion worker
- Email delivery (Mailpit / SMTP) polling the `notifications` outbox
- Confirmed-only rescheduling in one transaction
- PDF resume upload (2 MB max, permission-checked private download), reports, audit viewer UI, login rate limiting, and Locust load testing

---

## Architecture (Release 1 Production)

```mermaid
flowchart LR
    U["Browser (Student / Recruiter / Admin)"] -->|"HTTPS"| W["Render Static Site: React SPA + /api/* rewrite"]
    W -->|"HTTPS (same-origin browser request)"| A["Render Web Service: FastAPI + Alembic on boot"]
    A -->|"SQLAlchemy 2.0 (sync) + FOR NO KEY UPDATE"| DB[("Neon PostgreSQL (TIMESTAMPTZ UTC)")]
```

Docker Compose and the existing Dockerfiles remain available for local development and the separate self-hosted Compose configuration below.

---

## Concurrency Proof: Slot Lock Experiment
On a temporary branch (`temp/no-slot-lock`, **not merged**), we removed `.with_for_update(key_share=True)` from the `slots` row lock in `hold_slot()` and ran `test_concurrency_20_students_1_seat_20_runs`:
- **Without slot lock:** **FAILED on Run 1 — 6 students booked the single 1-seat slot (`assert 6 == 1`)**.
- **With `FOR NO KEY UPDATE` slot lock (on `main`):** **PASSED all 20 runs — strictly 1 booking per run, 19 rejected with `409 SLOT_FULL`**.

---

## Local Setup (Windows PowerShell)

### 1. Environment file
```powershell
Copy-Item .env.example .env
```

### 2. Start infrastructure
```powershell
docker compose up -d
```
- PostgreSQL: `localhost:5433` (mapped from container `5432` to avoid conflicts with local Windows PostgreSQL)
- Redis: `localhost:6379` (used in Release 2)
- Mailpit UI: `http://localhost:8025` (used in Release 2)

### 3. Run the FastAPI backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
python -m scripts.create_admin --name "Placement Admin" --email admin@campushire.edu
uvicorn app.main:app --reload --port 8000
```
- API Docs: `http://localhost:8000/api/docs`
- Health Check: `http://localhost:8000/api/v1/health`

### 4. Run the React frontend
> Note: If PowerShell blocks `npm.ps1`, use `npm.cmd`.
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```
- App: `http://localhost:5173` (Vite proxies `/api` to `http://localhost:8000` so cookies stay same-site).

### 5. Optional demo data (EMPTY database only)
`seed_demo.py` **refuses to run** if any row exists in `users`.
```powershell
cd backend
$env:DEMO_PASSWORD="YourLocalDemoPassword123!"
.\.venv\Scripts\python.exe -m scripts.seed_demo
```

---

## Running Tests
Tests run against a dedicated PostgreSQL database **`campushire_test`**. `backend/tests/conftest.py` **refuses to start** if pointed at any database not ending in `_test`.

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```
Current suite: **21 tests passing** on real PostgreSQL (auth, refresh rotation/reuse detection, role checks, profile locks & admin corrections, drive ownership & eligibility, past-slot & post-publish locks, **4 concurrency tests × 20 iterations each**, and Round 1 → Round 2 → admin override).

---

## Render + Neon Deployment (Target Production Architecture)

- **Frontend:** React + JavaScript + Vite, built as a Render Static Site from `frontend/`.
- **Backend:** FastAPI, deployed as a Render Docker Web Service from `backend/`.
- **Database:** Neon PostgreSQL Free plan; Render does not provision or manage the database.
- **Preferred region:** Singapore (`singapore` on Render and `aws-ap-southeast-1` on Neon). Render Static Sites use a global CDN and do not have a selectable region. Render lists Singapore as a supported service region; Neon lists Singapore as a supported region. Confirm Singapore is selectable for a new Neon Free project during setup, because Neon documentation doesn't explicitly confirm Free-plan region availability.
- **Local development:** `docker-compose.yml`, `Dockerfile`, `backend/Dockerfile`, and `frontend/Dockerfile` remain available and unchanged.

### Configure Render and Neon
1. Create a Neon project in Singapore if that region is available for the Free plan. Copy its **direct (non-pooled)** connection string into the Render API service's `DATABASE_URL` environment variable. Keep this secret in the Render Dashboard only; do not put it in `render.yaml`, `.env.example`, or Git. The API normalizes standard `postgres://` / `postgresql://` URL schemes to psycopg 3. Use the direct URL so Alembic migrations run over a standard PostgreSQL connection.
2. Create/link the Render Blueprint. The API web service is configured for Singapore, runs the existing `backend/entrypoint.sh` (which applies existing Alembic migrations before Uvicorn starts), and expects `APP_ENV=production`, `COOKIE_SECURE=true`, `ENABLE_REDIS_CHECK=false`, a generated `JWT_SECRET_KEY`, and the frontend's exact origin in `FRONTEND_ORIGIN`.
3. The static site's `/api/*` route rewrites requests to `https://campushire-api.onrender.com/api/*`. Render supports external rewrite destinations and wildcard path forwarding. If Render assigns a different API hostname, update `destination` in `render.yaml` to match the actual backend URL before syncing. The browser continues to use the static site's URL for API requests; the following `/*` rewrite serves `index.html` for React Router paths.
4. In the Render API service environment, set `FRONTEND_ORIGIN` to the exact static-site origin, including `https://` and no trailing slash (for example, `https://campushire-web.onrender.com`). Keep the API client on its relative `/api/v1` base URL: requests then stay on the frontend origin and are rewritten to the API by Render. This preserves the existing same-site `SameSite=Lax` refresh-cookie configuration and avoids browser CORS for normal frontend requests. Verify in a deployed browser that the rewrite forwards API `Set-Cookie` and `Set-Cookie` is stored for the frontend origin; keep the exact CORS origin configured for credentialed direct requests and other clients.
5. Run the admin bootstrap script locally with a temporary environment pointing at the Neon database. Do not set the admin password on the public frontend or include it in a commit.

> **Important:** Render Free Web Services spin down after inactivity, and Neon Free compute also scales to zero. Initial API requests can be slow while services wake. Render health checks use the default TCP check in this Blueprint so repeated probes do not issue database queries that could keep Neon active. Neon Free has usage and storage limits; verify current allowances and retention in the Neon dashboard before production use.

> **Existing production resources:** This Blueprint no longer declares the old Render database or combined web service, but it does not delete either resource. Do not remove them until you have separately verified any required data is backed up and migrated. Render region cannot be changed on an existing service/database; the new API is a Singapore service.

> **Safety before Git push:** Render Blueprints can auto-sync on pushes when enabled. Keep Blueprint Auto Sync disabled until you explicitly approve a sync, and review the Blueprint change preview before applying it. This local configuration change does not create Neon resources, sync a Blueprint, modify any production resource, push to GitHub, or deploy.

### Release 1 Production Compose (Self-Hosted / VPS)
Only **3 services** run in Release 1 (`postgres`, `backend`, `web`/Caddy — no Redis, Celery, or Mailpit).
1. Copy `.env.prod.example` to `.env.prod` and set strong random `POSTGRES_PASSWORD` and `JWT_SECRET_KEY` (32+ chars).
2. Run:
   ```powershell
   docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build
   ```
3. Caddy serves the React app and proxies `/api/*` on the **same HTTPS origin**.
4. `backend/entrypoint.sh` automatically runs `alembic upgrade head` before starting `uvicorn`.
5. `COOKIE_SECURE=true` and `ENABLE_REDIS_CHECK=false` keep health checks returning `{"status":"ok","checks":{"api":"ok","database":"ok"}}`.

> **Security rule:** Never commit `.env`, `.env.prod`, passwords, or JWT secrets to Git.

---

## Known Limits (Release 1)
- Waitlist queuing and Celery promotion are not enabled yet (Release 2 Phase 9).
- Notifications are stored in PostgreSQL (`status='pending'`) and not yet emailed via SMTP (Release 2 Phase 10).
- Confirmed-only rescheduling, PDF resume uploads, reports, login rate limiting, and Locust load testing are scheduled for Release 2 (Phases 10–12). Admin audit-log review is available at `/admin/audit-logs` and is restricted server-side to admins.
