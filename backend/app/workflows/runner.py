"""Run and resume the product pipeline, with LangGraph checkpoints in PostgreSQL.

The graph's own state says where a run is; `workflow_runs` (the system of record) is
updated from it after every step so the API and dashboard never read LangGraph internals.
"""

import logging
import threading
import time
import uuid
from typing import Any, NamedTuple

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Approval, WorkflowRun
from app.observability.metrics import WORKFLOW_DURATION, WORKFLOW_PASSES
from app.observability.spans import mark_error, observed
from app.observability.telemetry import continued_context, current_trace_id
from app.research.service import ResearchConnectors, SessionScope
from app.workflows import approvals
from app.workflows.listing import KIND as LISTING_KIND
from app.workflows.listing import build_listing_graph
from app.workflows.pipeline import build_pipeline

logger = logging.getLogger(__name__)

KIND = "product_pipeline"
KINDS = (KIND, LISTING_KIND)  # bounded metric label values
TRACE_KEY = "dg_trace_id"  # checkpoint metadata keys (Phase 8; no migration needed)
REQUEST_KEY = "dg_request_id"


class TraceRef(NamedTuple):
    trace_id: str
    request_id: str | None
    seen_at: str  # checkpoint timestamp (ISO 8601, UTC)


RECURSION_LIMIT = 25
RESUME = "continue"  # never None: LangGraph 1.2.20 fails on Command(resume=None)
MAX_PASSES = 3  # a decision that arrived while a pass was recording is picked up
INTERRUPTED = "Interrupted: the server restarted. Start the workflow again."
FAILED_OUTCOMES = ("failed", "stale", "store_error", "not_ready")
WAITING_MESSAGES = {
    "approval": "Waiting for an admin to approve.",
}


def _conninfo(database_url: str) -> str:
    """SQLAlchemy URL (postgresql+psycopg://) -> libpq URL (postgresql://)."""
    return database_url.replace("postgresql+psycopg://", "postgresql://", 1)


class CheckpointsUnavailable(RuntimeError):
    """LangGraph's checkpoint tables are not set up, so workflows cannot run."""


UNAVAILABLE = (
    "Workflows are unavailable: the database was not ready when the backend started. "
    "Check that PostgreSQL is running, then restart the backend."
)
CONNECT_TIMEOUT = 5  # seconds


class Checkpoints:
    """LangGraph's Postgres checkpoints: a connection pool + PostgresSaver.

    `setup()` creates the library's own tables. It runs at startup, never inside a request:
    its CREATE INDEX CONCURRENTLY waits for every open transaction holding a snapshot,
    including the calling request's own session, so inside a request it waits forever.
    `saver()` never changes the schema; it only checks that the setup is complete.
    """

    def __init__(self, database_url: str) -> None:
        self._conninfo = _conninfo(database_url)
        self._pool: ConnectionPool[Any] | None = None
        self._saver: PostgresSaver | None = None
        self._ready = False
        self._lock = threading.Lock()

    def _connect(self) -> psycopg.Connection[DictRow]:
        return psycopg.connect(
            self._conninfo,
            autocommit=True,
            row_factory=dict_row,
            prepare_threshold=0,
            connect_timeout=CONNECT_TIMEOUT,
        )

    def setup(self) -> None:
        """Create or upgrade LangGraph's tables. Call once at startup, before requests."""
        with self._connect() as conn:
            PostgresSaver(conn).setup()
        with self._lock:
            self._ready = True

    def _is_set_up(self) -> bool:
        """Read-only: have all of LangGraph's migrations been applied (by any process)?"""
        with self._connect() as conn:
            exists = conn.execute(
                "SELECT to_regclass('checkpoint_migrations') IS NOT NULL AS present"
            ).fetchone()
            if not exists or not exists["present"]:
                return False
            row = conn.execute("SELECT max(v) AS v FROM checkpoint_migrations").fetchone()
        return row is not None and row["v"] == len(PostgresSaver.MIGRATIONS) - 1

    def saver(self) -> PostgresSaver:
        with self._lock:
            if self._saver is None:
                if not self._ready:
                    try:
                        self._ready = self._is_set_up()
                    except psycopg.OperationalError as exc:
                        raise CheckpointsUnavailable(UNAVAILABLE) from exc
                    if not self._ready:
                        raise CheckpointsUnavailable(UNAVAILABLE)
                pool: ConnectionPool[Any] = ConnectionPool(
                    self._conninfo,
                    min_size=1,
                    max_size=4,
                    kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0},
                    open=True,
                )
                self._pool, self._saver = pool, PostgresSaver(pool)
            return self._saver

    def close(self) -> None:
        with self._lock:
            if self._pool is not None:
                self._pool.close()
            self._pool = self._saver = None


