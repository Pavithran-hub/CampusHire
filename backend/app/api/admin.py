"""Admin endpoints for companies, recruiters, and student verification (/api/v1/admin)."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.database.session import get_db
from app.models.user import User, UserRole
from app.schemas.auth import UserResponse
from app.schemas.phase4 import (
    AdminProfileCorrectionRequest,
    AdminStudentItem,
    CompanyCreate,
    CompanyResponse,
    PaginatedResponse,
    RecruiterCreate,
    StudentProfileResponse,
    VerifyStudentRequest,
)
from app.services import phase4_service

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/audit-logs", response_model=PaginatedResponse)
def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> PaginatedResponse:
    items, total = phase4_service.list_audit_logs(db, page=page, page_size=page_size)
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)

@router.get("/students", response_model=PaginatedResponse)
def list_students(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> PaginatedResponse:
    rows, total = phase4_service.list_students_paginated(
        db, page=page, page_size=page_size
    )
    items = [
        AdminStudentItem(
            id=user.id,
            name=user.name,
            email=user.email,
            profile=StudentProfileResponse.model_validate(profile)
            if profile
            else None,
        ).model_dump()
        for user, profile in rows
    ]
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.patch("/students/{student_id}/verify", response_model=StudentProfileResponse)
def verify_student(
    student_id: int,
    payload: VerifyStudentRequest,
    admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> StudentProfileResponse:
    profile = phase4_service.set_student_verification(
        db,
        admin_id=admin.id,
        student_id=student_id,
        verified=payload.verified,
    )
    return StudentProfileResponse.model_validate(profile)


@router.patch("/students/{student_id}/profile", response_model=StudentProfileResponse)
def correct_student_profile(
    student_id: int,
    payload: AdminProfileCorrectionRequest,
    admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> StudentProfileResponse:
    profile = phase4_service.admin_correct_student_profile(
        db,
        admin_id=admin.id,
        student_id=student_id,
        register_no=payload.register_no,
        branch=payload.branch,
        cgpa=payload.cgpa,
        graduation_year=payload.graduation_year,
        reason=payload.reason,
    )
    return StudentProfileResponse.model_validate(profile)


@router.get("/companies", response_model=PaginatedResponse)
def list_companies(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> PaginatedResponse:
    companies, total = phase4_service.list_companies_paginated(
        db, page=page, page_size=page_size
    )
    return PaginatedResponse(
        items=[CompanyResponse.model_validate(c).model_dump() for c in companies],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/companies",
    response_model=CompanyResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_company(
    payload: CompanyCreate,
    admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> CompanyResponse:
    company = phase4_service.create_company(
        db, admin_id=admin.id, name=payload.name, description=payload.description
    )
    return CompanyResponse.model_validate(company)


@router.get(
    "/companies/{company_id}/recruiters",
    response_model=list[UserResponse],
)
def list_recruiters(
    company_id: int,
    _admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> list[UserResponse]:
    recruiters = phase4_service.list_company_recruiters(db, company_id=company_id)
    return [UserResponse.model_validate(r) for r in recruiters]


@router.post(
    "/companies/{company_id}/recruiters",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_recruiter(
    company_id: int,
    payload: RecruiterCreate,
    admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> UserResponse:
    recruiter = phase4_service.create_recruiter(
        db,
        admin_id=admin.id,
        company_id=company_id,
        name=payload.name,
        email=payload.email,
        password=payload.password,
    )
    return UserResponse.model_validate(recruiter)
