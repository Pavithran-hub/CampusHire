"""Concurrency-safe booking engine: hold, confirm, and cancel with idempotency keys.

Follows the approved Phase 1 design strictly:
1. Lock the student's `users` row with FOR NO KEY UPDATE (`with_for_update(key_share=True)`).
2. Lock affected `slots` row(s) in ascending ID order with FOR NO KEY UPDATE.
3. Re-read mutable ORM rows (`bookings`) fresh (`populate_existing=True`).
4. Read `now = clock_timestamp()` from PostgreSQL AFTER taking locks.
5. Lazily expire any stale `held` bookings (`hold_expires_at <= now`).
6. Re-check every business rule inside the locked transaction.
7. Write booking + idempotency_key + audit_log + outbox notification in ONE transaction.
"""

from datetime import datetime, timedelta
from decimal import Decimal
import hashlib
import json

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.booking import (
    ACTIVE_BOOKING_STATUSES,
    SEAT_HOLDING_FINAL_STATUSES,
    Booking,
    BookingResult,
    BookingStatus,
)
from app.models.company import Company
from app.models.idempotency_key import IdempotencyKey
from app.models.interview_round import InterviewRound
from app.models.placement_drive import DriveStatus, PlacementDrive
from app.models.slot import Slot, SlotStatus
from app.models.student_profile import StudentProfile
from app.models.user import User, UserRole
from app.services.audit_service import record_audit
from app.services.notification_service import queue_notification

HOLD_DURATION = timedelta(minutes=5)
BOOKING_CUTOFF = timedelta(hours=12)


def db_now(db: Session) -> datetime:
    """Read authoritative current UTC time from PostgreSQL."""
    return db.execute(text("SELECT clock_timestamp()")).scalar_one()


