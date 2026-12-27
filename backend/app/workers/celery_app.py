"""Celery application configured with Redis broker & beat schedule."""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "campushire",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    timezone="UTC",
    enable_utc=True,
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    # Periodic jobs (hold expiry, waitlist promotion) are added in Phase 9.
    beat_schedule={},
)


@celery_app.task(name="campushire.ping")
def ping() -> str:
    """Simple task to verify the Celery worker is alive."""
    return "pong"
