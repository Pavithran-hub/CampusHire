"""Business logic for drives, server-side eligibility, interview rounds, and slots."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.booking import Booking, BookingStatus
from app.models.company import Company
from app.models.interview_round import InterviewRound
from app.models.placement_drive import DriveStatus, PlacementDrive
from app.models.slot import Slot, SlotStatus
from app.models.student_profile import StudentProfile
from app.models.user import User, UserRole
from app.schemas.phase5 import DriveCreate, DriveUpdate, RoundCreate, SlotCreate, SlotUpdate
from app.services.audit_service import record_audit
from app.services.booking_service import count_seats_taken, lazy_expire_holds
from app.services.notification_service import queue_notification


def _db_now(db: Session) -> datetime:
    """Read authoritative UTC current time from PostgreSQL."""
    return db.execute(text("SELECT clock_timestamp()")).scalar_one()


def _require_drive_access(user: User, drive: PlacementDrive) -> None:
    """Admins can access all drives; recruiters only their own company's drives."""
    if user.role == UserRole.ADMIN.value:
        return
    if user.role == UserRole.RECRUITER.value and user.company_id == drive.company_id:
        return
    raise AppError(
        status_code=403,
        code="FORBIDDEN",
        message="You do not have permission to manage this drive.",
    )


def _get_drive_with_company(db: Session, drive_id: int) -> tuple[PlacementDrive, str]:
    row = db.execute(
        select(PlacementDrive, Company.name)
        .join(Company, Company.id == PlacementDrive.company_id)
        .where(PlacementDrive.id == drive_id)
    ).one_or_none()
    if not row:
        raise AppError(
            status_code=404,
            code="DRIVE_NOT_FOUND",
            message="Placement drive not found.",
        )
    return row[0], row[1]