def _apply(run: WorkflowRun, result: dict[str, Any]) -> None:
    """Copy where the graph stopped onto the run record."""
    pending = result.get("__interrupt__") or []
    if pending:
        value = pending[0].value
        waiting_for = str(value.get("waiting_for", "input"))
        run.status = "waiting_approval" if waiting_for == "approval" else "waiting_input"
        run.waiting_for = waiting_for
        run.message = str(value.get("message") or WAITING_MESSAGES.get(waiting_for, ""))[:500]
        return
    outcome = result.get("outcome")
    run.waiting_for = None
    run.message = None
    run.outcome = str(outcome)[:40] if outcome else None
    run.error = str(result["error"])[:500] if result.get("error") else None
    run.status = "failed" if outcome in FAILED_OUTCOMES else "completed"


def claim_run(db: Session, run_id: uuid.UUID, *, expected: str, executor_id: str) -> bool:
    """Atomically move a run from `expected` to running (caller commits). True for exactly
    one caller: a second Continue (double click, two tabs) gets False."""
    result = db.execute(
        update(WorkflowRun)
        .where(WorkflowRun.id == run_id, WorkflowRun.status == expected)
        .values(status="running", executor_id=executor_id)
        .execution_options(synchronize_session=False)
    )
    db.flush()
    return bool(result.rowcount)  # type: ignore[attr-defined]


