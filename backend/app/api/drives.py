"""Drives, eligibility, interview rounds, and slots routes (/api/v1)."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.database.session import get_db
from app.models.placement_drive import DriveStatus
from app.models.user import User, UserRole
from app.schemas.phase4 import PaginatedResponse
from app.schemas.phase5 import (
    DriveCreate,
    DriveResponse,
    DriveUpdate,
    EligibilityResponse,
    RoundCreate,
    RoundResponse,
    SlotCreate,
    SlotResponse,
    SlotUpdate,
)
from app.services import phase5_service

router = APIRouter(tags=["drives"])


def _to_drive_response(drive, company_name: str) -> DriveResponse:
    return DriveResponse(
        id=drive.id,
        company_id=drive.company_id,
        company_name=company_name,
        title=drive.title,
        role_offered=drive.role_offered,
        min_cgpa=float(drive.min_cgpa),
        allowed_branches=list(drive.allowed_branches),
        graduation_year=drive.graduation_year,
        status=drive.status,
        created_at=drive.created_at,
    )


@router.get("/drives", response_model=PaginatedResponse)
def list_drives(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse:
    rows, total = phase5_service.list_drives(
        db, actor=current_user, page=page, page_size=page_size
    )
    items = [_to_drive_response(d, cname).model_dump() for d, cname in rows]
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.post("/drives", response_model=DriveResponse, status_code=status.HTTP_201_CREATED)
def create_drive(
    payload: DriveCreate,
    current_user: User = Depends(require_role(UserRole.RECRUITER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> DriveResponse:
    drive, cname = phase5_service.create_drive(db, actor=current_user, payload=payload)
    return _to_drive_response(drive, cname)


@router.patch("/drives/{drive_id}", response_model=DriveResponse)
def update_drive(
    drive_id: int,
    payload: DriveUpdate,
    current_user: User = Depends(require_role(UserRole.RECRUITER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> DriveResponse:
    drive, cname = phase5_service.update_drive(
        db, actor=current_user, drive_id=drive_id, payload=payload
    )
    return _to_drive_response(drive, cname)


@router.post("/drives/{drive_id}/publish", response_model=DriveResponse)
def publish_drive(
    drive_id: int,
    admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> DriveResponse:
    drive, cname = phase5_service.publish_drive(db, admin=admin, drive_id=drive_id)
    return _to_drive_response(drive, cname)


@router.post("/drives/{drive_id}/close", response_model=DriveResponse)
def close_drive(
    drive_id: int,
    current_user: User = Depends(require_role(UserRole.RECRUITER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> DriveResponse:
    drive, cname = phase5_service.change_drive_status(
        db, actor=current_user, drive_id=drive_id, new_status=DriveStatus.CLOSED
    )
    return _to_drive_response(drive, cname)


@router.post("/drives/{drive_id}/cancel", response_model=DriveResponse)
def cancel_drive(
    drive_id: int,
    current_user: User = Depends(require_role(UserRole.RECRUITER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> DriveResponse:
    drive, cname = phase5_service.change_drive_status(
        db, actor=current_user, drive_id=drive_id, new_status=DriveStatus.CANCELLED
    )
    return _to_drive_response(drive, cname)


@router.get("/drives/{drive_id}/eligibility", response_model=EligibilityResponse)
def check_eligibility(
    drive_id: int,
    student: User = Depends(require_role(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> EligibilityResponse:
    eligible, reasons = phase5_service.check_student_eligibility(
        db, student=student, drive_id=drive_id
    )
    return EligibilityResponse(drive_id=drive_id, eligible=eligible, reasons=reasons)


@router.get("/drives/{drive_id}/rounds", response_model=list[RoundResponse])
def list_rounds(
    drive_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RoundResponse]:
    rounds = phase5_service.list_rounds(db, actor=current_user, drive_id=drive_id)
    return [RoundResponse.model_validate(r) for r in rounds]


@router.post(
    "/drives/{drive_id}/rounds",
    response_model=RoundResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_round(
    drive_id: int,
    payload: RoundCreate,
    current_user: User = Depends(require_role(UserRole.RECRUITER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> RoundResponse:
    rnd = phase5_service.create_round(db, actor=current_user, drive_id=drive_id, payload=payload)
    return RoundResponse.model_validate(rnd)


def _to_slot_response(db: Session, slot) -> SlotResponse:
    taken, left = phase5_service.get_slot_seat_counts(db, slot)
    return SlotResponse(
        id=slot.id,
        round_id=slot.round_id,
        start_time=slot.start_time,
        end_time=slot.end_time,
        capacity=slot.capacity,
        status=slot.status,
        seats_taken=taken,
        seats_left=left,
    )


@router.get("/rounds/{round_id}/slots", response_model=list[SlotResponse])
def list_slots(
    round_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SlotResponse]:
    slots = phase5_service.list_slots(db, actor=current_user, round_id=round_id)
    return [_to_slot_response(db, s) for s in slots]


@router.post(
    "/rounds/{round_id}/slots",
    response_model=SlotResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_slot(
    round_id: int,
    payload: SlotCreate,
    current_user: User = Depends(require_role(UserRole.RECRUITER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> SlotResponse:
    slot = phase5_service.create_slot(db, actor=current_user, round_id=round_id, payload=payload)
    return _to_slot_response(db, slot)


@router.patch("/slots/{slot_id}", response_model=SlotResponse)
def update_slot(
    slot_id: int,
    payload: SlotUpdate,
    current_user: User = Depends(require_role(UserRole.RECRUITER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> SlotResponse:
    slot = phase5_service.update_slot(db, actor=current_user, slot_id=slot_id, payload=payload)
    return _to_slot_response(db, slot)


@router.post("/slots/{slot_id}/cancel", response_model=SlotResponse)
def cancel_slot(
    slot_id: int,
    current_user: User = Depends(require_role(UserRole.RECRUITER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> SlotResponse:
    slot = phase5_service.cancel_slot(db, actor=current_user, slot_id=slot_id)
    return _to_slot_response(db, slot)