def list_drives(
    db: Session,
    *,
    actor: User,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[PlacementDrive, str]], int]:
    base_q = select(PlacementDrive, Company.name).join(
        Company, Company.id == PlacementDrive.company_id
    )
    count_q = select(func.count()).select_from(PlacementDrive)

    if actor.role == UserRole.STUDENT.value:
        base_q = base_q.where(PlacementDrive.status == DriveStatus.PUBLISHED.value)
        count_q = count_q.where(PlacementDrive.status == DriveStatus.PUBLISHED.value)
    elif actor.role == UserRole.RECRUITER.value:
        base_q = base_q.where(PlacementDrive.company_id == actor.company_id)
        count_q = count_q.where(PlacementDrive.company_id == actor.company_id)

    total = db.execute(count_q).scalar_one()
    rows = db.execute(
        base_q.order_by(PlacementDrive.created_at.desc(), PlacementDrive.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [(r[0], r[1]) for r in rows], total


def create_drive(db: Session, *, actor: User, payload: DriveCreate) -> tuple[PlacementDrive, str]:
    if actor.role == UserRole.RECRUITER.value:
        if payload.company_id is not None and payload.company_id != actor.company_id:
            raise AppError(
                status_code=403,
                code="FORBIDDEN",
                message="Recruiters can only create drives for their own company.",
            )
        company_id = actor.company_id
    elif actor.role == UserRole.ADMIN.value:
        if payload.company_id is None:
            raise AppError(
                status_code=422,
                code="COMPANY_REQUIRED",
                message="company_id is required when an admin creates a drive.",
            )
        company_id = payload.company_id
    else:
        raise AppError(status_code=403, code="FORBIDDEN", message="Not permitted.")

    company = db.execute(select(Company).where(Company.id == company_id)).scalar_one_or_none()
    if not company:
        raise AppError(status_code=404, code="COMPANY_NOT_FOUND", message="Company not found.")

    drive = PlacementDrive(
        company_id=company.id,
        title=payload.title,
        role_offered=payload.role_offered,
        min_cgpa=payload.min_cgpa,
        allowed_branches=payload.allowed_branches,
        graduation_year=payload.graduation_year,
        status=DriveStatus.DRAFT.value,
    )
    db.add(drive)
    db.flush()
    record_audit(
        db,
        actor_id=actor.id,
        action="drive.created",
        entity="placement_drive",
        entity_id=drive.id,
        metadata={"company_id": company.id, "title": drive.title},
    )
    db.commit()
    db.refresh(drive)
    return drive, company.name


def update_drive(
    db: Session, *, actor: User, drive_id: int, payload: DriveUpdate
) -> tuple[PlacementDrive, str]:
    drive = db.execute(
        select(PlacementDrive)
        .where(PlacementDrive.id == drive_id)
        .with_for_update(key_share=True)
    ).scalar_one_or_none()
    if not drive:
        raise AppError(status_code=404, code="DRIVE_NOT_FOUND", message="Placement drive not found.")

    _require_drive_access(actor, drive)

    if drive.status in (DriveStatus.CANCELLED.value, DriveStatus.CLOSED.value):
        raise AppError(
            status_code=409,
            code="DRIVE_NOT_EDITABLE",
            message=f"Cannot edit a drive in '{drive.status}' status.",
        )

    updates = payload.model_dump(exclude_unset=True)
    eligibility_fields = {"min_cgpa", "allowed_branches", "graduation_year"}
    if drive.status != DriveStatus.DRAFT.value:
        attempted = sorted(
            field for field in updates.keys() if field in eligibility_fields and updates[field] is not None
        )
        if attempted:
            raise AppError(
                status_code=409,
                code="ELIGIBILITY_LOCKED",
                message=(
                    "Eligibility rules cannot be changed after a drive is published: "
                    f"{', '.join(attempted)}."
                ),
                details={"locked_fields": attempted},
            )

    for field, value in updates.items():
        if value is not None:
            setattr(drive, field, value)

    record_audit(
        db,
        actor_id=actor.id,
        action="drive.updated",
        entity="placement_drive",
        entity_id=drive.id,
        metadata={"fields": list(updates.keys())},
    )
    db.commit()
    db.refresh(drive)
    company_name = db.execute(
        select(Company.name).where(Company.id == drive.company_id)
    ).scalar_one()
    return drive, company_name


def publish_drive(db: Session, *, admin: User, drive_id: int) -> tuple[PlacementDrive, str]:
    drive = db.execute(
        select(PlacementDrive)
        .where(PlacementDrive.id == drive_id)
        .with_for_update(key_share=True)
    ).scalar_one_or_none()
    if not drive:
        raise AppError(status_code=404, code="DRIVE_NOT_FOUND", message="Placement drive not found.")

    if drive.status != DriveStatus.DRAFT.value:
        raise AppError(
            status_code=409,
            code="INVALID_DRIVE_STATUS",
            message=f"Only draft drives can be published (current: '{drive.status}').",
        )

    drive.status = DriveStatus.PUBLISHED.value
    record_audit(
        db,
        actor_id=admin.id,
        action="admin.drive_published",
        entity="placement_drive",
        entity_id=drive.id,
    )
    db.commit()
    db.refresh(drive)
    company_name = db.execute(
        select(Company.name).where(Company.id == drive.company_id)
    ).scalar_one()
    return drive, company_name


def change_drive_status(
    db: Session, *, actor: User, drive_id: int, new_status: DriveStatus
) -> tuple[PlacementDrive, str]:
    drive = db.execute(
        select(PlacementDrive)
        .where(PlacementDrive.id == drive_id)
        .with_for_update(key_share=True)
    ).scalar_one_or_none()
    if not drive:
        raise AppError(status_code=404, code="DRIVE_NOT_FOUND", message="Placement drive not found.")

    _require_drive_access(actor, drive)

    if new_status == DriveStatus.CLOSED and drive.status != DriveStatus.PUBLISHED.value:
        raise AppError(
            status_code=409,
            code="INVALID_DRIVE_STATUS",
            message="Only published drives can be closed.",
        )
    if new_status == DriveStatus.CANCELLED and drive.status == DriveStatus.CANCELLED.value:
        raise AppError(
            status_code=409,
            code="INVALID_DRIVE_STATUS",
            message="Drive is already cancelled.",
        )

    # Lock all drive slots in ascending ID order when cancelling a drive.
    if new_status == DriveStatus.CANCELLED:
        now = _db_now(db)
        slots = db.execute(
            select(Slot)
            .join(InterviewRound, InterviewRound.id == Slot.round_id)
            .where(InterviewRound.drive_id == drive.id)
            .order_by(Slot.id.asc())
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        ).scalars().all()
        slot_ids = [s.id for s in slots]
        for slot in slots:
            slot.status = SlotStatus.CANCELLED.value
        drive.status = new_status.value
        if slot_ids:
            active_bookings = db.execute(
                select(Booking)
                .where(
                    Booking.slot_id.in_(slot_ids),
                    Booking.status.in_((BookingStatus.HELD.value, BookingStatus.CONFIRMED.value)),
                )
                .execution_options(populate_existing=True)
            ).scalars().all()
            for booking in active_bookings:
                booking.status = BookingStatus.CANCELLED.value
                booking.updated_at = now
                queue_notification(
                    db,
                    user_id=booking.student_id,
                    type="drive_cancelled",
                    message=f"Drive '{drive.title}' was cancelled. Your booking #{booking.id} has been cancelled.",
                )
    else:
        drive.status = new_status.value

    record_audit(
        db,
        actor_id=actor.id,
        action=f"drive.{new_status.value}",
        entity="placement_drive",
        entity_id=drive.id,
    )
    db.commit()
    db.refresh(drive)
    company_name = db.execute(
        select(Company.name).where(Company.id == drive.company_id)
    ).scalar_one()
    return drive, company_name


def check_student_eligibility(
    db: Session, *, student: User, drive_id: int
) -> tuple[bool, list[str]]:
    drive, _ = _get_drive_with_company(db, drive_id)
    reasons: list[str] = []

    if drive.status != DriveStatus.PUBLISHED.value:
        reasons.append(f"Drive is currently '{drive.status}' and not open for applications.")

    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == student.id)
    ).scalar_one_or_none()
    if not profile:
        reasons.append("Complete your student profile first.")
        return False, reasons

    if not profile.verified:
        reasons.append("Your profile is pending admin verification.")

    if Decimal(str(profile.cgpa)) < Decimal(str(drive.min_cgpa)):
        reasons.append(
            f"CGPA {float(profile.cgpa):.2f} is below required {float(drive.min_cgpa):.2f}."
        )

    allowed = {b.upper() for b in (drive.allowed_branches or [])}
    if "ALL" not in allowed and profile.branch.upper() not in allowed:
        reasons.append(
            f"Branch {profile.branch} is not in allowed branches ({', '.join(sorted(allowed))})."
        )

    if profile.graduation_year != drive.graduation_year:
        reasons.append(
            f"Graduation year {profile.graduation_year} does not match required {drive.graduation_year}."
        )

    return len(reasons) == 0, reasons


