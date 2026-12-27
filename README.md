# CampusHire

A clash-free, concurrency-safe **Campus Placement Interview Scheduling Platform** built with FastAPI, PostgreSQL, SQLAlchemy 2.0, Celery/Redis, and React + Vite + Tailwind CSS.

## Tech Stack
- **Frontend:** React, JavaScript, Vite, React Router, TanStack Query, Axios, Tailwind CSS
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy 2.0 (sync), Alembic
- **Database:** PostgreSQL 16
- **Auth:** PyJWT + Argon2 (Phase 3)
- **Background Jobs:** Celery, Celery Beat, Redis 7
- **Email Testing:** Mailpit
- **Delivery & CI:** Docker Compose, GitHub Actions

## Local Setup (Windows PowerShell)

### 1. Environment file
```powershell
Copy-Item .env.example .env
```

### 2. Start infrastructure (PostgreSQL, Redis, Mailpit, Celery)
```powershell
docker compose up -d
```
- Mailpit Web UI: `http://localhost:8025`

### 3. Run the FastAPI backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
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
- App: `http://localhost:5173`

### 5. Run tests
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest -v
```

## Project Progress
- [x] **Phase 1:** Requirements, ER design, booking flow (approved)
- [x] **Phase 2:** Repo, Docker, database config, FastAPI & React skeleton, GitHub Actions
- [ ] **Phase 3:** Authentication and roles
