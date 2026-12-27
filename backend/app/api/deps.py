"""Reusable FastAPI dependencies for authentication and role-based access control."""

from collections.abc import Callable

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models.user import User, UserRole

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Extract and validate the Bearer JWT access token and load the current user."""
    if not credentials or credentials.scheme.lower() != "bearer":
        raise AppError(
            status_code=401,
            code="NOT_AUTHENTICATED",
            message="Authentication token is required.",
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise AppError(
            status_code=401,
            code="INVALID_ACCESS_TOKEN",
            message="Access token is invalid or expired.",
        )

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user:
        raise AppError(
            status_code=401,
            code="USER_NOT_FOUND",
            message="User account no longer exists.",
        )
    return user


def require_role(*allowed_roles: UserRole | str) -> Callable[[User], User]:
    """Dependency factory that permits only users whose role is in allowed_roles."""
    allowed = {r.value if isinstance(r, UserRole) else str(r) for r in allowed_roles}

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise AppError(
                status_code=403,
                code="FORBIDDEN",
                message="You do not have permission to perform this action.",
            )
        return current_user

    return _checker
