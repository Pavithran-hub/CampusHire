"""Health check endpoint."""

from fastapi import APIRouter
from sqlalchemy import text
import redis

from app.core.config import get_settings
from app.database.session import engine

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> dict:
    settings = get_settings()
    checks: dict[str, str] = {"api": "ok"}

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "unavailable"

    if settings.enable_redis_check:
        try:
            client = redis.from_url(settings.redis_url, socket_connect_timeout=1)
            client.ping()
            checks["redis"] = "ok"
        except Exception:
            checks["redis"] = "unavailable"

    overall = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    return {"status": overall, "service": settings.app_name, "checks": checks}
