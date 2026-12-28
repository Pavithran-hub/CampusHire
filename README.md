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
    U["Browser (Student / Recruiter / Admin)"] -->|"HTTPS (same site)"| W["Caddy (web): Static React SPA + /api/* Proxy"]
    W -->|"HTTP (internal)"| A["FastAPI (backend): Uvicorn + Alembic on boot"]
    A -->|"SQLAlchemy 2.0 (sync) + FOR NO KEY UPDATE"| DB[("PostgreSQL 16 (TIMESTAMPTZ UTC)")]
```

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

## Hosting Comparison (Release 1: Web + API + PostgreSQL)

| Option | Entry Cost | Key Specs / Limits | Trade-offs |
|---|---|---|---|
| **Render** | **$0 free tier** (or ~$13/mo paid: $7 web + $6 PG) | Free web spins down after 15m idle (750 hrs/mo). **Free Postgres (1 GB) expires 30 days after creation** (no backups). | Great for quick class demo; paid Starter needed to keep DB past 30 days. |
| **Railway** | **$5/mo Hobby base** (includes $5 usage) | Usage-based (~$10/GB RAM, ~$20/vCPU, ~$0.15/GB volume). Real app + PG typically **~$12–$15/mo**. | Smooth Docker Compose-style deploys, no 30-day DB expiry, predictable billing if capped. |
| **Fly.io** | **$5/mo free allowance** (card required) | Managed Postgres Developer ($4/mo: 256 MB, 1–5 GB, 20 conns, pauses after 15m idle, daily backups) + $1 left for a small web Machine. | Lowest-cost always-persisted DB with backups; slightly steeper CLI setup than Render/Railway. |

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
- Confirmed-only rescheduling, PDF resume uploads, reports, audit viewer UI, login rate limiting, and Locust load testing are scheduled for Release 2 (Phases 10–12).
