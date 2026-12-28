r"""Safe demo-data seed script for CampusHire Release 1 demos.

Safety guarantee:
- REFUSES to run if ANY user already exists in the database (never pollutes real data).
- Reads the demo password from the DEMO_PASSWORD environment variable (min 8 chars).
  Never commit real passwords to Git.

Creates fake people and a drive with:
- Round 1: a PAST slot (started 1 hour ago) with a confirmed booking for Student 1,
  so attendance -> result ('selected') -> Round 2 booking can be demonstrated immediately.
- Round 2: a FUTURE slot (3 days from now).

Usage (from backend/, against an EMPTY database only):
    $env:DEMO_PASSWORD="YourLocalDemoPassword123!"
    .\.venv\Scripts\python.exe -m scripts.seed_demo
"""

from datetime import datetime, timedelta, timezone
import os
import sys

from sqlalchemy import func, select

from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.booking import Booking, BookingResult, BookingStatus
from app.models.company import Company
from app.models.interview_round import InterviewRound
from app.models.placement_drive import DriveStatus, PlacementDrive
from app.models.slot import Slot, SlotStatus
from app.models.student_profile import StudentProfile
from app.models.user import User, UserRole
from app.services.audit_service import record_audit


def seed_demo_data(password: str) -> None:
    if len(password) < 8:
        raise ValueError("DEMO_PASSWORD must be at least 8 characters long.")

    pw_hash = hash_password(password)
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        existing_users = db.execute(select(func.count()).select_from(User)).scalar_one()
        if existing_users > 0:
            raise RuntimeError(
                f"Refusing to seed demo data: database already has {existing_users} user(s). "
                "Run this script only on an empty demo database."
            )

        admin = User(
            name="Demo Placement Admin",
            email="admin@demo.campushire.local",
            password_hash=pw_hash,
            role=UserRole.ADMIN.value,
            company_id=None,
        )
        comp_a = Company(name="Nimbus Cloud (Demo)", description="Cloud platform engineering")
        comp_b = Company(name="Apex Systems (Demo)", description="Enterprise software")
        db.add_all([admin, comp_a, comp_b])
        db.flush()

        rec_a = User(
            name="Asha Recruiter (Demo)",
            email="recruiter.nimbus@demo.campushire.local",
            password_hash=pw_hash,
            role=UserRole.RECRUITER.value,
            company_id=comp_a.id,
        )
        rec_b = User(
            name="Vikram Recruiter (Demo)",
            email="recruiter.apex@demo.campushire.local",
            password_hash=pw_hash,
            role=UserRole.RECRUITER.value,
            company_id=comp_b.id,
        )
        db.add_all([rec_a, rec_b])
        db.flush()

        students_spec = [
            ("Demo Student One", "student1@demo.campushire.local", "DEMO001", "IT", 8.65, 2027),
            ("Demo Student Two", "student2@demo.campushire.local", "DEMO002", "CSE", 8.20, 2027),
            ("Demo Student Three", "student3@demo.campushire.local", "DEMO003", "ECE", 7.40, 2027),
        ]
        student_users: list[User] = []
        for name, email, reg_no, branch, cgpa, grad_year in students_spec:
            u = User(
                name=name,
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
                    register_no=reg_no,
                    branch=branch,
                    cgpa=cgpa,
                    graduation_year=grad_year,
                    verified=True,
                )
            )
            student_users.append(u)

        drive = PlacementDrive(
            company_id=comp_a.id,
            title="Nimbus Campus SDE 2027 (Demo)",
            role_offered="Software Development Engineer",
            min_cgpa=7.50,
            allowed_branches=["CSE", "IT"],
            graduation_year=2027,
            status=DriveStatus.PUBLISHED.value,
        )
        db.add(drive)
        db.flush()

        round1 = InterviewRound(drive_id=drive.id, name="Technical Screening", sequence=1)
        round2 = InterviewRound(drive_id=drive.id, name="System Design & HR", sequence=2)
        db.add_all([round1, round2])
        db.flush()

        # Round 1 PAST slot so attendance & results can be marked immediately in a demo.
        r1_slot = Slot(
            round_id=round1.id,
            start_time=now - timedelta(hours=1),
            end_time=now + timedelta(minutes=30),
            capacity=5,
            status=SlotStatus.PUBLISHED.value,
        )
        # Round 2 FUTURE slot (> 12h away) so booking Round 2 works after Round 1 selection.
        r2_slot = Slot(
            round_id=round2.id,
            start_time=now + timedelta(days=3),
            end_time=now + timedelta(days=3, hours=1),
            capacity=5,
            status=SlotStatus.PUBLISHED.value,
        )
        db.add_all([r1_slot, r2_slot])
        db.flush()

        # Give Demo Student One a confirmed booking in Round 1 (ready to mark attended -> selected).
        b1 = Booking(
            student_id=student_users[0].id,
            slot_id=r1_slot.id,
            round_id=round1.id,
            status=BookingStatus.CONFIRMED.value,
            hold_expires_at=None,
            result=BookingResult.PENDING.value,
        )
        db.add(b1)
        db.flush()

        record_audit(
            db,
            actor_id=admin.id,
            action="demo.seed_completed",
            entity="placement_drive",
            entity_id=drive.id,
            metadata={"demo_booking_id": b1.id},
        )
        db.commit()

    print("Demo data seeded successfully:")
    print("  Admin:       admin@demo.campushire.local")
    print("  Recruiter A: recruiter.nimbus@demo.campushire.local (Nimbus Cloud)")
    print("  Recruiter B: recruiter.apex@demo.campushire.local (Apex Systems)")
    print("  Students:    student1 / student2 / student3 @demo.campushire.local")
    print("  Demo flow:   Log in as Recruiter A -> mark Demo Student One attended & selected ->")
    print("               Log in as Student 1 -> book Round 2 future slot.")


def main() -> int:
    password = os.environ.get("DEMO_PASSWORD", "")
    try:
        seed_demo_data(password)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
