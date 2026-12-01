"""Retention rules: how long data that is not a business record is kept (CLAUDE.md §10-11).

Each policy only ever touches its own kind of data:

- sessions: login sessions that expired or were revoked more than N days ago;
- incidents: Observer incident audit rows older than N days, except for incidents that
  are still open (the Observer needs their "opened" row);
- eval_reports: the full report JSON of finished evaluation runs older than N days
  (the run and its summary stay);
- checkpoints: LangGraph checkpoint rows of workflow runs that completed or failed more
  than N days ago (the `workflow_runs` record, approvals and audit stay).

Never pruned: products, offers, suppliers, listings, marketing drafts, approvals, workflow
and research runs, candidates, evaluation run summaries, and every other audit event.
`preview()` counts; `apply()` deletes (the caller commits).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Select, delete, func, null, or_, select, text, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import AuditEvent, AuthSession, EvalRun, WorkflowRun

INCIDENT_ENTITY = "incident"
INCIDENT_OPENED = "incident.opened"
CHECKPOINT_TABLES = ("checkpoint_writes", "checkpoint_blobs", "checkpoints")


@dataclass(frozen=True)
class PolicyCount:
    name: str
    description: str
    older_than_days: int
    count: int


def _sessions(db: Session, cutoff: datetime, *, apply: bool) -> int:
    old = or_(AuthSession.expires_at < cutoff, AuthSession.revoked_at < cutoff)
    if not apply:
        return db.scalar(select(func.count()).select_from(AuthSession).where(old)) or 0
    return int(db.execute(delete(AuthSession).where(old)).rowcount or 0)  # type: ignore[attr-defined]


def _open_incident_keys() -> Select[tuple[str | None]]:
    """Keys whose latest incident row is "opened": the Observer reads that row to know the
    incident is still open, so removing it would open (and announce) it again."""
    latest = (
        select(AuditEvent.entity_id, AuditEvent.action)
        .where(AuditEvent.entity_type == INCIDENT_ENTITY)
        .ext(distinct_on(AuditEvent.entity_id))
        .order_by(AuditEvent.entity_id, AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .subquery()
    )
    return select(latest.c.entity_id).where(latest.c.action == INCIDENT_OPENED)


def _incidents(db: Session, cutoff: datetime, *, apply: bool) -> int:
    old = (
        (AuditEvent.entity_type == INCIDENT_ENTITY)
        & (AuditEvent.created_at < cutoff)
        & AuditEvent.entity_id.not_in(_open_incident_keys())
    )
    if not apply:
        return db.scalar(select(func.count()).select_from(AuditEvent).where(old)) or 0
    return int(db.execute(delete(AuditEvent).where(old)).rowcount or 0)  # type: ignore[attr-defined]


def _eval_reports(db: Session, cutoff: datetime, *, apply: bool) -> int:
    old = (EvalRun.report.is_not(None)) & (EvalRun.finished_at < cutoff)
    if not apply:
        return db.scalar(select(func.count()).select_from(EvalRun).where(old)) or 0
    result = db.execute(update(EvalRun).where(old).values(report=null()))  # SQL NULL, not JSON null
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


def _checkpoints(db: Session, cutoff: datetime, *, apply: bool) -> int:
    if db.scalar(text("SELECT to_regclass('checkpoints') IS NOT NULL")) is not True:
        return 0  # LangGraph's tables are created at startup; none yet means nothing to prune
    ids = [
        str(r)
        for r in db.scalars(
            select(WorkflowRun.id).where(
                WorkflowRun.status.in_(("completed", "failed")), WorkflowRun.updated_at < cutoff
            )
        )
    ]
    if not ids:
        return 0
    count = db.scalar(
        text("SELECT count(*) FROM checkpoints WHERE thread_id = ANY(:ids)"), {"ids": ids}
    )
    if apply:
        for table in CHECKPOINT_TABLES:  # fixed names, never user input
            db.execute(text(f"DELETE FROM {table} WHERE thread_id = ANY(:ids)"), {"ids": ids})  # noqa: S608
    return int(count or 0)


_POLICIES = (
    ("sessions", "Expired or revoked login sessions", "retention_sessions_days", _sessions),
    ("incidents", "Observer incident records", "retention_incidents_days", _incidents),
    (
        "eval_reports",
        "Full reports of old evaluation runs",
        "retention_eval_reports_days",
        _eval_reports,
    ),
    (
        "checkpoints",
        "Workflow checkpoints of finished runs",
        "retention_checkpoints_days",
        _checkpoints,
    ),
)


def _run(db: Session, settings: Settings, now: datetime, *, apply: bool) -> list[PolicyCount]:
    counts = []
    for name, description, setting, fn in _POLICIES:
        days = int(getattr(settings, setting))
        counts.append(
            PolicyCount(name, description, days, fn(db, now - timedelta(days=days), apply=apply))
        )
    return counts


def preview(db: Session, settings: Settings, now: datetime) -> list[PolicyCount]:
    """How many rows each policy would remove. Changes nothing."""
    return _run(db, settings, now, apply=False)


def apply(db: Session, settings: Settings, now: datetime) -> list[PolicyCount]:
    """Remove what the policies allow (the caller commits)."""
    return _run(db, settings, now, apply=True)