def list_rounds(db: Session, *, actor: User, drive_id: int) -> list[InterviewRound]:
    drive, _ = _get_drive_with_company(db, drive_id)
    if actor.role == UserRole.STUDENT.value:
        if drive.status != DriveStatus.PUBLISHED.value:
            raise AppError(status_code=404, code="DRIVE_NOT_FOUND", message="Placement drive not found.")
    else:
        _require_drive_access(actor, drive)

    return list(
        db.execute(
            select(InterviewRound)
            .where(InterviewRound.drive_id == drive_id)
            .order_by(InterviewRound.sequence.asc())
        )
        .scalars()
        .all()
    )


def create_round(
    db: Session, *, actor: User, drive_id: int, payload: RoundCreate
) -> InterviewRound:
    drive = db.execute(
        select(PlacementDrive)
        .where(PlacementDrive.id == drive_id)
        .with_for_update(key_share=True)
    ).scalar_one_or_none()
    if not drive:
        raise AppError(status_code=404, code="DRIVE_NOT_FOUND", message="Placement drive not found.")

    _require_drive_access(actor, drive)

    if drive.status in (DriveStatus.CANCELLED.value, DriveStatus.CLOSED.value):
        raise AppError(
            status_code=409,
            code="DRIVE_NOT_ACTIVE",
            message=f"Cannot add rounds to a '{drive.status}' drive.",
        )

    rnd = InterviewRound(drive_id=drive_id, name=payload.name, sequence=payload.sequence)
    db.add(rnd)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(
            status_code=409,
            code="ROUND_SEQUENCE_EXISTS",
            message=f"Round sequence {payload.sequence} already exists for this drive.",
        )

    record_audit(
        db,
        actor_id=actor.id,
        action="round.created",
        entity="interview_round",
        entity_id=rnd.id,
        metadata={"drive_id": drive_id, "sequence": rnd.sequence, "name": rnd.name},
    )
    db.commit()
    db.refresh(rnd)
    return rnd


