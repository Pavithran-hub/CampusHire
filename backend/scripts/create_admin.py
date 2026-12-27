"""CLI script to create the first admin user (idempotent).

Usage (from backend/):
    python -m scripts.create_admin --name "Placement Admin" --email admin@campushire.edu
    # Or supply password non-interactively via ADMIN_PASSWORD env var:
    $env:ADMIN_PASSWORD="StrongPassword123!"
    python -m scripts.create_admin --name "Placement Admin" --email admin@campushire.edu
"""

import argparse
import getpass
import os
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.user import User, UserRole
from app.services.audit_service import record_audit


def create_admin(name: str, email: str, password: str) -> bool:
    """Create an admin account if the email does not exist. Returns True if created."""
    email = email.strip().lower()
    if len(password) < 8:
        raise ValueError("Admin password must be at least 8 characters long.")

    with SessionLocal() as db:
        existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if existing:
            print(f"Admin/user already exists for {email} (role={existing.role}).")
            return False

        admin = User(
            name=name.strip(),
            email=email,
            password_hash=hash_password(password),
            role=UserRole.ADMIN.value,
            company_id=None,
        )
        db.add(admin)
        db.flush()
        record_audit(
            db,
            actor_id=admin.id,
            action="admin.bootstrap_created",
            entity="user",
            entity_id=admin.id,
            metadata={"email": admin.email},
        )
        db.commit()
        print(f"Created admin user id={admin.id} email={admin.email}.")
        return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the first CampusHire admin user.")
    parser.add_argument("--name", required=True, help="Admin full name")
    parser.add_argument("--email", required=True, help="Admin email address")
    args = parser.parse_args()

    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Admin password (min 8 chars): ")
    try:
        create_admin(args.name, args.email, password)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
