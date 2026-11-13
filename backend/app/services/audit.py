"""Audit trail for sensitive actions."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent


def record_audit(
    db: Session,
    *,
    action: str,
    actor_user_id: uuid.UUID | None,
    request_id: str | None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    """Add an audit event to the caller's transaction (flushed, not committed).

    Committing together with the business change means an action and its audit
    record either both exist or neither does. Never put secrets in `details`.
    """
    event = AuditEvent(
        action=action,
        actor_user_id=actor_user_id,
        request_id=request_id,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
    )
    db.add(event)
    db.flush()
    return event
