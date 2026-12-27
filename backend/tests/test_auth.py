"""Phase 3 tests against real PostgreSQL: register, login, refresh rotation, logout, roles."""

import uuid

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.auth import REFRESH_COOKIE_NAME
from app.api.deps import require_role
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.main import app
from app.models.audit_log import AuditLog
from app.models.company import Company
from app.models.refresh_token import RefreshToken
from app.models.user import User, UserRole


def _unique_email(prefix: str = "student") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@campushire.test"


def _cleanup_user(email: str) -> None:
    with SessionLocal() as db:
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if user:
            db.delete(user)
            db.commit()


def test_register_creates_student_and_rejects_role_field(client: TestClient) -> None:
    email = _unique_email("reg")
    try:
        # Attempt to escalate privilege by sending role='admin'
        bad = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Evil Student",
                "email": email,
                "password": "StrongPassword123",
                "role": "admin",
            },
        )
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == "VALIDATION_ERROR"

        # Valid registration creates student only
        ok = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Aarav Sharma",
                "email": email,
                "password": "StrongPassword123",
            },
        )
        assert ok.status_code == 201
        data = ok.json()
        assert data["user"]["role"] == "student"
        assert data["user"]["email"] == email
        assert data["access_token"]
        assert REFRESH_COOKIE_NAME in ok.cookies

        # Duplicate email is rejected with 409
        dup = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Aarav Duplicate",
                "email": email,
                "password": "StrongPassword123",
            },
        )
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "EMAIL_ALREADY_EXISTS"
    finally:
        _cleanup_user(email)


def test_login_me_and_invalid_credentials(client: TestClient) -> None:
    email = _unique_email("login")
    try:
        client.post(
            "/api/v1/auth/register",
            json={"name": "Priya Nair", "email": email, "password": "Password@123"},
        )

        # Wrong password -> 401
        wrong = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "WrongPassword"},
        )
        assert wrong.status_code == 401
        assert wrong.json()["error"]["code"] == "INVALID_CREDENTIALS"

        # Valid login -> 200 + access token + refresh cookie
        ok = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "Password@123"},
        )
        assert ok.status_code == 200
        token = ok.json()["access_token"]

        # /auth/me without token -> 401
        assert client.get("/api/v1/auth/me").status_code == 401

        # /auth/me with valid token -> 200
        me = client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert me.status_code == 200
        assert me.json()["email"] == email
        assert me.json()["role"] == "student"
    finally:
        _cleanup_user(email)


def test_refresh_rotation_and_reuse_detection(client: TestClient) -> None:
    email = _unique_email("rotate")
    try:
        reg = client.post(
            "/api/v1/auth/register",
            json={"name": "Rohan Verma", "email": email, "password": "Password@123"},
        )
        old_refresh = reg.cookies[REFRESH_COOKIE_NAME]

        # Rotate refresh token
        ref = client.post("/api/v1/auth/refresh")
        assert ref.status_code == 200
        new_refresh = ref.cookies[REFRESH_COOKIE_NAME]
        assert new_refresh != old_refresh
        assert ref.json()["access_token"]

        # Reusing the old revoked refresh token must fail with 401 and revoke all tokens
        client.cookies.set(REFRESH_COOKIE_NAME, old_refresh, path="/api/v1/auth")
        reused = client.post("/api/v1/auth/refresh")
        assert reused.status_code == 401
        assert reused.json()["error"]["code"] == "REFRESH_TOKEN_REVOKED"

        # Even the previously valid new token is now revoked due to reuse detection
        client.cookies.set(REFRESH_COOKIE_NAME, new_refresh, path="/api/v1/auth")
        after_reuse = client.post("/api/v1/auth/refresh")
        assert after_reuse.status_code == 401

        with SessionLocal() as db:
            user = db.execute(select(User).where(User.email == email)).scalar_one()
            tokens = db.execute(
                select(RefreshToken).where(RefreshToken.user_id == user.id)
            ).scalars().all()
            assert len(tokens) == 2
            assert all(t.revoked_at is not None for t in tokens)
            audits = db.execute(
                select(AuditLog).where(
                    AuditLog.actor_id == user.id,
                    AuditLog.action == "auth.refresh_token_reuse_detected",
                )
            ).scalars().all()
            assert len(audits) == 2
    finally:
        _cleanup_user(email)


