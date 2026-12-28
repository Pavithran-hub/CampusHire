"""Phase 6 tests on real PostgreSQL (campushire_test): concurrency (20x each) + booking rules."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.core.errors import AppError
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.booking import Booking, BookingStatus
from app.models.company import Company
from app.models.interview_round import InterviewRound
from app.models.notification import Notification
from app.models.placement_drive import DriveStatus, PlacementDrive
from app.models.slot import Slot, SlotStatus
from app.models.student_profile import StudentProfile
from app.models.user import User, UserRole
from app.services import booking_service


def _uid() -> str:
    return uuid.uuid4().hex[:8]


def _seed_drive_and_students(
    *,
    num_students: int,
    slot_specs: list[tuple[int, datetime, datetime, int]],
    min_cgpa: float = 7.0,
) -> dict:
    """Seed 1 company, 1 recruiter, 1 published drive, rounds, slots, and N verified students."""
    tag = _uid()
    pw_hash = hash_password("Password@123")
    with SessionLocal() as db:
        comp = Company(name=f"ConcCo-{tag}", description="Concurrency test company")
        db.add(comp)
        db.flush()

        recruiter = User(
            name="Recruiter",
            email=f"rec-{tag}@campushire.test",
            password_hash=pw_hash,
            role=UserRole.RECRUITER.value,
            company_id=comp.id,
        )
        db.add(recruiter)
        db.flush()

        drive = PlacementDrive(
            company_id=comp.id,
            title=f"ConcDrive-{tag}",
            role_offered="SDE",
            min_cgpa=min_cgpa,
            allowed_branches=["CSE", "IT"],
            graduation_year=2027,
            status=DriveStatus.PUBLISHED.value,
        )
        db.add(drive)
        db.flush()

        rounds_by_seq: dict[int, int] = {}
        slot_ids: list[int] = []
        for seq, start, end, cap in slot_specs:
            if seq not in rounds_by_seq:
                rnd = InterviewRound(drive_id=drive.id, name=f"Round {seq}", sequence=seq)
                db.add(rnd)
                db.flush()
                rounds_by_seq[seq] = rnd.id
            slot = Slot(
                round_id=rounds_by_seq[seq],
                start_time=start,
                end_time=end,
                capacity=cap,
                status=SlotStatus.PUBLISHED.value,
            )
            db.add(slot)
            db.flush()
            slot_ids.append(slot.id)

        student_ids: list[int] = []
        student_emails: list[str] = []
        for i in range(num_students):
            email = f"s{i}-{tag}@campushire.test"
            u = User(
                name=f"Student {i}",
                email=email,
                password_hash=pw_hash,
                role=UserRole.STUDENT.value,
                company_id=None,
            )
            db.add(u)
            db.flush()
            db.add(
                StudentProfile(
                    user_id=u.id,
                    register_no=f"C{tag}{i:02d}".upper(),
                    branch="CSE",
                    cgpa=8.5,
                    graduation_year=2027,
                    verified=True,
                )
            )
            student_ids.append(u.id)
            student_emails.append(email)

        db.commit()
        return {
            "company_id": comp.id,
            "recruiter_id": recruiter.id,
            "drive_id": drive.id,
            "slot_ids": slot_ids,
            "student_ids": student_ids,
            "student_emails": student_emails,
            "recruiter_email": recruiter.email,
        }


def _cleanup_seed(seed: dict) -> None:
    with SessionLocal() as db:
        db.execute(delete(PlacementDrive).where(PlacementDrive.id == seed["drive_id"]))
        db.execute(delete(User).where(User.id.in_(seed["student_ids"] + [seed["recruiter_id"]])))
        db.execute(delete(Company).where(Company.id == seed["company_id"]))
        db.commit()


def _attempt_hold(student_id: int, slot_id: int, idem_key: str, barrier: threading.Barrier):
    """Run hold_slot in its OWN SessionLocal with a real commit/rollback."""
    with SessionLocal() as db:
        barrier.wait()
        try:
            booking, status_code = booking_service.hold_slot(
                db,
                student_id=student_id,
                slot_id=slot_id,
                idempotency_key=idem_key,
            )
            return ("ok", status_code, booking.id)
        except AppError as exc:
            db.rollback()
            return ("err", exc.status_code, exc.code)


def test_concurrency_20_students_1_seat_20_runs() -> None:
    """20 students race for 1 seat concurrently. Repeat 20 times."""
    start = datetime.now(timezone.utc) + timedelta(days=3)
    end = start + timedelta(hours=1)
    for run in range(20):
        seed = _seed_drive_and_students(num_students=20, slot_specs=[(1, start, end, 1)])
        try:
            slot_id = seed["slot_ids"][0]
            barrier = threading.Barrier(20)
            with ThreadPoolExecutor(max_workers=20) as pool:
                futures = [
                    pool.submit(_attempt_hold, sid, slot_id, f"k-{run}-{i}", barrier)
                    for i, sid in enumerate(seed["student_ids"])
                ]
                results = [f.result() for f in futures]

            oks = [r for r in results if r[0] == "ok"]
            errs = [r for r in results if r[0] == "err"]
            assert len(oks) == 1, f"Run {run}: expected 1 success, got {results}"
            assert len(errs) == 19
            assert all(e[2] == "SLOT_FULL" for e in errs)

            with SessionLocal() as db:
                count = db.execute(
                    select(func.count()).select_from(Booking).where(Booking.slot_id == slot_id)
                ).scalar_one()
                assert count == 1
        finally:
            _cleanup_seed(seed)


def test_concurrency_1_student_2_overlapping_slots_20_runs() -> None:
    """1 student races to book 2 overlapping slots in DIFFERENT rounds. Repeat 20 times."""
    base = datetime.now(timezone.utc) + timedelta(days=3)
    for run in range(20):
        seed = _seed_drive_and_students(
            num_students=1,
            slot_specs=[
                (1, base, base + timedelta(hours=1), 5),
                (1, base + timedelta(minutes=30), base + timedelta(minutes=90), 5),
            ],
        )
        # Move second slot to a separate round so time-clash (not same-round) is what blocks it.
        seed2 = _seed_drive_and_students(
            num_students=0,
            slot_specs=[(1, base + timedelta(minutes=30), base + timedelta(minutes=90), 5)],
        )
        try:
            student_id = seed["student_ids"][0]
            s1_id = seed["slot_ids"][0]
            s2_id = seed2["slot_ids"][0]
            barrier = threading.Barrier(2)
            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(_attempt_hold, student_id, s1_id, f"ov1-{run}", barrier)
                f2 = pool.submit(_attempt_hold, student_id, s2_id, f"ov2-{run}", barrier)
                results = [f1.result(), f2.result()]

            oks = [r for r in results if r[0] == "ok"]
            errs = [r for r in results if r[0] == "err"]
            assert len(oks) == 1, f"Run {run}: expected 1 success, got {results}"
            assert errs[0][2] == "TIME_CLASH"
        finally:
            _cleanup_seed(seed)
            _cleanup_seed(seed2)


def test_concurrency_1_student_2_slots_same_round_20_runs() -> None:
    """1 student races to book 2 non-overlapping slots of the same round. Repeat 20 times."""
    base = datetime.now(timezone.utc) + timedelta(days=3)
    for run in range(20):
        seed = _seed_drive_and_students(
            num_students=1,
            slot_specs=[
                (1, base, base + timedelta(hours=1), 5),
                (1, base + timedelta(hours=2), base + timedelta(hours=3), 5),
            ],
        )
        try:
            student_id = seed["student_ids"][0]
            s1_id, s2_id = seed["slot_ids"]
            barrier = threading.Barrier(2)
            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(_attempt_hold, student_id, s1_id, f"sr1-{run}", barrier)
                f2 = pool.submit(_attempt_hold, student_id, s2_id, f"sr2-{run}", barrier)
                results = [f1.result(), f2.result()]

            oks = [r for r in results if r[0] == "ok"]
            errs = [r for r in results if r[0] == "err"]
            assert len(oks) == 1, f"Run {run}: expected 1 success, got {results}"
            assert errs[0][2] == "ALREADY_BOOKED_ROUND"
        finally:
            _cleanup_seed(seed)


def test_concurrency_same_idempotency_key_20_runs() -> None:
    """1 student fires 5 simultaneous requests with the SAME Idempotency-Key. Repeat 20 times."""
    base = datetime.now(timezone.utc) + timedelta(days=3)
    for run in range(20):
        seed = _seed_drive_and_students(
            num_students=1,
            slot_specs=[(1, base, base + timedelta(hours=1), 5)],
        )
        try:
            student_id = seed["student_ids"][0]
            slot_id = seed["slot_ids"][0]
            same_key = f"idem-same-{run}-{_uid()}"
            barrier = threading.Barrier(5)
            with ThreadPoolExecutor(max_workers=5) as pool:
                futures = [
                    pool.submit(_attempt_hold, student_id, slot_id, same_key, barrier)
                    for _ in range(5)
                ]
                results = [f.result() for f in futures]

            assert all(r[0] == "ok" for r in results), f"Run {run}: {results}"
            booking_ids = {r[2] for r in results}
            assert len(booking_ids) == 1, f"Expected 1 booking id, got {booking_ids}"
            status_codes = sorted(r[1] for r in results)
            assert status_codes == [200, 200, 200, 200, 201]

            with SessionLocal() as db:
                count = db.execute(
                    select(func.count()).select_from(Booking).where(Booking.slot_id == slot_id)
                ).scalar_one()
                assert count == 1
        finally:
            _cleanup_seed(seed)


def test_hold_confirm_cancel_expiry_and_slot_guards(client: TestClient) -> None:
    base = datetime.now(timezone.utc) + timedelta(days=3)
    seed = _seed_drive_and_students(
        num_students=2,
        slot_specs=[(1, base, base + timedelta(hours=1), 1)],
    )
    try:
        s1_id, s2_id = seed["student_ids"]
        slot_id = seed["slot_ids"][0]

        s1_tok = client.post("/api/v1/auth/login", json={"email": seed["student_emails"][0], "password": "Password@123"}).json()["access_token"]
        s2_tok = client.post("/api/v1/auth/login", json={"email": seed["student_emails"][1], "password": "Password@123"}).json()["access_token"]
        r_tok = client.post("/api/v1/auth/login", json={"email": seed["recruiter_email"], "password": "Password@123"}).json()["access_token"]
        s1_h = {"Authorization": f"Bearer {s1_tok}"}
        s2_h = {"Authorization": f"Bearer {s2_tok}"}
        r_h = {"Authorization": f"Bearer {r_tok}"}

        # 1. Hold seat by student 1
        h1 = client.post(
            f"/api/v1/slots/{slot_id}/bookings",
            headers={**s1_h, "Idempotency-Key": "idem-a"},
        )
        assert h1.status_code == 201
        b1_id = h1.json()["id"]

        # 2. Idempotency replay returns 200 with same booking
        h1_dup = client.post(
            f"/api/v1/slots/{slot_id}/bookings",
            headers={**s1_h, "Idempotency-Key": "idem-a"},
        )
        assert h1_dup.status_code == 200
        assert h1_dup.json()["id"] == b1_id

        # 3. Same key with different slot -> 409 IDEMPOTENCY_CONFLICT
        diff = client.post(
            "/api/v1/slots/999999/bookings",
            headers={**s1_h, "Idempotency-Key": "idem-a"},
        )
        assert diff.status_code == 409
        assert diff.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

        # 4. Slot time cannot be changed while it has active bookings
        t_change = client.patch(
            f"/api/v1/slots/{slot_id}",
            headers=r_h,
            json={
                "start_time": (base + timedelta(hours=5)).isoformat(),
                "end_time": (base + timedelta(hours=6)).isoformat(),
            },
        )
        assert t_change.status_code == 409
        assert t_change.json()["error"]["code"] == "SLOT_HAS_ACTIVE_BOOKINGS"

        # 5. Force hold to expire -> student 2 can now book the freed seat!
        with SessionLocal() as db:
            b = db.execute(select(Booking).where(Booking.id == b1_id)).scalar_one()
            b.hold_expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
            db.commit()

        # Confirming expired hold fails with 409 HOLD_EXPIRED
        exp_confirm = client.post(f"/api/v1/bookings/{b1_id}/confirm", headers=s1_h)
        assert exp_confirm.status_code == 409
        assert exp_confirm.json()["error"]["code"] == "HOLD_EXPIRED"

        # Student 2 grabs the freed seat and confirms it
        h2 = client.post(
            f"/api/v1/slots/{slot_id}/bookings",
            headers={**s2_h, "Idempotency-Key": "idem-b"},
        )
        assert h2.status_code == 201
        b2_id = h2.json()["id"]

        conf2 = client.post(f"/api/v1/bookings/{b2_id}/confirm", headers=s2_h)
        assert conf2.status_code == 200
        assert conf2.json()["status"] == BookingStatus.CONFIRMED.value

        # 6. Cancelling slot cancels student 2's active booking & creates pending notification
        sc = client.post(f"/api/v1/slots/{slot_id}/cancel", headers=r_h)
        assert sc.status_code == 200
        with SessionLocal() as db:
            b2 = db.execute(select(Booking).where(Booking.id == b2_id)).scalar_one()
            assert b2.status == BookingStatus.CANCELLED.value
            notifs = db.execute(
                select(Notification).where(Notification.user_id == s2_id)
            ).scalars().all()
            assert any(n.type == "slot_cancelled" and n.status == "pending" for n in notifs)
    finally:
        _cleanup_seed(seed)


def test_capacity_cannot_drop_below_seats_taken(client: TestClient) -> None:
    base = datetime.now(timezone.utc) + timedelta(days=3)
    seed = _seed_drive_and_students(
        num_students=2,
        slot_specs=[(1, base, base + timedelta(hours=1), 2)],
    )
    try:
        slot_id = seed["slot_ids"][0]
        s1_tok = client.post("/api/v1/auth/login", json={"email": seed["student_emails"][0], "password": "Password@123"}).json()["access_token"]
        s2_tok = client.post("/api/v1/auth/login", json={"email": seed["student_emails"][1], "password": "Password@123"}).json()["access_token"]
        r_tok = client.post("/api/v1/auth/login", json={"email": seed["recruiter_email"], "password": "Password@123"}).json()["access_token"]

        client.post(f"/api/v1/slots/{slot_id}/bookings", headers={"Authorization": f"Bearer {s1_tok}", "Idempotency-Key": "cap-1"})
        client.post(f"/api/v1/slots/{slot_id}/bookings", headers={"Authorization": f"Bearer {s2_tok}", "Idempotency-Key": "cap-2"})

        bad = client.patch(
            f"/api/v1/slots/{slot_id}",
            headers={"Authorization": f"Bearer {r_tok}"},
            json={"capacity": 1},
        )
        assert bad.status_code == 409
        assert bad.json()["error"]["code"] == "CAPACITY_BELOW_SEATS_TAKEN"
    finally:
        _cleanup_seed(seed)
