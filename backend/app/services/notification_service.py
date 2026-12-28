"""Transactional outbox helper — saves Notification rows inside the caller's transaction."""

from sqlalchemy.orm import Session

from app.models.notification import Notification, NotificationStatus


def queue_notification(
    db: Session,
    *,
    user_id: int,
    type: str,
    message: str,
) -> Notification:
    """Stage a pending notification row in the current DB transaction (caller commits)."""
    row = Notification(
        user_id=user_id,
        type=type,
        message=message,
        status=NotificationStatus.PENDING.value,
        attempts=0,
    )
    db.add(row)
    return row
