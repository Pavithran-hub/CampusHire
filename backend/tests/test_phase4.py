"""Phase 4 tests on campushire_test: student profiles, locked fields, admin corrections, companies, recruiters."""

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


def _register_student(client: TestClient, name: str, email: str) -> tuple[int, dict[str, str]]:
    res = client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": "Password@123"},
    )
    assert res.status_code == 201
    return res.json()["user"]["id"], {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_student_profile_locked_fields_admin_correction_and_unverify(client: TestClient) -> None:
    tag = _uid()
    s_email = f"s-{tag}@campushire.test"
    a_email = f"a-{tag}@campushire.test"
    reg_no = f"REG-{tag.upper()}"
    new_reg_no = f"REG2-{tag.upper()}"
    try:
        student_id, s_headers = _register_student(client, "Karthik Reddy", s_email)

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

        # Each of the 4 fields is locked after verification -> 409 PROFILE_LOCKED
        locked_cases = [
            ("cgpa", {"register_no": reg_no, "branch": "IT", "cgpa": 9.10, "graduation_year": 2027}),
            ("branch", {"register_no": reg_no, "branch": "CSE", "cgpa": 8.45, "graduation_year": 2027}),
            ("graduation_year", {"register_no": reg_no, "branch": "IT", "cgpa": 8.45, "graduation_year": 2028}),
            ("register_no", {"register_no": new_reg_no, "branch": "IT", "cgpa": 8.45, "graduation_year": 2027}),
        ]
        for field_name, payload in locked_cases:
            res = client.put("/api/v1/students/me/profile", headers=s_headers, json=payload)
            assert res.status_code == 409, f"Expected 409 for locked field {field_name}"
            body = res.json()["error"]
            assert body["code"] == "PROFILE_LOCKED"
            assert field_name in body["details"]["locked_fields"]

        # Submitting unchanged values still succeeds
        same = client.put(
            "/api/v1/students/me/profile",
            headers=s_headers,
            json={"register_no": reg_no, "branch": "IT", "cgpa": 8.45, "graduation_year": 2027},
        )
        assert same.status_code == 200

        # Admin correction without a valid written reason -> 422
        no_reason = client.patch(
            f"/api/v1/admin/students/{student_id}/profile",
            headers=a_headers,
            json={
                "register_no": reg_no,
                "branch": "CSE",
                "cgpa": 8.75,
                "graduation_year": 2027,
                "reason": "fix",
            },
        )
        assert no_reason.status_code == 422

        # Admin correction with reason succeeds and writes an audit log with before/after/reason
        corrected = client.patch(
            f"/api/v1/admin/students/{student_id}/profile",
            headers=a_headers,
            json={
                "register_no": reg_no,
                "branch": "CSE",
                "cgpa": 8.75,
                "graduation_year": 2027,
                "reason": "Transcript re-evaluation updated CGPA and branch code",
            },
        )
        assert corrected.status_code == 200
        assert corrected.json()["cgpa"] == 8.75
        assert corrected.json()["branch"] == "CSE"
        assert corrected.json()["verified"] is True

        with SessionLocal() as db:
            audit = db.execute(
                select(AuditLog)
                .where(
                    AuditLog.entity == "student_profile",
                    AuditLog.entity_id == str(student_id),
                    AuditLog.action == "admin.student_profile_corrected",
                )
            ).scalar_one()
            assert audit.metadata_json["before"]["cgpa"] == 8.45
            assert audit.metadata_json["after"]["cgpa"] == 8.75
            assert "Transcript" in audit.metadata_json["reason"]

        # Unverify then student can re-edit all fields
        unver = client.patch(
            f"/api/v1/admin/students/{student_id}/verify",
            headers=a_headers,
            json={"verified": False},
        )
        assert unver.status_code == 200
        assert unver.json()["verified"] is False

        re_edit = client.put(
            "/api/v1/students/me/profile",
            headers=s_headers,
            json={"register_no": new_reg_no, "branch": "ECE", "cgpa": 8.90, "graduation_year": 2028},
        )
        assert re_edit.status_code == 200
        assert re_edit.json()["register_no"] == new_reg_no
        assert re_edit.json()["branch"] == "ECE"
        assert re_edit.json()["cgpa"] == 8.90
        assert re_edit.json()["graduation_year"] == 2028
    finally:
        _cleanup([s_email, a_email])


def test_duplicate_register_no_rejected(client: TestClient) -> None:
    tag = _uid()
    s1_email = f"s1-{tag}@campushire.test"
    s2_email = f"s2-{tag}@campushire.test"
    reg_no = f"DUP-{tag.upper()}"
    try:
        _, h1 = _register_student(client, "Student One", s1_email)
        _, h2 = _register_student(client, "Student Two", s2_email)

        r1 = client.put(
            "/api/v1/students/me/profile",
            headers=h1,
            json={"register_no": reg_no, "branch": "IT", "cgpa": 8.1, "graduation_year": 2027},
        )
        assert r1.status_code == 200

        r2 = client.put(
            "/api/v1/students/me/profile",
            headers=h2,
            json={"register_no": reg_no.lower(), "branch": "CSE", "cgpa": 7.9, "graduation_year": 2027},
        )
        assert r2.status_code == 409
        assert r2.json()["error"]["code"] == "REGISTER_NO_EXISTS"
    finally:
        _cleanup([s1_email, s2_email])


def test_student_cannot_call_admin_apis(client: TestClient) -> None:
    tag = _uid()
    s_email = f"stu-{tag}@campushire.test"
    try:
        student_id, s_headers = _register_student(client, "Regular Student", s_email)

        assert client.get("/api/v1/admin/students", headers=s_headers).status_code == 403
        assert (
            client.patch(
                f"/api/v1/admin/students/{student_id}/verify",
                headers=s_headers,
                json={"verified": True},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/admin/students/{student_id}/profile",
                headers=s_headers,
                json={
                    "register_no": "HACK123",
                    "branch": "CSE",
                    "cgpa": 9.9,
                    "graduation_year": 2027,
                    "reason": "Unauthorized attempt",
                },
            ).status_code
            == 403
        )
        assert client.get("/api/v1/admin/companies", headers=s_headers).status_code == 403
        assert (
            client.post(
                "/api/v1/admin/companies",
                headers=s_headers,
                json={"name": f"FakeCo-{tag}", "description": "nope"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/admin/companies/1/recruiters",
                headers=s_headers,
                json={
                    "name": "Fake HR",
                    "email": f"fakehr-{tag}@campushire.test",
                    "password": "Password@123",
                },
            ).status_code
            == 403
        )
    finally:
        _cleanup([s_email])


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
                    select(AuditLog).where(
                        AuditLog.action.in_(["admin.company_created", "admin.recruiter_created"])
                    )
                ).scalars().all()
            }
            assert "admin.company_created" in actions
            assert "admin.recruiter_created" in actions
    finally:
        _cleanup([a_email, r_email], [cname])


def test_admin_audit_logs_paginated_and_forbidden_to_other_roles(client: TestClient) -> None:
    tag = _uid()
    admin_email = f"audit-admin-{tag}@campushire.test"
    student_email = f"audit-student-{tag}@campushire.test"
    try:
        admin_headers = {"Authorization": f"Bearer {_create_admin(client, admin_email)}"}
        _, student_headers = _register_student(client, "Audit Student", student_email)

        admin_response = client.get(
            "/api/v1/admin/audit-logs?page=1&page_size=2", headers=admin_headers
        )
        assert admin_response.status_code == 200
        body = admin_response.json()
        assert body["page"] == 1
        assert body["page_size"] == 2
        assert len(body["items"]) == 2
        assert body["total"] >= 2
        assert all("action" in item and "metadata" in item for item in body["items"])

        forbidden = client.get("/api/v1/admin/audit-logs", headers=student_headers)
        assert forbidden.status_code == 403
        assert client.get("/api/v1/admin/audit-logs?page=0", headers=admin_headers).status_code == 422
    finally:
        _cleanup([admin_email, student_email])
