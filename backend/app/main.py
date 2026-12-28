"""FastAPI application entry point for CampusHire."""

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.bookings import router as bookings_router
from app.api.drives import router as drives_router
from app.api.health import router as health_router
from app.api.phase7 import router as phase7_router
from app.api.students import router as students_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    if settings.app_env.lower() == "production":
        if "change-me" in settings.jwt_secret_key or len(settings.jwt_secret_key) < 32:
            raise RuntimeError(
                "Production requires a strong JWT_SECRET_KEY (at least 32 characters)."
            )
        if not settings.cookie_secure:
            raise RuntimeError("Production requires COOKIE_SECURE=true (HTTPS).")

    app = FastAPI(
        title="CampusHire API",
        version="0.2.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(students_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1")
    app.include_router(drives_router, prefix="/api/v1")
    app.include_router(bookings_router, prefix="/api/v1")
    app.include_router(phase7_router, prefix="/api/v1")

    # Single-service deployment (e.g. Render): serve built React SPA on the same origin as /api.
    static_path = Path(settings.static_dir)
    if static_path.is_dir() and (static_path / "index.html").is_file():
        assets_dir = static_path / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not Found")
            candidate = (static_path / full_path).resolve()
            if (
                full_path
                and candidate.is_file()
                and static_path.resolve() in candidate.parents
            ):
                return FileResponse(str(candidate))
            return FileResponse(str(static_path / "index.html"))

    logger.info("CampusHire API initialized (env=%s)", settings.app_env)
    return app


app = create_app()
