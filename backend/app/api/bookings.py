"""Booking API routes (/api/v1)."""

from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.database.session import get_db
from app.models.user import User, UserRole
from app.schemas.phase6 import BookingResponse, StudentBookingDetail
from app.services import booking_service

router = APIRouter(tags=["bookings"])


@router.post("/slots/{slot_id}/bookings", response_model=BookingResponse)
def hold_slot_booking(
    slot_id: int,
    response: Response,
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
    student: User = Depends(require_role(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> BookingResponse:
    booking, http_status = booking_service.hold_slot(
        db,
        student_id=student.id,
        slot_id=slot_id,
        idempotency_key=idempotency_key,
    )
    response.status_code = http_status
    return BookingResponse.model_validate(booking)


@router.post("/bookings/{booking_id}/confirm", response_model=BookingResponse)
def confirm_booking(
    booking_id: int,
    student: User = Depends(require_role(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> BookingResponse:
    booking = booking_service.confirm_booking(
        db, student_id=student.id, booking_id=booking_id
    )
    return BookingResponse.model_validate(booking)


@router.post("/bookings/{booking_id}/cancel", response_model=BookingResponse)
def cancel_booking(
    booking_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BookingResponse:
    booking = booking_service.cancel_booking(
        db, actor=current_user, booking_id=booking_id
    )
    return BookingResponse.model_validate(booking)


@router.get("/students/me/bookings", response_model=list[StudentBookingDetail])
def my_bookings(
    student: User = Depends(require_role(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[StudentBookingDetail]:
    items = booking_service.list_student_bookings(db, student_id=student.id)
    return [StudentBookingDetail(**item) for item in items]
