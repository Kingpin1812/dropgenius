"""/api/v1/workflows/{id}/traces and /api/v1/observer (Phase 8).

Reading only, except POST /observer/evaluate (admins), which writes nothing but the
Observer's own incident audit rows. GETs never write.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import DbSession, get_checkpointer, require_roles
from app.models import User, WorkflowRun
from app.schemas.observability import WorkflowTraceOut
from app.workflows.runner import workflow_traces

router = APIRouter(tags=["observability"])

Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]
Checkpointer = Annotated[Any, Depends(get_checkpointer)]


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
