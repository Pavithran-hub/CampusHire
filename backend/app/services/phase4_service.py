"""Services for student profiles, companies, recruiters, and verification."""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import hash_password
from app.models.audit_log import AuditLog
from app.models.company import Company
from app.models.student_profile import StudentProfile
from app.models.user import User, UserRole
from app.services.audit_service import record_audit


def get_student_profile(db: Session, user_id: int) -> StudentProfile | None:
    return db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()


def upsert_student_profile(
    db: Session,
    *,
    user_id: int,
    register_no: str,
    branch: str,
    cgpa: Decimal,
    graduation_year: int,
) -> StudentProfile:
    # Lock student user row first (consistent lock ordering).
    db.execute(
        select(User).where(User.id == user_id).with_for_update(key_share=True)
    ).scalar_one()

    profile = db.execute(
        select(StudentProfile)
        .where(StudentProfile.user_id == user_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()

    if profile is None:
        profile = StudentProfile(
            user_id=user_id,
            register_no=register_no,
            branch=branch,
            cgpa=cgpa,
            graduation_year=graduation_year,
            verified=False,
        )
        db.add(profile)
        action = "student.profile_created"
    else:
        # Lock register_no, branch, graduation_year, and cgpa once admin verifies the profile.
        if profile.verified:
            changed_fields: list[str] = []
            if profile.register_no != register_no:
                changed_fields.append("register_no")
            if profile.branch != branch:
                changed_fields.append("branch")
            if profile.graduation_year != graduation_year:
                changed_fields.append("graduation_year")
            if Decimal(str(profile.cgpa)) != Decimal(str(cgpa)):
                changed_fields.append("cgpa")
            if changed_fields:
                raise AppError(
                    status_code=409,
                    code="PROFILE_LOCKED",
                    message=(
                        "Verified profile fields cannot be edited: "
                        f"{', '.join(changed_fields)}. Contact the placement admin for corrections."
                    ),
                    details={"locked_fields": changed_fields},
                )
        profile.register_no = register_no
        profile.branch = branch
        profile.cgpa = cgpa
        profile.graduation_year = graduation_year
        action = "student.profile_updated"

    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(
            status_code=409,
            code="REGISTER_NO_EXISTS",
            message="This register number is already linked to another student.",
        )

    record_audit(
        db,
        actor_id=user_id,
        action=action,
        entity="student_profile",
        entity_id=user_id,
        metadata={
            "register_no": register_no,
            "branch": branch,
            "cgpa": float(cgpa),
            "graduation_year": graduation_year,
        },
    )
    db.commit()
    db.refresh(profile)
    return profile


def list_audit_logs(
    db: Session, *, page: int = 1, page_size: int = 20
) -> tuple[list[dict], int]:
    """Return a newest-first paginated audit log without internal ORM state."""
    total = db.execute(select(func.count()).select_from(AuditLog)).scalar_one()
    rows = db.execute(
        select(AuditLog)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    items = [
        {
            "id": row.id,
            "actor_id": row.actor_id,
            "action": row.action,
            "entity": row.entity,
            "entity_id": row.entity_id,
            "metadata": row.metadata_json,
            "created_at": row.created_at,
        }
        for row in rows
    ]
    return items, total

def list_students_paginated(
    db: Session, *, page: int = 1, page_size: int = 20
) -> tuple[list[tuple[User, StudentProfile | None]], int]:
    total = db.execute(
        select(func.count()).select_from(User).where(User.role == UserRole.STUDENT.value)
    ).scalar_one()
    offset = (page - 1) * page_size
    rows = db.execute(
        select(User, StudentProfile)
        .outerjoin(StudentProfile, StudentProfile.user_id == User.id)
        .where(User.role == UserRole.STUDENT.value)
        .order_by(User.created_at.desc(), User.id.desc())
        .offset(offset)
        .limit(page_size)
    ).all()
    return [(r[0], r[1]) for r in rows], total


def set_student_verification(
    db: Session, *, admin_id: int, student_id: int, verified: bool
) -> StudentProfile:
    student = db.execute(
        select(User).where(User.id == student_id, User.role == UserRole.STUDENT.value)
    ).scalar_one_or_none()
    if not student:
        raise AppError(
            status_code=404,
            code="STUDENT_NOT_FOUND",
            message="Student account not found.",
        )

    profile = db.execute(
        select(StudentProfile)
        .where(StudentProfile.user_id == student_id)
        .with_for_update(key_share=True)
    ).scalar_one_or_none()
    if not profile:
        raise AppError(
            status_code=409,
            code="PROFILE_INCOMPLETE",
            message="Student must complete their profile before verification.",
        )

    profile.verified = verified
    record_audit(
        db,
        actor_id=admin_id,
        action="admin.student_verified" if verified else "admin.student_unverified",
        entity="student_profile",
        entity_id=student_id,
        metadata={"verified": verified},
    )
    db.commit()
    db.refresh(profile)
    return profile


def admin_correct_student_profile(
    db: Session,
    *,
    admin_id: int,
    student_id: int,
    register_no: str,
    branch: str,
    cgpa: Decimal,
    graduation_year: int,
    reason: str,
) -> StudentProfile:
    """Allow an admin to correct a student's academic fields with a written reason."""
    student = db.execute(
        select(User)
        .where(User.id == student_id, User.role == UserRole.STUDENT.value)
        .with_for_update(key_share=True)
    ).scalar_one_or_none()
    if not student:
        raise AppError(
            status_code=404,
            code="STUDENT_NOT_FOUND",
            message="Student account not found.",
        )

    profile = db.execute(
        select(StudentProfile)
        .where(StudentProfile.user_id == student_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if not profile:
        raise AppError(
            status_code=404,
            code="PROFILE_NOT_FOUND",
            message="Student profile does not exist yet.",
        )

    before = {
        "register_no": profile.register_no,
        "branch": profile.branch,
        "cgpa": float(profile.cgpa),
        "graduation_year": profile.graduation_year,
    }
    profile.register_no = register_no
    profile.branch = branch
    profile.cgpa = cgpa
    profile.graduation_year = graduation_year
    after = {
        "register_no": register_no,
        "branch": branch,
        "cgpa": float(cgpa),
        "graduation_year": graduation_year,
    }

    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(
            status_code=409,
            code="REGISTER_NO_EXISTS",
            message="This register number is already linked to another student.",
        )

    record_audit(
        db,
        actor_id=admin_id,
        action="admin.student_profile_corrected",
        entity="student_profile",
        entity_id=student_id,
        metadata={"reason": reason, "before": before, "after": after},
    )
    db.commit()
    db.refresh(profile)
    return profile


def list_companies_paginated(
    db: Session, *, page: int = 1, page_size: int = 20
) -> tuple[list[Company], int]:
    total = db.execute(select(func.count()).select_from(Company)).scalar_one()
    offset = (page - 1) * page_size
    items = (
        db.execute(
            select(Company).order_by(Company.name.asc()).offset(offset).limit(page_size)
        )
        .scalars()
        .all()
    )
    return list(items), total


def create_company(
    db: Session, *, admin_id: int, name: str, description: str = ""
) -> Company:
    company = Company(name=name, description=description.strip())
    db.add(company)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(
            status_code=409,
            code="COMPANY_EXISTS",
            message="A company with this name already exists.",
        )

    record_audit(
        db,
        actor_id=admin_id,
        action="admin.company_created",
        entity="company",
        entity_id=company.id,
        metadata={"name": company.name},
    )
    db.commit()
    db.refresh(company)
    return company


def list_company_recruiters(db: Session, *, company_id: int) -> list[User]:
    company = db.execute(
        select(Company).where(Company.id == company_id)
    ).scalar_one_or_none()
    if not company:
        raise AppError(
            status_code=404,
            code="COMPANY_NOT_FOUND",
            message="Company not found.",
        )
    return list(
        db.execute(
            select(User)
            .where(User.role == UserRole.RECRUITER.value, User.company_id == company_id)
            .order_by(User.created_at.desc())
        )
        .scalars()
        .all()
    )


def create_recruiter(
    db: Session,
    *,
    admin_id: int,
    company_id: int,
    name: str,
    email: str,
    password: str,
) -> User:
    company = db.execute(
        select(Company).where(Company.id == company_id)
    ).scalar_one_or_none()
    if not company:
        raise AppError(
            status_code=404,
            code="COMPANY_NOT_FOUND",
            message="Company not found.",
        )

    recruiter = User(
        name=name.strip(),
        email=email.lower(),
        password_hash=hash_password(password),
        role=UserRole.RECRUITER.value,
        company_id=company_id,
    )
    db.add(recruiter)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(
            status_code=409,
            code="EMAIL_ALREADY_EXISTS",
            message="An account with this email already exists.",
        )

    record_audit(
        db,
        actor_id=admin_id,
        action="admin.recruiter_created",
        entity="user",
        entity_id=recruiter.id,
        metadata={"email": recruiter.email, "company_id": company_id},
    )
    db.commit()
    db.refresh(recruiter)
    return recruiter
