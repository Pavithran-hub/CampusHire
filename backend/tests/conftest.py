"""Shared pytest fixtures for CampusHire backend tests.

Safety guarantee: tests ALWAYS run against a dedicated `*_test` PostgreSQL
database and refuse to start if pointed at any other database.
"""

import os
from pathlib import Path
from urllib.parse import urlparse

from alembic import command
from alembic.config import Config
import pytest
from fastapi.testclient import TestClient

DEFAULT_TEST_DB_URL = (
    "postgresql+psycopg://campushire:campushire_dev_password@localhost:5433/campushire_test"
)


def _validate_test_database_url(url: str) -> str:
    parsed = urlparse(url)
    db_name = parsed.path.lstrip("/")
    if not db_name.endswith("_test"):
        raise RuntimeError(
            f"Refusing to run tests against non-test database '{db_name}'. "
            "Set TEST_DATABASE_URL (or DATABASE_URL in CI) to a database ending in '_test'."
        )
    return url


# Configure DATABASE_URL BEFORE importing app.* so engine & Settings bind to the test DB.
_TEST_URL = _validate_test_database_url(
    os.environ.get("TEST_DATABASE_URL")
    or (
        os.environ["DATABASE_URL"]
        if os.environ.get("APP_ENV") == "test" and "DATABASE_URL" in os.environ
        else DEFAULT_TEST_DB_URL
    )
)
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = _TEST_URL

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrate_test_database() -> None:
    """Ensure campushire_test is migrated to the latest Alembic head."""
    alembic_ini = Path(__file__).resolve().parent.parent / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", _TEST_URL)
    command.upgrade(cfg, "head")


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)
