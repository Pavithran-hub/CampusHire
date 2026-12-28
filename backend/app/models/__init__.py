"""ORM models package — imported by Alembic env.py to register metadata."""

from app.models.audit_log import AuditLog
from app.models.booking import (
    ACTIVE_BOOKING_STATUSES,
    Booking,
    BookingResult,
    BookingStatus,
)
from app.models.company import Company
from app.models.idempotency_key import IdempotencyKey
from app.models.interview_round import InterviewRound
from app.models.notification import Notification, NotificationStatus
from app.models.placement_drive import DriveStatus, PlacementDrive
from app.models.refresh_token import RefreshToken
from app.models.slot import Slot, SlotStatus
from app.models.student_profile import StudentProfile
from app.models.user import User, UserRole

__all__ = [
    "ACTIVE_BOOKING_STATUSES",
    "AuditLog",
    "Booking",
    "BookingResult",
    "BookingStatus",
    "Company",
    "DriveStatus",
    "IdempotencyKey",
    "InterviewRound",
    "Notification",
    "NotificationStatus",
    "PlacementDrive",
    "RefreshToken",
    "Slot",
    "SlotStatus",
    "StudentProfile",
    "User",
    "UserRole",
]
