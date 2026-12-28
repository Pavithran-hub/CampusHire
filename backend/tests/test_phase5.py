"""Phase 5 tests on campushire_test: drives, ownership, admin publish, rounds, slots, eligibility."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.company import Company
from app.models.placement_drive import PlacementDrive
from app.models.user import User, UserRole


def _uid() -> str:
    return uuid.uuid4().hex[:8]


def _setup_admin_and_companies(client: TestClient, tag: str) -> dict:
    a_email = f"adm-{tag}@campushire.test"
    r1_email = f"r1-{tag}@campushire.test"
    r2_email = f"r2-{tag}@campushire.test"
    c1_name = f"CompA-{tag}"
    c2_name = f"CompB-{tag}"

    with SessionLocal() as db:
        db.add(
            User(
                name="Phase5 Admin",
                email=a_email,
                password_hash=hash_password("AdminPass@123"),
                role=UserRole.ADMIN.value,
                company_id=None,
            )
        )
        db.commit()

    a_tok = client.post("/api/v1/auth/login", json={"email": a_email, "password": "AdminPass@123"}).json()["access_token"]
    a_h = {"Authorization": f"Bearer {a_tok}"}

    c1_id = client.post("/api/v1/admin/companies", headers=a_h, json={"name": c1_name, "description": "A"}).json()["id"]
    c2_id = client.post("/api/v1/admin/companies", headers=a_h, json={"name": c2_name, "description": "B"}).json()["id"]

    client.post(f"/api/v1/admin/companies/{c1_id}/recruiters", headers=a_h, json={"name": "R1", "email": r1_email, "password": "Password@123"})
    client.post(f"/api/v1/admin/companies/{c2_id}/recruiters", headers=a_h, json={"name": "R2", "email": r2_email, "password": "Password@123"})

    r1_tok = client.post("/api/v1/auth/login", json={"email": r1_email, "password": "Password@123"}).json()["access_token"]
    r2_tok = client.post("/api/v1/auth/login", json={"email": r2_email, "password": "Password@123"}).json()["access_token"]

    return {
        "emails": [a_email, r1_email, r2_email],
        "companies": [c1_name, c2_name],
        "a_h": a_h,
        "r1_h": {"Authorization": f"Bearer {r1_tok}"},
        "r2_h": {"Authorization": f"Bearer {r2_tok}"},
        "c1_id": c1_id,
        "c2_id": c2_id,
    }


def _cleanup(emails: list[str], company_names: list[str]) -> None:
    with SessionLocal() as db:
        for cname in company_names:
            comp = db.execute(select(Company).where(Company.name == cname)).scalar_one_or_none()
            if comp:
                drives = db.execute(select(PlacementDrive).where(PlacementDrive.company_id == comp.id)).scalars().all()
                for d in drives:
                    db.delete(d)
        db.commit()
        for email in emails:
            u = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
            if u:
                db.delete(u)
        db.commit()
        for cname in company_names:
            comp = db.execute(select(Company).where(Company.name == cname)).scalar_one_or_none()
            if comp:
                db.delete(comp)
        db.commit()


def test_drive_ownership_admin_publish_and_slot_guards(client: TestClient) -> None:
    tag = _uid()
    ctx = _setup_admin_and_companies(client, tag)
    try:
        r1_h, r2_h, a_h = ctx["r1_h"], ctx["r2_h"], ctx["a_h"]

        # Recruiter 1 cannot create a drive for Company 2
        wrong_co = client.post(
            "/api/v1/drives",
            headers=r1_h,
            json={
                "company_id": ctx["c2_id"],
                "title": "Hijack Drive",
                "role_offered": "SDE",
                "min_cgpa": 7.0,
                "allowed_branches": ["CSE"],
                "graduation_year": 2027,
            },
        )
        assert wrong_co.status_code == 403

        # Recruiter 1 creates draft drive for own company
        created = client.post(
            "/api/v1/drives",
            headers=r1_h,
            json={
                "title": f"Campus Drive {tag}",
                "role_offered": "Backend Engineer",
                "min_cgpa": 7.5,
                "allowed_branches": ["CSE", "it"],
                "graduation_year": 2027,
            },
        )
        assert created.status_code == 201
        drive_id = created.json()["id"]
        assert created.json()["status"] == "draft"
        assert created.json()["allowed_branches"] == ["CSE", "IT"]

        # Recruiter 1 cannot publish -> 403 (Admin only)
        assert client.post(f"/api/v1/drives/{drive_id}/publish", headers=r1_h).status_code == 403

        # Recruiter 2 cannot edit/cancel/add rounds to Company 1's drive -> 403
        assert client.patch(f"/api/v1/drives/{drive_id}", headers=r2_h, json={"title": "Edited"}).status_code == 403
        assert client.post(f"/api/v1/drives/{drive_id}/cancel", headers=r2_h).status_code == 403
        assert client.post(f"/api/v1/drives/{drive_id}/rounds", headers=r2_h, json={"name": "R1", "sequence": 1}).status_code == 403
        assert client.get(f"/api/v1/drives/{drive_id}/rounds", headers=r2_h).status_code == 403

        # Recruiter 2 does not see Company 1's drive in list
        r2_list = client.get("/api/v1/drives", headers=r2_h).json()["items"]
        assert all(d["id"] != drive_id for d in r2_list)

        # Add Round 1 & reject duplicate sequence 1
        rnd = client.post(f"/api/v1/drives/{drive_id}/rounds", headers=r1_h, json={"name": "Technical 1", "sequence": 1})
        assert rnd.status_code == 201
        round_id = rnd.json()["id"]

        dup_rnd = client.post(f"/api/v1/drives/{drive_id}/rounds", headers=r1_h, json={"name": "Dup", "sequence": 1})
        assert dup_rnd.status_code == 409
        assert dup_rnd.json()["error"]["code"] == "ROUND_SEQUENCE_EXISTS"

        start = datetime.now(timezone.utc) + timedelta(days=2)
        end = start + timedelta(hours=1)

        # Invalid slot times & capacity -> 422
        assert client.post(
            f"/api/v1/rounds/{round_id}/slots",
            headers=r1_h,
            json={"start_time": end.isoformat(), "end_time": start.isoformat(), "capacity": 5},
        ).status_code == 422
        assert client.post(
            f"/api/v1/rounds/{round_id}/slots",
            headers=r1_h,
            json={"start_time": start.isoformat(), "end_time": end.isoformat(), "capacity": 0},
        ).status_code == 422

        # Valid draft slot created
        s_res = client.post(
            f"/api/v1/rounds/{round_id}/slots",
            headers=r1_h,
            json={"start_time": start.isoformat(), "end_time": end.isoformat(), "capacity": 5, "status": "draft"},
        )
        assert s_res.status_code == 201
        slot_id = s_res.json()["id"]

        # Admin publishes drive
        pub = client.post(f"/api/v1/drives/{drive_id}/publish", headers=a_h)
        assert pub.status_code == 200
        assert pub.json()["status"] == "published"

        # After publishing, eligibility rules are locked -> 409 ELIGIBILITY_LOCKED
        for locked_payload in [
            {"min_cgpa": 8.0},
            {"allowed_branches": ["CSE"]},
            {"graduation_year": 2028},
        ]:
            locked = client.patch(f"/api/v1/drives/{drive_id}", headers=r1_h, json=locked_payload)
            assert locked.status_code == 409
            assert locked.json()["error"]["code"] == "ELIGIBILITY_LOCKED"

        # Slots starting in the past are rejected -> 422 SLOT_IN_PAST
        past_start = datetime.now(timezone.utc) - timedelta(hours=2)
        past_end = past_start + timedelta(hours=1)
        past_create = client.post(
            f"/api/v1/rounds/{round_id}/slots",
            headers=r1_h,
            json={"start_time": past_start.isoformat(), "end_time": past_end.isoformat(), "capacity": 5},
        )
        assert past_create.status_code == 422
        assert past_create.json()["error"]["code"] == "SLOT_IN_PAST"

        past_update = client.patch(
            f"/api/v1/slots/{slot_id}",
            headers=r1_h,
            json={"start_time": past_start.isoformat(), "end_time": past_end.isoformat()},
        )
        assert past_update.status_code == 422
        assert past_update.json()["error"]["code"] == "SLOT_IN_PAST"

        # Recruiter 1 closes drive -> creating or publishing a slot must fail with 409 DRIVE_NOT_ACTIVE
        closed = client.post(f"/api/v1/drives/{drive_id}/close", headers=r1_h)
        assert closed.status_code == 200
        assert closed.json()["status"] == "closed"

        bad_new_slot = client.post(
            f"/api/v1/rounds/{round_id}/slots",
            headers=r1_h,
            json={"start_time": start.isoformat(), "end_time": end.isoformat(), "capacity": 3},
        )
        assert bad_new_slot.status_code == 409
        assert bad_new_slot.json()["error"]["code"] == "DRIVE_NOT_ACTIVE"

        bad_pub_slot = client.patch(f"/api/v1/slots/{slot_id}", headers=r1_h, json={"status": "published"})
        assert bad_pub_slot.status_code == 409
        assert bad_pub_slot.json()["error"]["code"] == "DRIVE_NOT_ACTIVE"

        # Cancelling drive cancels its slots
        cancelled = client.post(f"/api/v1/drives/{drive_id}/cancel", headers=r1_h)
        assert cancelled.status_code == 200
        slots_after = client.get(f"/api/v1/rounds/{round_id}/slots", headers=r1_h).json()
        assert slots_after[0]["status"] == "cancelled"
    finally:
        _cleanup(ctx["emails"], ctx["companies"])


def test_student_eligibility_and_visibility(client: TestClient) -> None:
    tag = _uid()
    ctx = _setup_admin_and_companies(client, tag)
    s_ok_email = f"sok-{tag}@campushire.test"
    s_bad_email = f"sbad-{tag}@campushire.test"
    ctx["emails"].extend([s_ok_email, s_bad_email])
    try:
        r1_h, a_h = ctx["r1_h"], ctx["a_h"]

        # Create draft drive + round + 1 draft slot + 1 published slot
        drive_id = client.post(
            "/api/v1/drives",
            headers=r1_h,
            json={
                "title": f"Elig Drive {tag}",
                "role_offered": "IT Analyst",
                "min_cgpa": 8.0,
                "allowed_branches": ["IT", "CSE"],
                "graduation_year": 2027,
            },
        ).json()["id"]
        round_id = client.post(
            f"/api/v1/drives/{drive_id}/rounds",
            headers=r1_h,
            json={"name": "Interview 1", "sequence": 1},
        ).json()["id"]
        start = datetime.now(timezone.utc) + timedelta(days=3)
        end = start + timedelta(hours=1)
        client.post(f"/api/v1/rounds/{round_id}/slots", headers=r1_h, json={"start_time": start.isoformat(), "end_time": end.isoformat(), "capacity": 5, "status": "draft"})
        client.post(f"/api/v1/rounds/{round_id}/slots", headers=r1_h, json={"start_time": (start + timedelta(hours=2)).isoformat(), "end_time": (end + timedelta(hours=2)).isoformat(), "capacity": 5, "status": "published"})

        # Register two students
        s_ok = client.post("/api/v1/auth/register", json={"name": "Good Student", "email": s_ok_email, "password": "Password@123"}).json()
        s_ok_id, s_ok_h = s_ok["user"]["id"], {"Authorization": f"Bearer {s_ok['access_token']}"}
        s_bad = client.post("/api/v1/auth/register", json={"name": "Low Student", "email": s_bad_email, "password": "Password@123"}).json()
        s_bad_id, s_bad_h = s_bad["user"]["id"], {"Authorization": f"Bearer {s_bad['access_token']}"}

        # Student does NOT see draft drive
        assert all(d["id"] != drive_id for d in client.get("/api/v1/drives", headers=s_ok_h).json()["items"])

        # Admin publishes drive
        client.post(f"/api/v1/drives/{drive_id}/publish", headers=a_h)

        # Student sees only the published slot (1 of 2)
        visible_slots = client.get(f"/api/v1/rounds/{round_id}/slots", headers=s_ok_h).json()
        assert len(visible_slots) == 1
        assert visible_slots[0]["status"] == "published"

        # Without profile -> ineligible
        elig0 = client.get(f"/api/v1/drives/{drive_id}/eligibility", headers=s_ok_h).json()
        assert elig0["eligible"] is False

        # Complete profiles
        client.put("/api/v1/students/me/profile", headers=s_ok_h, json={"register_no": f"OK-{tag}", "branch": "IT", "cgpa": 8.5, "graduation_year": 2027})
        client.put("/api/v1/students/me/profile", headers=s_bad_h, json={"register_no": f"BAD-{tag}", "branch": "MECH", "cgpa": 6.5, "graduation_year": 2026})

        # Unverified good student -> still ineligible
        elig1 = client.get(f"/api/v1/drives/{drive_id}/eligibility", headers=s_ok_h).json()
        assert elig1["eligible"] is False
        assert any("verification" in r.lower() for r in elig1["reasons"])

        # Verify both students
        client.patch(f"/api/v1/admin/students/{s_ok_id}/verify", headers=a_h, json={"verified": True})
        client.patch(f"/api/v1/admin/students/{s_bad_id}/verify", headers=a_h, json={"verified": True})

        # Good student is eligible; bad student gets all 3 reasons
        assert client.get(f"/api/v1/drives/{drive_id}/eligibility", headers=s_ok_h).json()["eligible"] is True
        elig_bad = client.get(f"/api/v1/drives/{drive_id}/eligibility", headers=s_bad_h).json()
        assert elig_bad["eligible"] is False
        assert len(elig_bad["reasons"]) == 3
    finally:
        _cleanup(ctx["emails"], ctx["companies"])
