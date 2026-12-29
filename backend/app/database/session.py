"""Synchronous SQLAlchemy 2.0 engine and session management."""

from collections.abc import Generator
import ipaddress
import socket
from urllib.parse import parse_qs, urlparse

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def build_database_connect_args(database_url: str) -> dict[str, str]:
    """Force IPv4 TCP connection (via libpq hostaddr) for hosts like Neon on Render.

    Keeping the original hostname in the URL preserves TLS SNI and Neon endpoint
    routing while avoiding IPv6 'Network is unreachable' failures on Render.
    """
    parsed = urlparse(database_url)
    host = parsed.hostname
    if not host:
        return {}
    query = parse_qs(parsed.query)
    if "hostaddr" in query:
        return {}
    # Skip loopback, IP literals, and internal Docker hostnames without a dot.
    if host == "localhost" or "." not in host:
        return {}
    try:
        ipaddress.ip_address(host)
        return {}
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(host, parsed.port or 5432, socket.AF_INET, socket.SOCK_STREAM)
        if infos:
            return {"hostaddr": infos[0][4][0]}
    except OSError:
        return {}
    return {}


settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    future=True,
    connect_args=build_database_connect_args(settings.database_url),
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding one DB session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
