"""Authentication & refresh token rotation service."""

from datetime import datetime, timezone
import logging

from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    refresh_token_expiry,
    verify_password,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User, UserRole
from app.services.audit_service import record_audit

logger = logging.getLogger(__name__)


def _db_now(db: Session) -> datetime:
    """Read authoritative current UTC time from PostgreSQL."""
    return db.execute(text("SELECT clock_timestamp()")).scalar_one()


def register_student(
    db: Session, *, name: str, email: str, password: str
) -> User:
    """Register a new student account. Public registration never creates other roles."""
    user = User(
        name=name,
        email=email.lower(),
        password_hash=hash_password(password),
        role=UserRole.STUDENT.value,
        company_id=None,
    )
    db.add(user)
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
        actor_id=user.id,
        action="user.register_student",
        entity="user",
        entity_id=user.id,
        metadata={"email": user.email},
    )
    db.commit()
    db.refresh(user)
    return user


def issue_token_pair(db: Session, user: User) -> tuple[str, str, int]:
    """Create a short-lived access token and persist a hashed refresh token."""
    settings = get_settings()
    access_token = create_access_token(
        user_id=user.id, role=user.role, company_id=user.company_id
    )
    raw_refresh = generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(raw_refresh),
            expires_at=refresh_token_expiry(),
        )
    )
    db.commit()
    return access_token, raw_refresh, settings.access_token_expire_minutes * 60


def authenticate_user(db: Session, *, email: str, password: str) -> User:
    """Verify email and Argon2 password, raising 401 on any mismatch."""
    user = db.execute(
        select(User).where(User.email == email.lower())
    ).scalar_one_or_none()
    if not user or not verify_password(password, user.password_hash):
        raise AppError(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message="Invalid email or password.",
        )
    return user


def rotate_refresh_token(
    db: Session, *, raw_refresh_token: str | None
) -> tuple[User, str, str, int]:
    """Validate and rotate a refresh token.

    If a previously revoked token is presented again (possible token theft),
    revoke all active refresh tokens for that user and return 401.
    """
    if not raw_refresh_token:
        raise AppError(
            status_code=401,
            code="MISSING_REFRESH_TOKEN",
            message="Refresh token is missing.",
        )

    token_hash = hash_token(raw_refresh_token)
    token_row = db.execute(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update(key_share=True)
    ).scalar_one_or_none()

    if not token_row:
        raise AppError(
            status_code=401,
            code="INVALID_REFRESH_TOKEN",
            message="Refresh token is invalid.",
        )

    now = _db_now(db)
    if token_row.revoked_at is not None:
        # Reuse detected: revoke all remaining tokens for this user.
        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == token_row.user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        record_audit(
            db,
            actor_id=token_row.user_id,
            action="auth.refresh_token_reuse_detected",
            entity="user",
            entity_id=token_row.user_id,
        )
        db.commit()
        logger.warning("Refresh token reuse detected for user_id=%s", token_row.user_id)
        raise AppError(
            status_code=401,
            code="REFRESH_TOKEN_REVOKED",
            message="Refresh token has been revoked. Please log in again.",
        )

    if token_row.expires_at <= now:
        token_row.revoked_at = now
        db.commit()
        raise AppError(
            status_code=401,
            code="REFRESH_TOKEN_EXPIRED",
            message="Refresh token has expired. Please log in again.",
        )

    user = db.execute(select(User).where(User.id == token_row.user_id)).scalar_one_or_none()
    if not user:
        token_row.revoked_at = now
        db.commit()
        raise AppError(
            status_code=401,
            code="USER_NOT_FOUND",
            message="Account no longer exists.",
        )

    # Rotate: revoke old token and insert a brand new one in the same transaction.
    settings = get_settings()
    token_row.revoked_at = now
    new_raw_refresh = generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(new_raw_refresh),
            expires_at=refresh_token_expiry(),
        )
    )
    access_token = create_access_token(
        user_id=user.id, role=user.role, company_id=user.company_id
    )
    db.commit()
    return user, access_token, new_raw_refresh, settings.access_token_expire_minutes * 60


def revoke_refresh_token(db: Session, *, raw_refresh_token: str | None) -> None:
    """Revoke a refresh token on logout (idempotent if missing/already revoked)."""
    if not raw_refresh_token:
        return
    token_hash = hash_token(raw_refresh_token)
    now = datetime.now(timezone.utc)
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    db.commit()
