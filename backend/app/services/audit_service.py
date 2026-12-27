"""Reusable audit logging helper — called inside the same DB transaction."""

from typing import Any

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


def record_audit(
    db: Session,
    *,
    actor_id: int | None,
    action: str,
    entity: str,
    entity_id: int | str,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Stage an AuditLog row in the current session (caller commits)."""
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        entity=entity,
        entity_id=str(entity_id),
        metadata_json=metadata or {},
    )
    db.add(entry)
    return entry
