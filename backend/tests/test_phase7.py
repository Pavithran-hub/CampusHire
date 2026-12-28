"""Phase 7 tests: attendance, results, Round 1 -> Round 2 gating, company isolation, admin override."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.audit_log import AuditLog
from app.models.booking import Booking, BookingResult, BookingStatus
from app.models.company import Company
from app.models.interview_round import InterviewRound
from app.models.placement_drive import DriveStatus, PlacementDrive
from app.models.slot import Slot, SlotStatus
from app.models.student_profile import StudentProfile
from app.models.user import User, UserRole


def _uid() -> str:
    return uuid.uuid4().hex[:8]


def _seed_three_round_drive(client: TestClient) -> dict:
    tag = _uid()
    pw = "Password@123"
    pw_hash = hash_password(pw)
    base = datetime.now(timezone.utc) + timedelta(days=3)

    with SessionLocal() as db:
        comp1 = Company(name=f"P7A-{tag}", description="A")
        comp2 = Company(name=f"P7B-{tag}", description="B")
        db.add_all([comp1, comp2])
        db.flush()

        admin = User(name="Admin", email=f"adm-{tag}@campushire.test", password_hash=pw_hash, role=UserRole.ADMIN.value, company_id=None)
        rec1 = User(name="Rec1", email=f"r1-{tag}@campushire.test", password_hash=pw_hash, role=UserRole.RECRUITER.value, company_id=comp1.id)
        rec2 = User(name="Rec2", email=f"r2-{tag}@campushire.test", password_hash=pw_hash, role=UserRole.RECRUITER.value, company_id=comp2.id)
        stu = User(name="Stu", email=f"s-{tag}@campushire.test", password_hash=pw_hash, role=UserRole.STUDENT.value, company_id=None)
        db.add_all([admin, rec1, rec2, stu])
        db.flush()

        db.add(StudentProfile(user_id=stu.id, register_no=f"P7{tag}".upper(), branch="CSE", cgpa=8.8, graduation_year=2027, verified=True))

        drive = PlacementDrive(
            company_id=comp1.id,
            title=f"P7 Drive {tag}",
            role_offered="SDE",
            min_cgpa=7.0,
            allowed_branches=["CSE", "IT"],
            graduation_year=2027,
            status=DriveStatus.PUBLISHED.value,
        )
        db.add(drive)
        db.flush()

        slot_ids: list[int] = []
        for seq in (1, 2, 3):
            rnd = InterviewRound(drive_id=drive.id, name=f"Round {seq}", sequence=seq)
            db.add(rnd)
            db.flush()
            slot = Slot(
                round_id=rnd.id,
                start_time=base + timedelta(days=seq),
                end_time=base + timedelta(days=seq, hours=1),
                capacity=5,
                status=SlotStatus.PUBLISHED.value,
            )
            db.add(slot)
            db.flush()
            slot_ids.append(slot.id)

        db.commit()
        user_ids = [admin.id, rec1.id, rec2.id, stu.id]
        comp_ids = [comp1.id, comp2.id]
        drive_id = drive.id

    def _hdr(email: str) -> dict[str, str]:
        tok = client.post("/api/v1/auth/login", json={"email": email, "password": pw}).json()["access_token"]
        return {"Authorization": f"Bearer {tok}"}

    return {
        "drive_id": drive_id,
        "slot_ids": slot_ids,
        "user_ids": user_ids,
        "comp_ids": comp_ids,
        "a_h": _hdr(f"adm-{tag}@campushire.test"),
        "r1_h": _hdr(f"r1-{tag}@campushire.test"),
        "r2_h": _hdr(f"r2-{tag}@campushire.test"),
        "s_h": _hdr(f"s-{tag}@campushire.test"),
    }


def _cleanup(seed: dict) -> None:
    with SessionLocal() as db:
        db.execute(delete(PlacementDrive).where(PlacementDrive.id == seed["drive_id"]))
        db.execute(delete(User).where(User.id.in_(seed["user_ids"])))
        db.execute(delete(Company).where(Company.id.in_(seed["comp_ids"])))
        db.commit()


def test_full_round1_to_round2_and_admin_override(client: TestClient) -> None:
    seed = _seed_three_round_drive(client)
    s1_id, s2_id, s3_id = seed["slot_ids"]
    a_h, r1_h, r2_h, s_h = seed["a_h"], seed["r1_h"], seed["r2_h"], seed["s_h"]
    try:
        # Student cannot book Round 2 before Round 1 is selected
        blocked_r2 = client.post(
            f"/api/v1/slots/{s2_id}/bookings",
            headers={**s_h, "Idempotency-Key": "r2-early"},
        )
        assert blocked_r2.status_code == 403
        assert blocked_r2.json()["error"]["code"] == "PREVIOUS_ROUND_NOT_SELECTED"

        # Hold & confirm Round 1
        h1 = client.post(f"/api/v1/slots/{s1_id}/bookings", headers={**s_h, "Idempotency-Key": "r1-ok"})
        assert h1.status_code == 201
        b1_id = h1.json()["id"]
        assert client.post(f"/api/v1/bookings/{b1_id}/confirm", headers=s_h).status_code == 200

        # Recruiter 2 (another company) cannot view candidates, mark attendance, or set result -> 403
        assert client.get(f"/api/v1/slots/{s1_id}/candidates", headers=r2_h).status_code == 403
        assert client.patch(f"/api/v1/bookings/{b1_id}/attendance", headers=r2_h, json={"status": "attended"}).status_code == 403
        assert client.patch(f"/api/v1/bookings/{b1_id}/result", headers=r2_h, json={"result": "selected"}).status_code == 403

        # Recruiter 1 can view candidates
        cands = client.get(f"/api/v1/slots/{s1_id}/candidates", headers=r1_h).json()
        assert len(cands) == 1
        assert cands[0]["booking_id"] == b1_id

        # Attendance BEFORE slot starts -> 409 SLOT_NOT_STARTED
        early_att = client.patch(f"/api/v1/bookings/{b1_id}/attendance", headers=r1_h, json={"status": "attended"})
        assert early_att.status_code == 409
        assert early_att.json()["error"]["code"] == "SLOT_NOT_STARTED"

        # Result BEFORE attendance -> 409 BOOKING_NOT_ATTENDED
        early_res = client.patch(f"/api/v1/bookings/{b1_id}/result", headers=r1_h, json={"result": "selected"})
        assert early_res.status_code == 409
        assert early_res.json()["error"]["code"] == "BOOKING_NOT_ATTENDED"

        # Move Round 1 slot start_time into the past so attendance can be marked
        with SessionLocal() as db:
            slot1 = db.execute(select(Slot).where(Slot.id == s1_id)).scalar_one()
            slot1.start_time = datetime.now(timezone.utc) - timedelta(hours=1)
            slot1.end_time = datetime.now(timezone.utc) + timedelta(minutes=30)
            db.commit()

        att1 = client.patch(f"/api/v1/bookings/{b1_id}/attendance", headers=r1_h, json={"status": "attended"})
        assert att1.status_code == 200
        assert att1.json()["status"] == BookingStatus.ATTENDED.value

        sel1 = client.patch(f"/api/v1/bookings/{b1_id}/result", headers=r1_h, json={"result": "selected"})
        assert sel1.status_code == 200
        assert sel1.json()["result"] == BookingResult.SELECTED.value

        # NOW student can book & confirm Round 2!
        h2 = client.post(f"/api/v1/slots/{s2_id}/bookings", headers={**s_h, "Idempotency-Key": "r2-ok"})
        assert h2.status_code == 201
        b2_id = h2.json()["id"]
        assert client.post(f"/api/v1/bookings/{b2_id}/confirm", headers=s_h).status_code == 200

        # Mark Round 2 attended & selected too
        with SessionLocal() as db:
            slot2 = db.execute(select(Slot).where(Slot.id == s2_id)).scalar_one()
            slot2.start_time = datetime.now(timezone.utc) - timedelta(minutes=30)
            slot2.end_time = datetime.now(timezone.utc) + timedelta(minutes=30)
            db.commit()
        assert client.patch(f"/api/v1/bookings/{b2_id}/attendance", headers=r1_h, json={"status": "attended"}).status_code == 200
        assert client.patch(f"/api/v1/bookings/{b2_id}/result", headers=r1_h, json={"result": "selected"}).status_code == 200

        # Now try changing Round 1 selected -> rejected while Round 2 is already attended!
        # Recruiter is BLOCKED (409 LATER_ROUND_ALREADY_PROCESSED)
        rec_block = client.patch(f"/api/v1/bookings/{b1_id}/result", headers=r1_h, json={"result": "rejected"})
        assert rec_block.status_code == 409
        assert rec_block.json()["error"]["code"] == "LATER_ROUND_ALREADY_PROCESSED"

        # Admin without override + written reason is BLOCKED (409 OVERRIDE_REASON_REQUIRED)
        adm_no_reason = client.patch(f"/api/v1/bookings/{b1_id}/result", headers=a_h, json={"result": "rejected"})
        assert adm_no_reason.status_code == 409
        assert adm_no_reason.json()["error"]["code"] == "OVERRIDE_REASON_REQUIRED"

        # Admin WITH override=True and written reason succeeds, keeps Round 2 attended, audits everything
        ovr = client.patch(
            f"/api/v1/bookings/{b1_id}/result",
            headers=a_h,
            json={
                "result": "rejected",
                "override": True,
                "reason": "Committee review found malpractice in Round 1",
            },
        )
        assert ovr.status_code == 200
        assert ovr.json()["result"] == "rejected"
        assert b2_id in ovr.json()["kept_processed_booking_ids"]

        with SessionLocal() as db:
            b2 = db.execute(select(Booking).where(Booking.id == b2_id)).scalar_one()
            assert b2.status == BookingStatus.ATTENDED.value  # History preserved!
            audit = db.execute(
                select(AuditLog).where(
                    AuditLog.entity == "booking",
                    AuditLog.entity_id == str(b1_id),
                    AuditLog.action == "admin.result_override",
                )
            ).scalar_one()
            assert audit.metadata_json["override"] is True
            assert "malpractice" in audit.metadata_json["reason"]

        # Because Round 1 is no longer selected, Round 3 MUST be blocked!
        blocked_r3 = client.post(
            f"/api/v1/slots/{s3_id}/bookings",
            headers={**s_h, "Idempotency-Key": "r3-blocked"},
        )
        assert blocked_r3.status_code == 403
        assert blocked_r3.json()["error"]["code"] == "PREVIOUS_ROUND_NOT_SELECTED"
    finally:
        _cleanup(seed)
