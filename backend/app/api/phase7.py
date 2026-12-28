"""Phase 7 API routes: slot candidates, attendance, and results."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.database.session import get_db
from app.models.user import User, UserRole
from app.schemas.phase6 import BookingResponse
from app.schemas.phase7 import (
    AttendanceUpdate,
    CandidateResponse,
    ResultUpdate,
    ResultUpdateResponse,
)
from app.services import phase7_service

router = APIRouter(tags=["candidates-results"])


@router.get("/slots/{slot_id}/candidates", response_model=list[CandidateResponse])
def list_candidates(
    slot_id: int,
    actor: User = Depends(require_role(UserRole.RECRUITER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> list[CandidateResponse]:
    items = phase7_service.list_slot_candidates(db, actor=actor, slot_id=slot_id)
    return [CandidateResponse(**item) for item in items]


@router.patch("/bookings/{booking_id}/attendance", response_model=BookingResponse)
def update_attendance(
    booking_id: int,
    payload: AttendanceUpdate,
    actor: User = Depends(require_role(UserRole.RECRUITER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> BookingResponse:
    booking = phase7_service.mark_attendance(
        db, actor=actor, booking_id=booking_id, new_status=payload.status
    )
    return BookingResponse.model_validate(booking)


@router.patch("/bookings/{booking_id}/result", response_model=ResultUpdateResponse)
def update_result(
    booking_id: int,
    payload: ResultUpdate,
    actor: User = Depends(require_role(UserRole.RECRUITER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> ResultUpdateResponse:
    outcome = phase7_service.set_result(
        db,
        actor=actor,
        booking_id=booking_id,
        new_result=payload.result,
        override=payload.override,
        reason=payload.reason,
    )
    return ResultUpdateResponse(**outcome)
