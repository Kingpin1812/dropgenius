"""The Observer (FR-10): gather a snapshot, apply the rules, keep incidents, notify.

Incidents are append-only `audit_events` rows (no migration): `incident.opened` and
`incident.resolved`, entity_type "incident", entity_id = the condition's stable key. An
incident is open while its latest row is `incident.opened`. The Observer writes nothing
else: it reads runs, approvals and audit events, and never changes business data,
budgets, suppliers, prices or configuration.
"""

import asyncio
import logging
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from opentelemetry.context import Context
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.models import Approval, AuditEvent, ResearchRun, WorkflowRun
from app.observability.metrics import (
    EVENTS,
    OBSERVER_EVALUATIONS,
    OBSERVER_LAST_RUN,
    OBSERVER_OPEN,
)
from app.observability.telemetry import provider
from app.observer.notify import Notifier, format_message
from app.observer.rules import Finding, RunInfo, Snapshot, Thresholds, evaluate
from app.schemas.observability import EvaluationOut, IncidentOut
from app.services.audit import record_audit

logger = logging.getLogger(__name__)
_TRACER = provider().get_tracer("dropgenius.observer")

OPENED = "incident.opened"
RESOLVED = "incident.resolved"
ENTITY = "incident"
# Postgres advisory-lock key ("DGOB"): one evaluation at a time across requests/loop.
EVALUATION_LOCK = 0x44_47_4F_42
SCAN_LIMIT = 2000


def _info(run: WorkflowRun) -> RunInfo:
    return RunInfo(id=str(run.id), status=run.status, error=run.error, updated_at=run.updated_at)


def build_snapshot(
    db: Session,
    *,
    now: datetime,
    thresholds: Thresholds,
    dependencies: dict[str, str] | None = None,
    provider_health: dict[str, str] | None = None,
    traces_for: Callable[[uuid.UUID], list[str]] | None = None,
) -> Snapshot:
    """Read-only view of recent activity."""
    since = now - timedelta(minutes=thresholds.window_minutes)
    failed = db.scalars(
        select(WorkflowRun)
        .where(WorkflowRun.status == "failed", WorkflowRun.updated_at >= since)
        .order_by(WorkflowRun.updated_at.desc())
        .limit(100)
    ).all()
    stuck = db.scalars(
        select(WorkflowRun)
        .where(
            WorkflowRun.status == "running",
            WorkflowRun.updated_at < now - timedelta(minutes=thresholds.stuck_minutes),
        )
        .limit(50)
    ).all()
    old_pending = db.scalar(
        select(func.count())
        .select_from(Approval)
        .where(
            Approval.status == "pending",
            Approval.created_at < now - timedelta(hours=thresholds.approval_age_hours),
        )
    )
    research_failed = db.scalar(
        select(func.count())
        .select_from(ResearchRun)
        .where(ResearchRun.status == "failed", ResearchRun.finished_at >= since)
    )
    blocked = db.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.action == "auth.login_rate_limited", AuditEvent.created_at >= since)
    )
    traces: dict[str, list[str]] = {}
    if traces_for is not None:
        for run in [*failed[:20], *stuck[:20]]:
            try:
                traces[str(run.id)] = traces_for(run.id)
            except Exception as exc:  # noqa: BLE001 - a missing trace link is not fatal
                logger.warning("Observer could not read traces (%s)", type(exc).__name__)
    return Snapshot(
        now=now,
        failed_runs=[_info(r) for r in failed],
        stuck_runs=[_info(r) for r in stuck],
        old_pending_approvals=int(old_pending or 0),
        failed_research_runs=int(research_failed or 0),
        login_rate_limited=int(blocked or 0),
        events=EVENTS.since(since.timestamp()),
        dependencies=dict(dependencies or {}),
        provider_health=dict(provider_health or {}),
        traces=traces,
    )


def _latest_rows(db: Session) -> dict[str, AuditEvent]:
    """Latest incident row per condition key, for every key (Postgres DISTINCT ON), so a
    long-open incident is never forgotten and opened again."""
    rows = db.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.entity_type == ENTITY,
            AuditEvent.action.in_((OPENED, RESOLVED)),
            AuditEvent.entity_id.is_not(None),
        )
        .ext(distinct_on(AuditEvent.entity_id))
        .order_by(AuditEvent.entity_id, AuditEvent.created_at.desc(), AuditEvent.id.desc())
    ).all()
    return {row.entity_id: row for row in rows if row.entity_id}


