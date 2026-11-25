"""Human approvals bound to the exact action payload (CLAUDE.md §7).

- The payload is hashed with canonical JSON (sorted keys) and SHA-256.
- A decision must quote the hash the human saw; a different hash is refused.
- Execution is claimed once with a conditional UPDATE, so a retry or a second resume can
  never run the action twice.
Callers commit.
"""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Approval, User, WorkflowRun
from app.services.audit import record_audit

STALE = "Details changed after approval; approve again"
STOPPED = "The workflow stopped before a decision"
REJECTED = "Rejected by an admin"


class HashMismatch(Exception):
    """The decision quoted a different payload than the one waiting for approval."""


class AlreadyDecided(Exception):
    pass


def payload_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _audit(
    db: Session, action: str, approval: Approval, actor: User | None, **details: Any
) -> None:
    record_audit(
        db,
        action=action,
        actor_user_id=actor.id if actor else None,
        request_id=None,
        entity_type="approval",
        entity_id=str(approval.id),
        details={"run_id": str(approval.run_id), "action_type": approval.action_type, **details},
    )


def request_approval(
    db: Session,
    run: WorkflowRun,
    action_type: str,
    payload: dict[str, Any],
    *,
    actor: User | None,
) -> Approval:
    """Create a pending approval, or return the existing one for the same payload."""
    digest = payload_hash(payload)
    existing = db.scalars(
        select(Approval).where(
            Approval.run_id == run.id,
            Approval.action_type == action_type,
            Approval.payload_hash == digest,
        )
    ).first()
    if existing is not None:
        return existing
    approval = Approval(
        run_id=run.id,
        action_type=action_type,
        payload=payload,
        payload_hash=digest,
        status="pending",
        requested_by_id=actor.id if actor else None,
    )
    db.add(approval)
    db.flush()
    _audit(db, "approval.requested", approval, actor, payload_hash=digest)
    return approval


def decide(
    db: Session,
    approval: Approval,
    decision: Literal["approve", "reject"],
    reason: str,
    quoted_hash: str,
    *,
    actor: User,
) -> Approval:
    """Record the human decision. Raises HashMismatch or AlreadyDecided.

    The row is locked and re-read first: a second admin deciding at the same moment waits
    for the first, then sees it already decided (instead of overwriting it)."""
    lock(db, approval)
    if approval.status != "pending":
        raise AlreadyDecided
    if quoted_hash != approval.payload_hash:
        raise HashMismatch
    approval.status = "approved" if decision == "approve" else "rejected"
    approval.decided_by_id = actor.id
    approval.decided_at = datetime.now(UTC)
    approval.reason = reason
    if decision == "reject":
        approval.outcome = REJECTED
    db.flush()
    _audit(db, "approval.decided", approval, actor, decision=approval.status, reason=reason)
    return approval


def claim_execution(db: Session, approval: Approval) -> bool:
    """True for exactly one caller, and only for an approved, not yet executed approval."""
    result = db.execute(
        update(Approval)
        .where(
            Approval.id == approval.id,
            Approval.status == "approved",
            Approval.executed_at.is_(None),
        )
        .values(executed_at=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )
    db.flush()
    won = bool(result.rowcount)  # type: ignore[attr-defined]
    if won:
        db.refresh(approval)
    return won


def mark_stale(db: Session, approval: Approval, *, actor: User | None) -> bool:
    """The approved details no longer match current data: a new approval is needed.
    Never touches an approval that already executed. True if it was marked."""
    result = db.execute(
        update(Approval)
        .where(
            Approval.id == approval.id,
            Approval.status == "approved",
            Approval.executed_at.is_(None),
        )
        .values(status="stale", outcome=STALE)
        .execution_options(synchronize_session=False)
    )
    db.flush()
    db.refresh(approval)
    marked = bool(result.rowcount)  # type: ignore[attr-defined]
    if marked:
        _audit(db, "approval.stale", approval, actor)
    return marked


def close_pending(db: Session, run_id: uuid.UUID) -> int:
    """The run ended (or stopped) before a decision: its pending approvals can no longer
    do anything, so they leave the admin's list as stale. Returns how many."""
    pending = db.scalars(
        select(Approval)
        .where(Approval.run_id == run_id, Approval.status == "pending")
        .with_for_update()
    ).all()
    for approval in pending:
        approval.status = "stale"
        approval.outcome = STOPPED
        _audit(db, "approval.closed", approval, None)
    db.flush()
    return len(pending)


def lock(db: Session, approval: Approval) -> Approval:
    """Lock the approval row and refresh it from the database (callers commit)."""
    db.execute(
        select(Approval)
        .where(Approval.id == approval.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()
    return approval