def _get_round_and_drive(db: Session, round_id: int) -> tuple[InterviewRound, PlacementDrive]:
    row = db.execute(
        select(InterviewRound, PlacementDrive)
        .join(PlacementDrive, PlacementDrive.id == InterviewRound.drive_id)
        .where(InterviewRound.id == round_id)
    ).one_or_none()
    if not row:
        raise AppError(status_code=404, code="ROUND_NOT_FOUND", message="Interview round not found.")
    return row[0], row[1]


def list_slots(db: Session, *, actor: User, round_id: int) -> list[Slot]:
    _rnd, drive = _get_round_and_drive(db, round_id)
    q = select(Slot).where(Slot.round_id == round_id)
    if actor.role == UserRole.STUDENT.value:
        if drive.status != DriveStatus.PUBLISHED.value:
            raise AppError(status_code=404, code="ROUND_NOT_FOUND", message="Interview round not found.")
        q = q.where(Slot.status == SlotStatus.PUBLISHED.value)
    else:
        _require_drive_access(actor, drive)

    return list(db.execute(q.order_by(Slot.start_time.asc())).scalars().all())


def create_slot(db: Session, *, actor: User, round_id: int, payload: SlotCreate) -> Slot:
    # Phase 1 rule 6.11: Lock the parent placement_drives row FIRST and verify not cancelled/closed.
    rnd = db.execute(
        select(InterviewRound).where(InterviewRound.id == round_id)
    ).scalar_one_or_none()
    if not rnd:
        raise AppError(status_code=404, code="ROUND_NOT_FOUND", message="Interview round not found.")

    drive = db.execute(
        select(PlacementDrive)
        .where(PlacementDrive.id == rnd.drive_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).scalar_one()

    _require_drive_access(actor, drive)

    if drive.status in (DriveStatus.CANCELLED.value, DriveStatus.CLOSED.value):
        raise AppError(
            status_code=409,
            code="DRIVE_NOT_ACTIVE",
            message=f"Cannot create a slot for a '{drive.status}' drive.",
        )

    now = _db_now(db)
    if payload.start_time <= now:
        raise AppError(
            status_code=422,
            code="SLOT_IN_PAST",
            message="Slot start_time must be in the future.",
        )

    slot = Slot(
        round_id=round_id,
        start_time=payload.start_time,
        end_time=payload.end_time,
        capacity=payload.capacity,
        status=payload.status,
    )
    db.add(slot)
    db.flush()
    record_audit(
        db,
        actor_id=actor.id,
        action="slot.created",
        entity="slot",
        entity_id=slot.id,
        metadata={"round_id": round_id, "capacity": slot.capacity, "status": slot.status},
    )
    db.commit()
    db.refresh(slot)
    return slot


def update_slot(db: Session, *, actor: User, slot_id: int, payload: SlotUpdate) -> Slot:
    slot_lookup = db.execute(select(Slot).where(Slot.id == slot_id)).scalar_one_or_none()
    if not slot_lookup:
        raise AppError(status_code=404, code="SLOT_NOT_FOUND", message="Slot not found.")
    rnd = db.execute(
        select(InterviewRound).where(InterviewRound.id == slot_lookup.round_id)
    ).scalar_one()

    # Lock drive row first if status might change to published, then slot row.
    drive = db.execute(
        select(PlacementDrive)
        .where(PlacementDrive.id == rnd.drive_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).scalar_one()

    _require_drive_access(actor, drive)

    slot = db.execute(
        select(Slot)
        .where(Slot.id == slot_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).scalar_one()

    if slot.status == SlotStatus.CANCELLED.value:
        raise AppError(
            status_code=409,
            code="SLOT_CANCELLED",
            message="Cancelled slots cannot be edited.",
        )

    if payload.status == SlotStatus.PUBLISHED.value and drive.status in (
        DriveStatus.CANCELLED.value,
        DriveStatus.CLOSED.value,
    ):
        raise AppError(
            status_code=409,
            code="DRIVE_NOT_ACTIVE",
            message=f"Cannot publish a slot for a '{drive.status}' drive.",
        )

    new_start = payload.start_time if payload.start_time is not None else slot.start_time
    new_end = payload.end_time if payload.end_time is not None else slot.end_time
    if new_end <= new_start:
        raise AppError(
            status_code=422,
            code="INVALID_SLOT_TIME",
            message="end_time must be after start_time.",
        )

    now = _db_now(db)
    lazy_expire_holds(db, now=now, slot_id=slot.id)
    seats_taken = count_seats_taken(db, slot_id=slot.id, now=now)

    time_changed = (
        (payload.start_time is not None and payload.start_time != slot.start_time)
        or (payload.end_time is not None and payload.end_time != slot.end_time)
    )
    if time_changed and seats_taken > 0:
        raise AppError(
            status_code=409,
            code="SLOT_HAS_ACTIVE_BOOKINGS",
            message="Cannot change a slot's time once it has active bookings.",
        )

    if payload.capacity is not None and payload.capacity < seats_taken:
        raise AppError(
            status_code=409,
            code="CAPACITY_BELOW_SEATS_TAKEN",
            message=f"Capacity cannot be less than seats currently taken ({seats_taken}).",
        )

    if payload.start_time is not None and payload.start_time <= now:
        raise AppError(
            status_code=422,
            code="SLOT_IN_PAST",
            message="Slot start_time must be in the future.",
        )

    slot.start_time = new_start
    slot.end_time = new_end
    if payload.capacity is not None:
        slot.capacity = payload.capacity
    if payload.status is not None:
        slot.status = payload.status

    record_audit(
        db,
        actor_id=actor.id,
        action="slot.updated",
        entity="slot",
        entity_id=slot.id,
        metadata={"capacity": slot.capacity, "status": slot.status},
    )
    db.commit()
    db.refresh(slot)
    return slot


def cancel_slot(db: Session, *, actor: User, slot_id: int) -> Slot:
    slot_lookup = db.execute(select(Slot).where(Slot.id == slot_id)).scalar_one_or_none()
    if not slot_lookup:
        raise AppError(status_code=404, code="SLOT_NOT_FOUND", message="Slot not found.")
    rnd = db.execute(
        select(InterviewRound).where(InterviewRound.id == slot_lookup.round_id)
    ).scalar_one()
    drive = db.execute(
        select(PlacementDrive).where(PlacementDrive.id == rnd.drive_id)
    ).scalar_one()
    _require_drive_access(actor, drive)

    slot = db.execute(
        select(Slot)
        .where(Slot.id == slot_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).scalar_one()

    if slot.status == SlotStatus.CANCELLED.value:
        raise AppError(
            status_code=409,
            code="SLOT_CANCELLED",
            message="Slot is already cancelled.",
        )

    now = _db_now(db)
    # Mark slot cancelled FIRST while holding the lock so any racing booking sees 'cancelled'.
    slot.status = SlotStatus.CANCELLED.value
    active_bookings = db.execute(
        select(Booking)
        .where(
            Booking.slot_id == slot.id,
            Booking.status.in_((BookingStatus.HELD.value, BookingStatus.CONFIRMED.value)),
        )
        .execution_options(populate_existing=True)
    ).scalars().all()
    for booking in active_bookings:
        booking.status = BookingStatus.CANCELLED.value
        booking.updated_at = now
        queue_notification(
            db,
            user_id=booking.student_id,
            type="slot_cancelled",
            message=f"Your interview slot #{slot.id} was cancelled. Booking #{booking.id} has been cancelled.",
        )

    record_audit(
        db,
        actor_id=actor.id,
        action="slot.cancelled",
        entity="slot",
        entity_id=slot.id,
        metadata={"cancelled_bookings": len(active_bookings)},
    )
    db.commit()
    db.refresh(slot)
    return slot


def get_slot_seat_counts(db: Session, slot: Slot) -> tuple[int, int]:
    """Return (seats_taken, seats_left) using live DB clock_timestamp()."""
    now = _db_now(db)
    taken = count_seats_taken(db, slot_id=slot.id, now=now)
    return taken, max(0, slot.capacity - taken)