def open_incident_rows(db: Session) -> dict[str, AuditEvent]:
    return {k: r for k, r in _latest_rows(db).items() if r.action == OPENED}


def _details(f: Finding) -> dict[str, Any]:
    return {
        "fingerprint": f.fingerprint,
        "rule": f.rule,
        "severity": f.severity,
        "title": f.title,
        "summary": f.summary,
        "recommendation": f.recommendation,
        "subject": f.subject,
        "trace_ids": list(f.trace_ids),
        "run_ids": list(f.run_ids),
        "evidence": f.evidence,
    }


def _finding_from(details: dict[str, Any]) -> Finding:
    return Finding(
        rule=str(details.get("rule", "")),
        severity=details.get("severity", "warning"),
        subject=str(details.get("subject", "")),
        title=str(details.get("title", "")),
        summary=str(details.get("summary", "")),
        recommendation=str(details.get("recommendation", "")),
        trace_ids=tuple(details.get("trace_ids") or ()),
        run_ids=tuple(details.get("run_ids") or ()),
    )


@dataclass
class Evaluation:
    opened: list[Finding] = field(default_factory=list)
    resolved: list[Finding] = field(default_factory=list)
    open_count: int = 0


# One incident per event (a failed run): it leaves the window, nobody fixed it. Its end is
# recorded but not announced as "RESOLVED".
EVENT_RULES = frozenset({"workflow_failed"})
SPIKE_RULE = "workflow_failure_spike"


def reconcile(db: Session, findings: list[Finding], *, now: datetime) -> Evaluation:
    """Open incidents for new conditions, resolve ones that cleared (caller commits)."""
    db.execute(select(func.pg_advisory_xact_lock(EVALUATION_LOCK)))
    current = open_incident_rows(db)
    found = {f.key: f for f in findings}
    result = Evaluation()
    for key, finding in found.items():
        if key not in current:
            record_audit(
                db,
                action=OPENED,
                actor_user_id=None,
                request_id=None,
                entity_type=ENTITY,
                entity_id=key,
                details=_details(finding),
            )
            result.opened.append(finding)
    for key, row in current.items():
        if key not in found:
            finding = _finding_from(row.details)
            record_audit(
                db,
                action=RESOLVED,
                actor_user_id=None,
                request_id=None,
                entity_type=ENTITY,
                entity_id=key,
                details={
                    "fingerprint": finding.fingerprint,
                    "rule": finding.rule,
                    "opened_event_id": str(row.id),
                    "resolved_reason": (
                        "no longer in the time window"
                        if finding.rule in EVENT_RULES
                        else "condition cleared"
                    ),
                    "resolved_at": now.isoformat(),
                },
            )
            result.resolved.append(finding)
    result.open_count = len(found)
    by_severity = {"info": 0, "warning": 0, "critical": 0}
    for f in found.values():
        by_severity[f.severity] += 1
    for severity, count in by_severity.items():
        OBSERVER_OPEN.labels(severity).set(count)
    return result


def list_incidents(db: Session, *, status: str = "open", limit: int = 50) -> list[IncidentOut]:
    """Incidents, newest first. `status`: open, resolved or all.

    Built from the newest SCAN_LIMIT rows; incidents still open from before that window are
    added from the latest row per key, so the list agrees with the open count."""
    newest = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.entity_type == ENTITY, AuditEvent.action.in_((OPENED, RESOLVED)))
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(SCAN_LIMIT)
    ).all()
    seen = {row.id for row in newest}
    older_open = [r for r in open_incident_rows(db).values() if r.id not in seen]
    rows = sorted([*newest, *older_open], key=lambda r: (r.created_at, str(r.id)))
    incidents: list[IncidentOut] = []
    open_by_key: dict[str, int] = {}
    for row in rows:
        key = row.entity_id or ""
        d = row.details or {}
        if row.action == OPENED:
            open_by_key[key] = len(incidents)
            incidents.append(
                IncidentOut(
                    id=row.id,
                    fingerprint=str(d.get("fingerprint", "")),
                    rule=str(d.get("rule", "")),
                    severity=d.get("severity", "warning"),
                    title=str(d.get("title", "")),
                    summary=str(d.get("summary", "")),
                    recommendation=str(d.get("recommendation", "")),
                    status="open",
                    opened_at=row.created_at,
                    resolved_at=None,
                    subject=str(d.get("subject", "")),
                    trace_ids=[str(t) for t in d.get("trace_ids") or []],
                    run_ids=[str(r) for r in d.get("run_ids") or []],
                    evidence=dict(d.get("evidence") or {}),
                )
            )
        elif key in open_by_key:
            index = open_by_key.pop(key)
            incidents[index] = incidents[index].model_copy(
                update={"status": "resolved", "resolved_at": row.created_at}
            )
    if status != "all":
        incidents = [i for i in incidents if i.status == status]
    return list(reversed(incidents))[:limit]


