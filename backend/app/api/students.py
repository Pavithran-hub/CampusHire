"""Student profile endpoints (/api/v1/students)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.database.session import get_db
from app.models.user import User, UserRole
from app.schemas.phase4 import StudentProfileResponse, StudentProfileUpsert
from app.services import phase4_service

router = APIRouter(prefix="/students", tags=["students"])


@router.get("/me/profile", response_model=StudentProfileResponse | None)
def get_my_profile(
    current_user: User = Depends(require_role(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> StudentProfileResponse | None:
    profile = phase4_service.get_student_profile(db, current_user.id)
    if not profile:
        return None
    return StudentProfileResponse.model_validate(profile)


@router.put("/me/profile", response_model=StudentProfileResponse)
def upsert_my_profile(
    payload: StudentProfileUpsert,
    current_user: User = Depends(require_role(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> StudentProfileResponse:
    profile = phase4_service.upsert_student_profile(
        db,
        user_id=current_user.id,
        register_no=payload.register_no,
        branch=payload.branch,
        cgpa=payload.cgpa,
        graduation_year=payload.graduation_year,
    )
    return StudentProfileResponse.model_validate(profile)
