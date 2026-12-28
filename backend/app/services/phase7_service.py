"""Phase 7 service: candidates list, attendance marking, results, and admin override."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.booking import Booking, BookingResult, BookingStatus
from app.models.interview_round import InterviewRound
from app.models.placement_drive import PlacementDrive
from app.models.slot import Slot
from app.models.student_profile import StudentProfile
from app.models.user import User, UserRole
from app.services.audit_service import record_audit
from app.services.booking_service import db_now, lazy_expire_holds
from app.services.notification_service import queue_notification


def _require_company_or_admin(actor: User, drive: PlacementDrive) -> None:
    if actor.role == UserRole.ADMIN.value:
        return
    if actor.role == UserRole.RECRUITER.value and actor.company_id == drive.company_id:
        return
    raise AppError(
        status_code=403,
        code="FORBIDDEN",
        message="You do not have permission to access another company's bookings.",
    )


def list_slot_candidates(db: Session, *, actor: User, slot_id: int) -> list[dict]:
    slot = db.execute(select(Slot).where(Slot.id == slot_id)).scalar_one_or_none()
    if not slot:
        raise AppError(status_code=404, code="SLOT_NOT_FOUND", message="Slot not found.")
    rnd = db.execute(select(InterviewRound).where(InterviewRound.id == slot.round_id)).scalar_one()
    drive = db.execute(select(PlacementDrive).where(PlacementDrive.id == rnd.drive_id)).scalar_one()
    _require_company_or_admin(actor, drive)

    now = db_now(db)
    lazy_expire_holds(db, now=now, slot_id=slot.id)
    db.commit()

    rows = db.execute(
        select(Booking, User, StudentProfile)
        .join(User, User.id == Booking.student_id)
        .outerjoin(StudentProfile, StudentProfile.user_id == User.id)
        .where(Booking.slot_id == slot.id)
        .order_by(Booking.created_at.asc(), Booking.id.asc())
    ).all()

    return [
        {
            "booking_id": b.id,
            "student_id": u.id,
            "name": u.name,
            "email": u.email,
            "register_no": p.register_no if p else None,
            "branch": p.branch if p else None,
            "cgpa": float(p.cgpa) if p else None,
            "graduation_year": p.graduation_year if p else None,
            "status": b.status,
            "result": b.result,
            "hold_expires_at": b.hold_expires_at,
            "created_at": b.created_at,
        }
        for b, u, p in rows
    ]


def mark_attendance(
    db: Session, *, actor: User, booking_id: int, new_status: str
) -> Booking:
    lookup = db.execute(select(Booking).where(Booking.id == booking_id)).scalar_one_or_none()
    if not lookup:
        raise AppError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")
    rnd = db.execute(select(InterviewRound).where(InterviewRound.id == lookup.round_id)).scalar_one()
    drive = db.execute(select(PlacementDrive).where(PlacementDrive.id == rnd.drive_id)).scalar_one()
    _require_company_or_admin(actor, drive)

    # Fixed lock order: student `users` row -> `slots` row.
    db.execute(select(User).where(User.id == lookup.student_id).with_for_update(key_share=True)).scalar_one()
    slot = db.execute(
        select(Slot)
        .where(Slot.id == lookup.slot_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).scalar_one()

    booking = db.execute(
        select(Booking)
        .where(Booking.id == booking_id)
        .execution_options(populate_existing=True)
    ).scalar_one()
    now = db_now(db)

    if booking.status != BookingStatus.CONFIRMED.value:
        raise AppError(
            status_code=409,
            code="INVALID_BOOKING_STATUS",
            message=f"Attendance can only be marked for confirmed bookings (current: '{booking.status}').",
        )

    if now < slot.start_time:
        raise AppError(
            status_code=409,
            code="SLOT_NOT_STARTED",
            message="Attendance can only be marked after the slot start time.",
        )

    booking.status = new_status
    booking.updated_at = now
    record_audit(
        db,
        actor_id=actor.id,
        action=f"booking.attendance_{new_status}",
        entity="booking",
        entity_id=booking.id,
        metadata={"slot_id": slot.id, "round_id": rnd.id},
    )
    queue_notification(
        db,
        user_id=booking.student_id,
        type="attendance_marked",
        message=f"Attendance marked as '{new_status}' for booking #{booking.id} ({drive.title} - {rnd.name}).",
    )
    db.commit()
    db.refresh(booking)
    return booking


def set_result(
    db: Session,
    *,
    actor: User,
    booking_id: int,
    new_result: str,
    override: bool = False,
    reason: str | None = None,
) -> dict:
    lookup = db.execute(select(Booking).where(Booking.id == booking_id)).scalar_one_or_none()
    if not lookup:
        raise AppError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")
    rnd = db.execute(select(InterviewRound).where(InterviewRound.id == lookup.round_id)).scalar_one()
    drive = db.execute(select(PlacementDrive).where(PlacementDrive.id == rnd.drive_id)).scalar_one()
    _require_company_or_admin(actor, drive)

    # Identify any later-round bookings for this student in the same drive to lock slots ASC.
    later_lookup = db.execute(
        select(Booking.id, Booking.slot_id)
        .join(InterviewRound, InterviewRound.id == Booking.round_id)
        .where(
            Booking.student_id == lookup.student_id,
            InterviewRound.drive_id == drive.id,
            InterviewRound.sequence > rnd.sequence,
        )
    ).all()
    slot_ids_to_lock = sorted({lookup.slot_id} | {row[1] for row in later_lookup})

    # Fixed lock order: student `users` row FIRST, then ALL affected `slots` rows ASC.
    db.execute(select(User).where(User.id == lookup.student_id).with_for_update(key_share=True)).scalar_one()
    db.execute(
        select(Slot)
        .where(Slot.id.in_(slot_ids_to_lock))
        .order_by(Slot.id.asc())
        .with_for_update(key_share=True)
    ).scalars().all()

    # Re-read current booking & later-round bookings FRESH after acquiring locks.
    booking = db.execute(
        select(Booking)
        .where(Booking.id == booking_id)
        .execution_options(populate_existing=True)
    ).scalar_one()
    now = db_now(db)

    if booking.status != BookingStatus.ATTENDED.value:
        raise AppError(
            status_code=409,
            code="BOOKING_NOT_ATTENDED",
            message="Results can only be set for attended bookings.",
        )

    old_result = booking.result
    cancelled_later_ids: list[int] = []
    kept_processed_ids: list[int] = []

    if old_result == BookingResult.SELECTED.value and new_result != BookingResult.SELECTED.value:
        later_bookings = db.execute(
            select(Booking)
            .join(InterviewRound, InterviewRound.id == Booking.round_id)
            .where(
                Booking.student_id == booking.student_id,
                InterviewRound.drive_id == drive.id,
                InterviewRound.sequence > rnd.sequence,
            )
            .order_by(Booking.id.asc())
            .execution_options(populate_existing=True)
        ).scalars().all()

        processed = [
            b for b in later_bookings
            if b.status in (BookingStatus.ATTENDED.value, BookingStatus.NO_SHOW.value)
            or b.result != BookingResult.PENDING.value
        ]
        active = [
            b for b in later_bookings
            if b.status in (BookingStatus.HELD.value, BookingStatus.CONFIRMED.value)
        ]

        cleaned_reason = (reason or "").strip()
        if processed:
            if actor.role != UserRole.ADMIN.value:
                raise AppError(
                    status_code=409,
                    code="LATER_ROUND_ALREADY_PROCESSED",
                    message=(
                        "Cannot change result from 'selected' because later rounds are already processed. "
                        "An admin override with a written reason is required."
                    ),
                    details={"processed_booking_ids": [b.id for b in processed]},
                )
            if not override or len(cleaned_reason) < 5:
                raise AppError(
                    status_code=409,
                    code="OVERRIDE_REASON_REQUIRED",
                    message=(
                        "Changing 'selected' after later rounds are processed requires "
                        "override=true and a written reason (at least 5 characters)."
                    ),
                    details={"processed_booking_ids": [b.id for b in processed]},
                )
            kept_processed_ids = [b.id for b in processed]

        # Cancel any active (held/confirmed) later-round bookings; keep processed rows intact.
        for lb in active:
            lb.status = BookingStatus.CANCELLED.value
            lb.updated_at = now
            cancelled_later_ids.append(lb.id)
            queue_notification(
                db,
                user_id=booking.student_id,
                type="next_round_cancelled",
                message=(
                    f"Your booking #{lb.id} for a later round in '{drive.title}' was cancelled "
                    f"because your Round {rnd.sequence} result changed to '{new_result}'."
                ),
            )

    booking.result = new_result
    booking.updated_at = now

    record_audit(
        db,
        actor_id=actor.id,
        action="admin.result_override" if (override and kept_processed_ids) else "booking.result_updated",
        entity="booking",
        entity_id=booking.id,
        metadata={
            "before_result": old_result,
            "after_result": new_result,
            "override": bool(override and kept_processed_ids),
            "reason": (reason or "").strip() or None,
            "cancelled_later_booking_ids": cancelled_later_ids,
            "kept_processed_booking_ids": kept_processed_ids,
        },
    )
    queue_notification(
        db,
        user_id=booking.student_id,
        type="result_updated",
        message=f"Your result for '{drive.title}' - {rnd.name} is now '{new_result}'.",
    )
    db.commit()
    db.refresh(booking)

    return {
        "booking_id": booking.id,
        "status": booking.status,
        "result": booking.result,
        "cancelled_later_booking_ids": cancelled_later_ids,
        "kept_processed_booking_ids": kept_processed_ids,
    }
