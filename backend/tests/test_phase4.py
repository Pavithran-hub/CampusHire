"""Phase 4 tests on campushire_test: student profiles, CGPA lock, companies, recruiters, verification."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.audit_log import AuditLog
from app.models.company import Company
from app.models.user import User, UserRole


def _uid() -> str:
    return uuid.uuid4().hex[:8]


def _cleanup(emails: list[str], company_names: list[str] | None = None) -> None:
    with SessionLocal() as db:
        for email in emails:
            u = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
            if u:
                db.delete(u)
        db.commit()
        for cname in company_names or []:
            c = db.execute(select(Company).where(Company.name == cname)).scalar_one_or_none()
            if c:
                db.delete(c)
        db.commit()


def _create_admin(client: TestClient, email: str, password: str = "AdminPass@123") -> str:
    with SessionLocal() as db:
        db.add(
            User(
                name="Phase4 Admin",
                email=email,
                password_hash=hash_password(password),
                role=UserRole.ADMIN.value,
                company_id=None,
            )
        )
        db.commit()
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_student_profile_upsert_and_cgpa_lock_after_verification(client: TestClient) -> None:
    tag = _uid()
    s_email = f"s-{tag}@campushire.test"
    a_email = f"a-{tag}@campushire.test"
    reg_no = f"REG-{tag.upper()}"
    try:
        s_res = client.post(
            "/api/v1/auth/register",
            json={"name": "Karthik Reddy", "email": s_email, "password": "Password@123"},
        )
        s_token = s_res.json()["access_token"]
        student_id = s_res.json()["user"]["id"]
        s_headers = {"Authorization": f"Bearer {s_token}"}

        # Before creating profile -> null
        assert client.get("/api/v1/students/me/profile", headers=s_headers).json() is None

        # Invalid CGPA (> 10) -> 422
        bad = client.put(
            "/api/v1/students/me/profile",
            headers=s_headers,
            json={"register_no": reg_no, "branch": "IT", "cgpa": 10.5, "graduation_year": 2027},
        )
        assert bad.status_code == 422

        # Create profile -> verified=False
        created = client.put(
            "/api/v1/students/me/profile",
            headers=s_headers,
            json={"register_no": reg_no, "branch": "it", "cgpa": 8.45, "graduation_year": 2027},
        )
        assert created.status_code == 200
        assert created.json()["verified"] is False
        assert created.json()["branch"] == "IT"

        # Student cannot verify self -> 403
        assert (
            client.patch(
                f"/api/v1/admin/students/{student_id}/verify",
                headers=s_headers,
                json={"verified": True},
            ).status_code
            == 403
        )

        # Admin verifies student
        a_token = _create_admin(client, a_email)
        a_headers = {"Authorization": f"Bearer {a_token}"}
        ver = client.patch(
            f"/api/v1/admin/students/{student_id}/verify",
            headers=a_headers,
            json={"verified": True},
        )
        assert ver.status_code == 200
        assert ver.json()["verified"] is True

        # Changing CGPA after verification -> 409 CGPA_LOCKED
        locked = client.put(
            "/api/v1/students/me/profile",
            headers=s_headers,
            json={"register_no": reg_no, "branch": "CSE", "cgpa": 9.1, "graduation_year": 2027},
        )
        assert locked.status_code == 409
        assert locked.json()["error"]["code"] == "CGPA_LOCKED"

        # Keeping the same CGPA still works
        same = client.put(
            "/api/v1/students/me/profile",
            headers=s_headers,
            json={"register_no": reg_no, "branch": "CSE", "cgpa": 8.45, "graduation_year": 2027},
        )
        assert same.status_code == 200
        assert same.json()["branch"] == "CSE"
    finally:
        _cleanup([s_email, a_email])


def test_admin_creates_company_and_recruiter_with_audit(client: TestClient) -> None:
    tag = _uid()
    a_email = f"adm-{tag}@campushire.test"
    r_email = f"hr-{tag}@campushire.test"
    cname = f"AcmeTech-{tag}"
    try:
        a_token = _create_admin(client, a_email)
        a_headers = {"Authorization": f"Bearer {a_token}"}

        comp = client.post(
            "/api/v1/admin/companies",
            headers=a_headers,
            json={"name": cname, "description": "Cloud engineering"},
        )
        assert comp.status_code == 201
        company_id = comp.json()["id"]

        # Duplicate company -> 409
        dup = client.post(
            "/api/v1/admin/companies",
            headers=a_headers,
            json={"name": cname, "description": "Duplicate"},
        )
        assert dup.status_code == 409

        rec = client.post(
            f"/api/v1/admin/companies/{company_id}/recruiters",
            headers=a_headers,
            json={"name": "Meera HR", "email": r_email, "password": "RecruitPass@123"},
        )
        assert rec.status_code == 201
        assert rec.json()["role"] == "recruiter"
        assert rec.json()["company_id"] == company_id

        # Recruiter can log in
        login = client.post(
            "/api/v1/auth/login",
            json={"email": r_email, "password": "RecruitPass@123"},
        )
        assert login.status_code == 200
        assert login.json()["user"]["company_id"] == company_id

        # Recruiter cannot access admin endpoints -> 403
        r_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert client.get("/api/v1/admin/companies", headers=r_headers).status_code == 403

        with SessionLocal() as db:
            actions = {
                row.action
                for row in db.execute(
                    select(AuditLog).where(AuditLog.action.in_(["admin.company_created", "admin.recruiter_created"]))
                ).scalars().all()
            }
            assert "admin.company_created" in actions
            assert "admin.recruiter_created" in actions
    finally:
        _cleanup([a_email, r_email], [cname])
