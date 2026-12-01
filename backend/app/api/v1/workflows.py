"""/api/v1/workflows and /api/v1/approvals.

Admins and operators start and continue pipelines; only admins decide approvals. The
decision is bound to the payload hash the admin saw, then the run continues.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from sqlalchemy import select

from app.api.deps import (
    DbSession,
    get_checkpointer,
    get_research_connectors,
    get_session_scope,
    get_store,
    require_roles,
)
from app.models import Approval, User, WorkflowRun
from app.observability.telemetry import inject_context
from app.research.service import ResearchConnectors, SessionScope
from app.schemas.workflows import ApprovalOut, DecisionIn, PipelineStartIn, WorkflowRunOut
from app.services import catalog
from app.workflows import approvals as approval_service
from app.workflows.runner import (
    INTERRUPTED,
    claim_run,
    is_orphaned,
    latest_approval,
    lock_run,
    recover_orphaned_runs,
    run_pipeline,
)

router = APIRouter(tags=["workflows"])

Admin = Annotated[User, Depends(require_roles("admin"))]
Writer = Annotated[User, Depends(require_roles("admin", "operator"))]
Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]
Scope = Annotated[SessionScope, Depends(get_session_scope)]
Connectors = Annotated[ResearchConnectors, Depends(get_research_connectors)]
Checkpointer = Annotated[Any, Depends(get_checkpointer)]
Store = Annotated[Any, Depends(get_store)]

ACTIVE = ("running", "waiting_input", "waiting_approval")


def _run_out(db: DbSession, run: WorkflowRun, *, boot_id: str | None = None) -> WorkflowRunOut:
    """API view of a run. A run still marked running by an earlier server process is shown
    as interrupted (it is failed for real when its product starts a new run)."""
    approval = latest_approval(db, run.id)
    update: dict[str, object] = {"approval_id": approval.id if approval else None}
    if boot_id is not None and is_orphaned(run, boot_id=boot_id):
        update.update(status="failed", error=INTERRUPTED)
    return WorkflowRunOut.model_validate(run).model_copy(update=update)


def _get_run(db: DbSession, run_id: uuid.UUID) -> WorkflowRun:
    run = db.get(WorkflowRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workflow run not found")
    return run


def continue_run(
    background: BackgroundTasks,
    run_id: uuid.UUID,
    *,
    resume: bool,
    scope: SessionScope,
    checkpointer: Any,
    connectors: ResearchConnectors,
    request: Request,
    store: Any = None,
) -> None:
    """Run (or continue) a workflow after the response, in this process."""
    background.add_task(
        run_pipeline,
        run_id,
        resume=resume,
        session_scope=scope,
        checkpointer=checkpointer,
        connectors=connectors,
        settings=request.app.state.settings,
        executor_id=request.app.state.boot_id,
        store=store,
        trace_context=inject_context(),  # the run continues this request's trace
        request_id=getattr(request.state, "request_id", None),
    )


@router.post("/workflows/product-pipeline", status_code=status.HTTP_202_ACCEPTED)
def start_pipeline(
    body: PipelineStartIn,
    request: Request,
    background: BackgroundTasks,
    db: DbSession,
    user: Writer,
    scope: Scope,
    connectors: Connectors,
    checkpointer: Checkpointer,
) -> WorkflowRunOut:
    """Start the supervised pipeline for a product: supplier leads, preferred offer,
    validation, then a human approval. It runs in the background: poll GET /workflows/{id}."""
    product = catalog.get_product(db, body.product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    # Lock the product row so two simultaneous starts cannot both pass this check.
    db.execute(select(type(product).id).where(type(product).id == product.id).with_for_update())
    recover_orphaned_runs(db, product.id, boot_id=request.app.state.boot_id)
    active = db.scalars(
        select(WorkflowRun.id).where(
            WorkflowRun.product_id == product.id, WorkflowRun.status.in_(ACTIVE)
        )
    ).first()
    if active is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A workflow is already active for this product"
        )
    run = WorkflowRun(
        kind="product_pipeline",
        product_id=product.id,
        status="running",
        selling_price=body.selling_price,
        resume_count=0,
        created_by_id=user.id,
        executor_id=request.app.state.boot_id,
    )
    db.add(run)
    db.commit()
    continue_run(
        background,
        run.id,
        resume=False,
        scope=scope,
        checkpointer=checkpointer,
        connectors=connectors,
        request=request,
    )
    return _run_out(db, run)


@router.get("/workflows")
def list_runs(
    request: Request,
    db: DbSession,
    user: Reader,
    product_id: uuid.UUID | None = None,
    kind: Annotated[str | None, Query(pattern="^(product_pipeline|publish_listing)$")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[WorkflowRunOut]:
    query = select(WorkflowRun).order_by(WorkflowRun.created_at.desc(), WorkflowRun.id.desc())
    if product_id is not None:
        query = query.where(WorkflowRun.product_id == product_id)
    if kind is not None:
        query = query.where(WorkflowRun.kind == kind)
    boot_id = request.app.state.boot_id
    return [_run_out(db, r, boot_id=boot_id) for r in db.scalars(query.limit(limit))]


@router.get("/workflows/{run_id}")
def get_run(run_id: uuid.UUID, request: Request, db: DbSession, user: Reader) -> WorkflowRunOut:
    run = _get_run(db, run_id)
    db.refresh(run)  # background work may have changed it
    return _run_out(db, run, boot_id=request.app.state.boot_id)


@router.post("/workflows/{run_id}/resume", status_code=status.HTTP_202_ACCEPTED)
def resume_run(
    run_id: uuid.UUID,
    request: Request,
    background: BackgroundTasks,
    db: DbSession,
    user: Writer,
    scope: Scope,
    connectors: Connectors,
    checkpointer: Checkpointer,
) -> WorkflowRunOut:
    """Continue a run that waits for you (e.g. after you marked a preferred offer).
    A run waiting for an approval continues only through an admin decision."""
    run = _get_run(db, run_id)
    # One Continue wins: the status switch is atomic, so a double click cannot resume twice.
    if not claim_run(db, run.id, expected="waiting_input", executor_id=request.app.state.boot_id):
        db.rollback()
        db.refresh(run)
        if run.status == "waiting_approval":
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "This run is waiting for an approval decision, not for input",
            )
        raise HTTPException(status.HTTP_409_CONFLICT, "This run is not waiting")
    db.commit()
    db.refresh(run)
    continue_run(
        background,
        run.id,
        resume=True,
        scope=scope,
        checkpointer=checkpointer,
        connectors=connectors,
        request=request,
    )
    return _run_out(db, run)


@router.get("/approvals")
def list_approvals(
    db: DbSession,
    user: Reader,
    status_filter: Annotated[
        str | None, Query(alias="status", pattern="^(pending|approved|rejected|stale)$")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[ApprovalOut]:
    query = select(Approval).order_by(Approval.created_at.desc(), Approval.id.desc())
    if status_filter:
        query = query.where(Approval.status == status_filter)
    return [ApprovalOut.model_validate(a) for a in db.scalars(query.limit(limit))]


@router.get("/approvals/{approval_id}")
def get_approval(approval_id: uuid.UUID, db: DbSession, user: Reader) -> ApprovalOut:
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approval not found")
    return ApprovalOut.model_validate(approval)


@router.post("/approvals/{approval_id}/decision")
def decide(
    approval_id: uuid.UUID,
    body: DecisionIn,
    request: Request,
    background: BackgroundTasks,
    db: DbSession,
    user: Admin,
    scope: Scope,
    connectors: Connectors,
    checkpointer: Checkpointer,
    store: Store,
) -> ApprovalOut:
    """Admins only: approve or reject exactly the action you were shown (quote its hash).
    The workflow then continues; it re-checks the details before doing anything."""
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approval not found")
    # Lock order (run, then approval) matches the runner, so a decision and the runner
    # recording a pause never interleave: one of them always continues the run.
    run = lock_run(db, approval.run_id)
    approval_service.lock(db, approval)
    current = latest_approval(db, approval.run_id)
    if (
        approval.status == "pending"
        and body.payload_hash == approval.payload_hash
        and (
            run is None
            or run.status not in ("waiting_approval", "running")
            or current is None
            or current.id != approval.id
        )
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This workflow is no longer waiting for this approval"
        )
    try:
        approval_service.decide(
            db, approval, body.decision, body.reason, body.payload_hash, actor=user
        )
    except approval_service.AlreadyDecided:
        raise HTTPException(status.HTTP_409_CONFLICT, "This approval was already decided") from None
    except approval_service.HashMismatch:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This approval does not match what you saw. Reload and check it again.",
        ) from None
    resume = run is not None and run.status == "waiting_approval"
    if resume and run is not None:
        run.status = "running"  # this request continues it; nobody else can
        run.executor_id = request.app.state.boot_id
    # Otherwise the run is still recording its pause: the runner sees the decision and
    # continues by itself (runner.record_pass).
    db.commit()
    if resume and run is not None:
        continue_run(
            background,
            run.id,
            resume=True,
            scope=scope,
            checkpointer=checkpointer,
            connectors=connectors,
            request=request,
            store=store,
        )
    return ApprovalOut.model_validate(approval)