def _request_hash(slot_id: int) -> str:
    canonical = json.dumps({"slot_id": slot_id}, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def lazy_expire_holds(
    db: Session,
    *,
    now: datetime,
    student_id: int | None = None,
    slot_id: int | None = None,
) -> int:
    """Mark expired `held` bookings as `expired` inside the current locked transaction."""
    clauses = [
        Booking.status == BookingStatus.HELD.value,
        Booking.hold_expires_at <= now,
    ]
    if student_id is not None and slot_id is not None:
        clauses.append(or_(Booking.student_id == student_id, Booking.slot_id == slot_id))
    elif student_id is not None:
        clauses.append(Booking.student_id == student_id)
    elif slot_id is not None:
        clauses.append(Booking.slot_id == slot_id)

    result = db.execute(
        update(Booking)
        .where(*clauses)
        .values(status=BookingStatus.EXPIRED.value, updated_at=now)
    )
    return int(result.rowcount or 0)


def count_seats_taken(db: Session, *, slot_id: int, now: datetime) -> int:
    """Count seats occupied by confirmed/attended/no_show or unexpired held bookings."""
    return int(
        db.execute(
            select(func.count())
            .select_from(Booking)
            .where(
                Booking.slot_id == slot_id,
                or_(
                    Booking.status.in_(SEAT_HOLDING_FINAL_STATUSES),
                    (Booking.status == BookingStatus.HELD.value)
                    & (Booking.hold_expires_at > now),
                ),
            )
        ).scalar_one()
    )


def hold_slot(
    db: Session,
    *,
    student_id: int,
    slot_id: int,
    idempotency_key: str,
) -> tuple[Booking, int]:
    """Create a 5-minute booking hold. Returns (booking, http_status_code)."""
    cleaned_key = (idempotency_key or "").strip()
    if not cleaned_key or len(cleaned_key) > 128:
        raise AppError(
            status_code=422,
            code="IDEMPOTENCY_KEY_REQUIRED",
            message="A valid Idempotency-Key header (1-128 characters) is required.",
        )

    req_hash = _request_hash(slot_id)

    # Step 1: Lock the student's `users` row FIRST (serializes same-student requests & idempotency).
    db.execute(
        select(User)
        .where(User.id == student_id)
        .with_for_update(key_share=True)
    ).scalar_one()

    # Step 2: Check idempotency key AFTER locking student row (prevents duplicate-key race).
    existing_idem = db.execute(
        select(IdempotencyKey).where(
            IdempotencyKey.user_id == student_id,
            IdempotencyKey.key == cleaned_key,
        )
    ).scalar_one_or_none()
    if existing_idem is not None:
        if existing_idem.request_hash != req_hash:
            raise AppError(
                status_code=409,
                code="IDEMPOTENCY_CONFLICT",
                message="This Idempotency-Key was already used with a different request.",
            )
        existing_booking = db.execute(
            select(Booking).where(Booking.id == existing_idem.booking_id)
        ).scalar_one_or_none()
        if existing_booking is not None:
            return existing_booking, 200

    # Step 3: Lock the target `slots` row with FOR NO KEY UPDATE.
    slot = db.execute(
        select(Slot)
        .where(Slot.id == slot_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if not slot:
        raise AppError(status_code=404, code="SLOT_NOT_FOUND", message="Slot not found.")

    # Step 4: Read authoritative DB time AFTER acquiring both locks.
    now = db_now(db)

    # Step 5: Lazily expire stale holds for this student & slot (no Celery reliance).
    lazy_expire_holds(db, now=now, student_id=student_id, slot_id=slot.id)

    # Step 6: Load round, drive, and student profile for rule checks.
    rnd = db.execute(
        select(InterviewRound).where(InterviewRound.id == slot.round_id)
    ).scalar_one()
    drive = db.execute(
        select(PlacementDrive)
        .where(PlacementDrive.id == rnd.drive_id)
        .execution_options(populate_existing=True)
    ).scalar_one()

    if drive.status != DriveStatus.PUBLISHED.value:
        raise AppError(
            status_code=409,
            code="DRIVE_NOT_PUBLISHED",
            message="This placement drive is not open for bookings.",
        )

    if slot.status != SlotStatus.PUBLISHED.value:
        raise AppError(
            status_code=409,
            code="SLOT_CANCELLED" if slot.status == SlotStatus.CANCELLED.value else "SLOT_NOT_PUBLISHED",
            message="This slot is not available for booking.",
        )

    if slot.start_time - now < BOOKING_CUTOFF:
        raise AppError(
            status_code=409,
            code="CUTOFF_PASSED",
            message="Booking closes 12 hours before the slot start time.",
        )

    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == student_id)
    ).scalar_one_or_none()
    if not profile or not profile.verified:
        raise AppError(
            status_code=403,
            code="STUDENT_NOT_VERIFIED",
            message="Only verified students with a completed profile can book slots.",
        )

    if Decimal(str(profile.cgpa)) < Decimal(str(drive.min_cgpa)):
        raise AppError(
            status_code=403,
            code="NOT_ELIGIBLE",
            message=f"CGPA {float(profile.cgpa):.2f} is below required {float(drive.min_cgpa):.2f}.",
        )

    allowed = {b.upper() for b in (drive.allowed_branches or [])}
    if "ALL" not in allowed and profile.branch.upper() not in allowed:
        raise AppError(
            status_code=403,
            code="NOT_ELIGIBLE",
            message=f"Branch {profile.branch} is not eligible for this drive.",
        )

    if profile.graduation_year != drive.graduation_year:
        raise AppError(
            status_code=403,
            code="NOT_ELIGIBLE",
            message=f"Graduation year {profile.graduation_year} does not match required {drive.graduation_year}.",
        )

    # Approved Phase 1 rule: ALL earlier rounds (sequence < N) must have result == 'selected'.
    if rnd.sequence > 1:
        earlier_rounds = db.execute(
            select(InterviewRound).where(
                InterviewRound.drive_id == drive.id,
                InterviewRound.sequence < rnd.sequence,
            )
        ).scalars().all()
        for earlier in earlier_rounds:
            selected_row = db.execute(
                select(Booking.id).where(
                    Booking.student_id == student_id,
                    Booking.round_id == earlier.id,
                    Booking.status == BookingStatus.ATTENDED.value,
                    Booking.result == BookingResult.SELECTED.value,
                )
            ).first()
            if not selected_row:
                raise AppError(
                    status_code=403,
                    code="PREVIOUS_ROUND_NOT_SELECTED",
                    message=f"You must be selected in Round {earlier.sequence} ({earlier.name}) first.",
                )

    # Rule 3: At most one active booking per student per round.
    same_round_active = db.execute(
        select(Booking.id).where(
            Booking.student_id == student_id,
            Booking.round_id == rnd.id,
            Booking.status.in_(ACTIVE_BOOKING_STATUSES),
        )
    ).first()
    if same_round_active:
        raise AppError(
            status_code=409,
            code="ALREADY_BOOKED_ROUND",
            message="You already have an active booking for this interview round.",
        )

    # Rule 4: No time overlap with any other active booking for this student.
    overlapping = db.execute(
        select(Booking.id)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(
            Booking.student_id == student_id,
            Booking.status.in_(ACTIVE_BOOKING_STATUSES),
            Slot.start_time < slot.end_time,
            Slot.end_time > slot.start_time,
        )
    ).first()
    if overlapping:
        raise AppError(
            status_code=409,
            code="TIME_CLASH",
            message="This slot overlaps with another active interview booking.",
        )

    # Rule 6: Check seat capacity.
    seats_taken = count_seats_taken(db, slot_id=slot.id, now=now)
    if seats_taken >= slot.capacity:
        raise AppError(
            status_code=409,
            code="SLOT_FULL",
            message="This interview slot has no seats left.",
        )

    # Step 7: Create 5-minute hold + idempotency key + audit log in ONE transaction.
    booking = Booking(
        student_id=student_id,
        slot_id=slot.id,
        round_id=rnd.id,
        status=BookingStatus.HELD.value,
        hold_expires_at=now + HOLD_DURATION,
        result=BookingResult.PENDING.value,
    )
    db.add(booking)
    db.flush()

    db.add(
        IdempotencyKey(
            user_id=student_id,
            key=cleaned_key,
            request_hash=req_hash,
            booking_id=booking.id,
            response_status=201,
        )
    )
    record_audit(
        db,
        actor_id=student_id,
        action="booking.held",
        entity="booking",
        entity_id=booking.id,
        metadata={"slot_id": slot.id, "round_id": rnd.id, "hold_expires_at": booking.hold_expires_at.isoformat()},
    )
    db.commit()
    db.refresh(booking)
    return booking, 201


def confirm_booking(db: Session, *, student_id: int, booking_id: int) -> Booking:
    """Confirm a valid unexpired hold booking."""
    lookup = db.execute(select(Booking).where(Booking.id == booking_id)).scalar_one_or_none()
    if not lookup:
        raise AppError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")
    if lookup.student_id != student_id:
        raise AppError(status_code=403, code="FORBIDDEN", message="You can only confirm your own booking.")

    # Fixed lock order: student `users` row -> `slots` row.
    db.execute(select(User).where(User.id == student_id).with_for_update(key_share=True)).scalar_one()
    db.execute(select(Slot).where(Slot.id == lookup.slot_id).with_for_update(key_share=True)).scalar_one()

    # Re-read booking fresh after acquiring locks.
    booking = db.execute(
        select(Booking)
        .where(Booking.id == booking_id)
        .execution_options(populate_existing=True)
    ).scalar_one()
    now = db_now(db)

    if booking.status != BookingStatus.HELD.value:
        raise AppError(
            status_code=409,
            code="INVALID_BOOKING_STATUS",
            message=f"Only held bookings can be confirmed (current: '{booking.status}').",
        )

    if booking.hold_expires_at is None or booking.hold_expires_at <= now:
        booking.status = BookingStatus.EXPIRED.value
        booking.updated_at = now
        record_audit(
            db,
            actor_id=student_id,
            action="booking.expired",
            entity="booking",
            entity_id=booking.id,
        )
        db.commit()
        raise AppError(
            status_code=409,
            code="HOLD_EXPIRED",
            message="Your 5-minute hold has expired. Please book a slot again.",
        )

    booking.status = BookingStatus.CONFIRMED.value
    booking.updated_at = now

    record_audit(
        db,
        actor_id=student_id,
        action="booking.confirmed",
        entity="booking",
        entity_id=booking.id,
        metadata={"slot_id": booking.slot_id},
    )
    queue_notification(
        db,
        user_id=student_id,
        type="booking_confirmed",
        message=f"Your interview booking #{booking.id} is confirmed.",
    )
    db.commit()
    db.refresh(booking)
    return booking


def cancel_booking(db: Session, *, actor: User, booking_id: int) -> Booking:
    """Cancel a held or confirmed booking. Students must cancel >= 12h before start."""
    lookup = db.execute(select(Booking).where(Booking.id == booking_id)).scalar_one_or_none()
    if not lookup:
        raise AppError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")

    is_student = actor.role == UserRole.STUDENT.value
    if is_student and lookup.student_id != actor.id:
        raise AppError(status_code=403, code="FORBIDDEN", message="You can only cancel your own booking.")

    if actor.role == UserRole.RECRUITER.value:
        rnd = db.execute(select(InterviewRound).where(InterviewRound.id == lookup.round_id)).scalar_one()
        drive = db.execute(select(PlacementDrive).where(PlacementDrive.id == rnd.drive_id)).scalar_one()
        if drive.company_id != actor.company_id:
            raise AppError(status_code=403, code="FORBIDDEN", message="Not your company's booking.")

    # Fixed lock order: student `users` row -> `slots` row.
    db.execute(select(User).where(User.id == lookup.student_id).with_for_update(key_share=True)).scalar_one()
    slot = db.execute(
        select(Slot)
        .where(Slot.id == lookup.slot_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).scalar_one()

    # Re-read booking fresh after acquiring locks.
    booking = db.execute(
        select(Booking)
        .where(Booking.id == booking_id)
        .execution_options(populate_existing=True)
    ).scalar_one()
    now = db_now(db)

    if booking.status not in (BookingStatus.HELD.value, BookingStatus.CONFIRMED.value):
        raise AppError(
            status_code=409,
            code="INVALID_BOOKING_STATUS",
            message=f"Cannot cancel a booking in '{booking.status}' status.",
        )

    if booking.status == BookingStatus.HELD.value and booking.hold_expires_at and booking.hold_expires_at <= now:
        booking.status = BookingStatus.EXPIRED.value
        booking.updated_at = now
        db.commit()
        raise AppError(
            status_code=409,
            code="HOLD_EXPIRED",
            message="This hold has already expired.",
        )

    if is_student and (slot.start_time - now < BOOKING_CUTOFF):
        raise AppError(
            status_code=409,
            code="CUTOFF_PASSED",
            message="Students cannot cancel within 12 hours of the interview start time.",
        )

    booking.status = BookingStatus.CANCELLED.value
    booking.updated_at = now

    record_audit(
        db,
        actor_id=actor.id,
        action="booking.cancelled",
        entity="booking",
        entity_id=booking.id,
        metadata={"slot_id": booking.slot_id, "cancelled_by_role": actor.role},
    )
    queue_notification(
        db,
        user_id=booking.student_id,
        type="booking_cancelled",
        message=f"Your interview booking #{booking.id} has been cancelled.",
    )
    db.commit()
    db.refresh(booking)
    return booking


def list_student_bookings(db: Session, *, student_id: int) -> list[dict]:
    """Return a student's bookings with drive/round/slot details (lazily expiring stale holds)."""
    now = db_now(db)
    lazy_expire_holds(db, now=now, student_id=student_id)
    db.commit()

    rows = db.execute(
        select(Booking, Slot, InterviewRound, PlacementDrive, Company.name)
        .join(Slot, Slot.id == Booking.slot_id)
        .join(InterviewRound, InterviewRound.id == Booking.round_id)
        .join(PlacementDrive, PlacementDrive.id == InterviewRound.drive_id)
        .join(Company, Company.id == PlacementDrive.company_id)
        .where(Booking.student_id == student_id)
        .order_by(Booking.created_at.desc(), Booking.id.desc())
    ).all()

    return [
        {
            "id": b.id,
            "slot_id": s.id,
            "round_id": r.id,
            "round_name": r.name,
            "round_sequence": r.sequence,
            "drive_id": d.id,
            "drive_title": d.title,
            "company_name": cname,
            "start_time": s.start_time,
            "end_time": s.end_time,
            "status": b.status,
            "hold_expires_at": b.hold_expires_at,
            "result": b.result,
            "created_at": b.created_at,
        }
        for b, s, r, d, cname in rows
    ]
