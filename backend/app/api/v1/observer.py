"""/api/v1/workflows/{id}/traces and /api/v1/observer (Phase 8).

Reading only, except POST /observer/evaluate (admins), which writes nothing but the
Observer's own incident audit rows. GETs never write.
"""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import DbSession, get_checkpointer, require_roles
from app.models import User, WorkflowRun
from app.observer.service import Observer, list_incidents, open_incident_rows
from app.schemas.observability import (
    EvaluationOut,
    IncidentOut,
    ObserverStatusOut,
    WorkflowTraceOut,
)
from app.workflows.runner import workflow_traces

router = APIRouter(tags=["observability"])

Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]
Staff = Annotated[User, Depends(require_roles("admin", "operator"))]
Admin = Annotated[User, Depends(require_roles("admin"))]
Checkpointer = Annotated[Any, Depends(get_checkpointer)]


def get_observer(request: Request) -> Observer:
    observer: Observer = request.app.state.observer
    return observer


ObserverDep = Annotated[Observer, Depends(get_observer)]


@router.get("/workflows/{run_id}/traces")
def list_run_traces(
    run_id: uuid.UUID, request: Request, db: DbSession, user: Reader, checkpointer: Checkpointer
) -> list[WorkflowTraceOut]:
    """Trace ids of this run's passes (newest first), with a link to each trace in Jaeger.
    The same ids work in Langfuse when Langfuse tracing is on."""
    if db.get(WorkflowRun, run_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workflow run not found")
    base = request.app.state.settings.jaeger_ui_url.rstrip("/")
    return [
        WorkflowTraceOut(
            trace_id=ref.trace_id,
            request_id=ref.request_id,
            seen_at=ref.seen_at,
            jaeger_url=f"{base}/trace/{ref.trace_id}",
        )
        for ref in workflow_traces(checkpointer, run_id)
    ]


@router.get("/observer/incidents")
def incidents(
    db: DbSession,
    user: Staff,
    status_filter: Annotated[Literal["open", "resolved", "all"], Query(alias="status")] = "open",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[IncidentOut]:
    """Incidents found by the Observer's deterministic rules, newest first."""
    return list_incidents(db, status=status_filter, limit=limit)


@router.get("/observer/status")
def observer_status(
    request: Request, db: DbSession, user: Staff, observer: ObserverDep
) -> ObserverStatusOut:
    settings = request.app.state.settings
    return ObserverStatusOut(
        enabled=bool(getattr(request.app.state, "observer_running", False)),
        interval_seconds=settings.observer_interval_seconds,
        last_evaluation_at=observer.last_evaluation_at,
        last_status=observer.last_status,
        notifier="telegram" if observer.notifier.channel == "telegram" else "dry_run",
        open_incidents=len(open_incident_rows(db)),
    )


@router.post("/observer/evaluate")
def evaluate_now(user: Admin, observer: ObserverDep) -> EvaluationOut:
    """Admins: run the rules now. Writes only incident records (audit events)."""
    return observer.run_once()