def test_logout_revokes_refresh_token(client: TestClient) -> None:
    email = _unique_email("logout")
    try:
        reg = client.post(
            "/api/v1/auth/register",
            json={"name": "Ananya Iyer", "email": email, "password": "Password@123"},
        )
        refresh_cookie = reg.cookies[REFRESH_COOKIE_NAME]

        out = client.post("/api/v1/auth/logout")
        assert out.status_code == 204

        # Trying to refresh with the logged-out token fails
        client.cookies.set(REFRESH_COOKIE_NAME, refresh_cookie, path="/api/v1/auth")
        ref = client.post("/api/v1/auth/refresh")
        assert ref.status_code == 401
    finally:
        _cleanup_user(email)


def test_role_check_blocks_wrong_role() -> None:
    student_email = _unique_email("role-student")
    admin_email = _unique_email("role-admin")

    # Build a tiny test app mounting require_role to verify 403 vs 200.
    probe = FastAPI()
    from app.core.errors import register_exception_handlers

    register_exception_handlers(probe)

    @probe.get("/admin-only")
    def admin_only(user: User = Depends(require_role(UserRole.ADMIN))):
        return {"ok": True, "role": user.role}

    try:
        with SessionLocal() as db:
            db.add(
                User(
                    name="Admin Probe",
                    email=admin_email,
                    password_hash=hash_password("AdminPass@123"),
                    role=UserRole.ADMIN.value,
                    company_id=None,
                )
            )
            db.commit()

        main_client = TestClient(app)
        s_res = main_client.post(
            "/api/v1/auth/register",
            json={"name": "Student Probe", "email": student_email, "password": "StudentPass@123"},
        )
        a_res = main_client.post(
            "/api/v1/auth/login",
            json={"email": admin_email, "password": "AdminPass@123"},
        )
        s_token = s_res.json()["access_token"]
        a_token = a_res.json()["access_token"]

        probe_client = TestClient(probe)
        assert probe_client.get("/admin-only").status_code == 401
        assert (
            probe_client.get(
                "/admin-only", headers={"Authorization": f"Bearer {s_token}"}
            ).status_code
            == 403
        )
        ok = probe_client.get(
            "/admin-only", headers={"Authorization": f"Bearer {a_token}"}
        )
        assert ok.status_code == 200
        assert ok.json()["role"] == "admin"
    finally:
        _cleanup_user(student_email)
        _cleanup_user(admin_email)


def test_recruiter_requires_company_id_constraint() -> None:
    """DB CHECK constraint prevents creating a recruiter without company_id."""
    email = _unique_email("bad-recruiter")
    company_name = f"TestCo-{uuid.uuid4().hex[:8]}"
    try:
        with SessionLocal() as db:
            bad = User(
                name="No Company Recruiter",
                email=email,
                password_hash=hash_password("Pass@12345"),
                role=UserRole.RECRUITER.value,
                company_id=None,
            )
            db.add(bad)
            try:
                db.commit()
                assert False, "Expected CHECK constraint violation"
            except Exception:
                db.rollback()

            comp = Company(name=company_name, description="Demo")
            db.add(comp)
            db.flush()
            good = User(
                name="Valid Recruiter",
                email=email,
                password_hash=hash_password("Pass@12345"),
                role=UserRole.RECRUITER.value,
                company_id=comp.id,
            )
            db.add(good)
            db.commit()
            assert good.company_id == comp.id
    finally:
        _cleanup_user(email)
        with SessionLocal() as db:
            c = db.execute(select(Company).where(Company.name == company_name)).scalar_one_or_none()
            if c:
                db.delete(c)
                db.commit()