# --- the running Observer ----------------------------------------------------------


class Observer:
    """Runs evaluations: from the background loop, or an admin's "evaluate now"."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        notifier: Notifier,
        thresholds: Thresholds | None = None,
        dependency_checks: Callable[[], dict[str, str]] | None = None,
        provider_health: Callable[[], dict[str, str]] | None = None,
        traces_for: Callable[[uuid.UUID], list[str]] | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.session_factory = session_factory
        self.notifier = notifier
        self.thresholds = thresholds or Thresholds()
        self.dependency_checks = dependency_checks
        self.provider_health = provider_health
        self.traces_for = traces_for
        self.clock = clock
        self.last_evaluation_at: datetime | None = None
        self.last_status: str | None = None
        self._lock = threading.Lock()
        self._db_down_notified = False

    def run_once(self) -> EvaluationOut:
        # One trace root per evaluation (its DB and probe calls nest under it), on a tracer
        # Langfuse does not export: a check every minute is not an AI trace.
        with self._lock, _TRACER.start_as_current_span("observer evaluate", context=Context()):
            return self._run_once()

    def _run_once(self) -> EvaluationOut:
        now = self.clock()
        deps = self._safe(self.dependency_checks)
        health = self._safe(self.provider_health)
        try:
            db = self.session_factory()
            try:
                snapshot = build_snapshot(
                    db,
                    now=now,
                    thresholds=self.thresholds,
                    dependencies=deps,
                    provider_health=health,
                    traces_for=self.traces_for,
                )
                findings = evaluate(snapshot, self.thresholds)
                result = reconcile(db, findings, now=now)
                db.commit()
            finally:
                db.close()
        except Exception as exc:  # noqa: BLE001 - the Observer must survive a DB outage
            self.last_status = "error"
            OBSERVER_EVALUATIONS.labels("error").inc()
            logger.warning("Observer evaluation failed (%s)", type(exc).__name__)
            self._notify_db_down(deps)
            return EvaluationOut(opened=0, resolved=0, open_incidents=0, notified=0)
        self._db_down_notified = False
        notified = 0
        spike = any(f.rule == SPIKE_RULE for f in result.opened)
        for finding in result.opened:
            if spike and finding.rule in EVENT_RULES:
                continue  # the spike message already summarises these runs
            notified += int(self.notifier.send(format_message(finding)))
        for finding in result.resolved:
            if finding.rule in EVENT_RULES:
                continue  # aged out of the window, not fixed: no "RESOLVED" message
            notified += int(self.notifier.send(format_message(finding, resolved=True)))
        self.last_evaluation_at = now
        self.last_status = "ok"
        OBSERVER_EVALUATIONS.labels("ok").inc()
        OBSERVER_LAST_RUN.set(time.time())
        return EvaluationOut(
            opened=len(result.opened),
            resolved=len(result.resolved),
            open_incidents=result.open_count,
            notified=notified,
        )

    def _notify_db_down(self, deps: dict[str, str]) -> None:
        """Without the database no incident can be stored: alert once per outage."""
        if self._db_down_notified:
            return
        self._db_down_notified = True
        finding = Finding(
            "dependency_down",
            "critical",
            "postgres",
            "The Observer cannot reach the database",
            f"Evaluation failed; readiness: {deps.get('postgres', 'unknown')}.",
            "Check that Docker Desktop and the Postgres container are running.",
        )
        self.notifier.send(format_message(finding))

    @staticmethod
    def _safe(fn: Callable[[], dict[str, str]] | None) -> dict[str, str]:
        if fn is None:
            return {}
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - one failing probe must not stop the rest
            logger.warning("Observer probe failed (%s)", type(exc).__name__)
            return {}


async def run_loop(observer: Observer, interval_seconds: int, first_delay: float = 10.0) -> None:
    """Evaluate every `interval_seconds` until cancelled (app shutdown)."""
    await asyncio.sleep(min(first_delay, interval_seconds))
    while True:
        try:
            await asyncio.to_thread(observer.run_once)
        except Exception as exc:  # noqa: BLE001 - keep the loop alive
            logger.warning("Observer loop error (%s)", type(exc).__name__)
        await asyncio.sleep(interval_seconds)
