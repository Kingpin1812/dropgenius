"""Response models for traces and Observer incidents (Phase 8)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel


class WorkflowTraceOut(BaseModel):
    """One pass of a workflow run (start or continue) and where to see its trace."""

    trace_id: str
    request_id: str | None
    seen_at: str
    jaeger_url: str


class IncidentOut(BaseModel):
    id: uuid.UUID  # the incident.opened audit event
    fingerprint: str
    rule: str
    severity: Literal["info", "warning", "critical"]
    title: str
    summary: str
    recommendation: str
    status: Literal["open", "resolved"]
    opened_at: datetime
    resolved_at: datetime | None
    subject: str
    trace_ids: list[str]
    run_ids: list[str]
    evidence: dict[str, Any]


class ObserverStatusOut(BaseModel):
    enabled: bool
    interval_seconds: int
    last_evaluation_at: datetime | None
    last_status: str | None
    notifier: Literal["telegram", "dry_run"]
    open_incidents: int


class EvaluationOut(BaseModel):
    opened: int
    resolved: int
    open_incidents: int
    notified: int