def lock_run(db: Session, run_id: uuid.UUID) -> WorkflowRun | None:
    """Lock the run row and refresh it. The runner and the decision endpoint both lock the
    run first, so "recording a pause" and "deciding" cannot interleave."""
    return db.execute(
        select(WorkflowRun)
        .where(WorkflowRun.id == run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()


def record_pass(db: Session, run_id: uuid.UUID, result: dict[str, Any]) -> bool:
    """Copy where the graph stopped onto the run (caller commits). Returns True when the
    run must continue at once: it paused for an approval that was already decided."""
    run = lock_run(db, run_id)
    if run is None:
        return False
    _apply(run, result)
    if run.status == "waiting_approval":
        approval = latest_approval(db, run.id)
        if approval is not None and approval.status != "pending":
            run.status = "running"
            run.resume_count += 1
            db.flush()
            return True
    elif run.status in ("completed", "failed"):
        approvals.close_pending(db, run.id)
    db.flush()
    return False


def is_orphaned(run: WorkflowRun, *, boot_id: str) -> bool:
    """Marked running by an earlier server process, so nothing will ever finish it."""
    return run.status == "running" and run.executor_id not in (None, boot_id)


def recover_orphaned_runs(db: Session, product_id: uuid.UUID, *, boot_id: str) -> int:
    """Fail this product's runs orphaned by a restart and close their approvals
    (caller commits). Assumes a single server process, as research runs do."""
    orphans = db.scalars(
        select(WorkflowRun)
        .where(
            WorkflowRun.product_id == product_id,
            WorkflowRun.status == "running",
            WorkflowRun.executor_id.is_not(None),
            WorkflowRun.executor_id != boot_id,
        )
        .with_for_update()
    ).all()
    for run in orphans:
        run.status, run.error = "failed", INTERRUPTED
        approvals.close_pending(db, run.id)
    db.flush()
    return len(orphans)


def run_pipeline(
    run_id: uuid.UUID,
    *,
    resume: bool,
    session_scope: SessionScope,
    checkpointer: Any,
    connectors: ResearchConnectors,
    settings: Settings,
    executor_id: str,
    store: Any = None,
    trace_context: dict[str, str] | None = None,
    request_id: str | None = None,
) -> None:
    """Start (resume=False) or continue (resume=True) a run of any kind. Never raises: an
    unexpected failure is recorded on the run, and its pending approval is closed.

    `trace_context` (W3C headers captured in the request) continues the request's trace,
    so one trace id covers request -> workflow -> nodes -> agent -> tool -> provider. The
    trace and request ids go into this pass's checkpoint metadata (no extra table)."""
    started = time.monotonic()
    status = "missing"
    with continued_context(trace_context):
        kind = _kind_of(session_scope, run_id)
        attrs = {
            "workflow.kind": kind,
            "workflow.run_id": str(run_id),
            "workflow.resume": resume,
            "dropgenius.request_id": request_id or "",
        }
        with observed(f"workflow {kind}", kind="chain", attributes=attrs) as span:
            _run_pass(
                run_id,
                resume=resume,
                session_scope=session_scope,
                checkpointer=checkpointer,
                connectors=connectors,
                settings=settings,
                executor_id=executor_id,
                store=store,
                metadata={TRACE_KEY: current_trace_id() or "", REQUEST_KEY: request_id or ""},
            )
            outcome = ""
            try:
                with session_scope() as db:
                    run = db.get(WorkflowRun, run_id)
                    if run is not None:
                        status, outcome = run.status, run.outcome or ""
            except Exception as exc:  # noqa: BLE001 - telemetry must never fail the runner
                logger.warning("Workflow %s status unreadable (%s)", run_id, type(exc).__name__)
            span.set_attribute("workflow.status", status)
            span.set_attribute("workflow.outcome", outcome)
            if status == "failed":
                mark_error(span, "Workflow failed")
                logger.warning("Workflow %s failed (outcome %s)", run_id, outcome or "none")
    WORKFLOW_PASSES.labels(kind, status).inc()
    WORKFLOW_DURATION.labels(kind).observe(time.monotonic() - started)


def _kind_of(session_scope: SessionScope, run_id: uuid.UUID) -> str:
    """The run's workflow kind, for span names and metric labels (never raises)."""
    try:
        with session_scope() as db:
            run = db.get(WorkflowRun, run_id)
            return run.kind if run is not None and run.kind in KINDS else KIND
    except Exception as exc:  # noqa: BLE001 - telemetry must never fail the runner
        logger.warning("Workflow %s kind unreadable (%s)", run_id, type(exc).__name__)
        return KIND


def workflow_traces(checkpointer: Any, run_id: uuid.UUID, limit: int = 200) -> list[TraceRef]:
    """Trace ids of a run's passes, newest first, read from checkpoint metadata."""
    config: Any = {"configurable": {"thread_id": str(run_id)}}
    refs: dict[str, TraceRef] = {}
    for item in checkpointer.list(config, limit=limit):  # newest checkpoint first
        meta = item.metadata or {}
        trace_id = str(meta.get(TRACE_KEY) or "")
        if not trace_id:
            continue
        ts = str((item.checkpoint or {}).get("ts") or "")
        request_id = str(meta.get(REQUEST_KEY) or "") or None
        # Keep the earliest timestamp of each pass (the last one seen).
        refs[trace_id] = TraceRef(trace_id, request_id, ts)
    return list(refs.values())


def _run_pass(
    run_id: uuid.UUID,
    *,
    resume: bool,
    session_scope: SessionScope,
    checkpointer: Any,
    connectors: ResearchConnectors,
    settings: Settings,
    executor_id: str,
    store: Any,
    metadata: dict[str, str],
) -> None:
    config: Any = {
        "configurable": {"thread_id": str(run_id)},
        "recursion_limit": RECURSION_LIMIT,
        "metadata": metadata,
    }
    try:
        with session_scope() as db:
            run = db.get(WorkflowRun, run_id)
            if run is None:
                return
            run.status = "running"
            run.executor_id = executor_id
            if resume:
                run.resume_count += 1
            kind = run.kind
            state: dict[str, str] = {
                "run_id": str(run.id),
                "product_id": str(run.product_id),
                "actor_id": str(run.created_by_id),
            }
            if kind != LISTING_KIND:
                state["selling_price"] = str(run.selling_price)
            db.commit()
        if kind == LISTING_KIND:
            graph = build_listing_graph(
                checkpointer=checkpointer,
                session_scope=session_scope,
                settings=settings,
                store=store,
            )
        else:
            graph = build_pipeline(
                checkpointer=checkpointer,
                session_scope=session_scope,
                connectors=connectors,
                settings=settings,
            )
        command: Any = Command(resume=RESUME) if resume else state
        for _ in range(MAX_PASSES):
            result = graph.invoke(command, config)
            with session_scope() as db:
                again = record_pass(db, run_id, result)
                db.commit()
            if not again:
                break
            command = Command(resume=RESUME)
    except Exception as exc:  # noqa: BLE001 - background task: record, never propagate
        logger.warning("Workflow %s failed (%s)", run_id, type(exc).__name__)
        with session_scope() as db:
            db.rollback()
            run = db.get(WorkflowRun, run_id)
            if run is not None:
                run.status = "failed"
                run.error = f"Unexpected error ({type(exc).__name__})"
                approvals.close_pending(db, run.id)
                db.commit()


def latest_approval(db: Session, run_id: uuid.UUID) -> Approval | None:
    return db.scalars(
        select(Approval)
        .where(Approval.run_id == run_id)
        .order_by(Approval.created_at.desc(), Approval.id.desc())
    ).first()
