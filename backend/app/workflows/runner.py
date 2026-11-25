"""Run and resume the product pipeline, with LangGraph checkpoints in PostgreSQL.

The graph's own state says where a run is; `workflow_runs` (the system of record) is
updated from it after every step so the API and dashboard never read LangGraph internals.
"""

import logging
import threading
import uuid
from typing import Any

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Approval, WorkflowRun
from app.research.service import ResearchConnectors, SessionScope
from app.workflows.pipeline import build_pipeline

logger = logging.getLogger(__name__)

RECURSION_LIMIT = 25
RESUME = "continue"  # never None: LangGraph 1.2.20 fails on Command(resume=None)
WAITING_MESSAGES = {
    "approval": "Waiting for an admin to approve.",
}


def _conninfo(database_url: str) -> str:
    """SQLAlchemy URL (postgresql+psycopg://) -> libpq URL (postgresql://)."""
    return database_url.replace("postgresql+psycopg://", "postgresql://", 1)


class Checkpoints:
    """A lazily opened connection pool + PostgresSaver. `setup()` (which creates the
    library's own checkpoint tables) runs once, on first use, so the app still starts
    when the database is briefly unavailable."""

    def __init__(self, database_url: str) -> None:
        self._conninfo = _conninfo(database_url)
        self._pool: ConnectionPool[Any] | None = None
        self._saver: PostgresSaver | None = None
        self._lock = threading.Lock()

    def saver(self) -> PostgresSaver:
        with self._lock:
            if self._saver is None:
                pool: ConnectionPool[Any] = ConnectionPool(
                    self._conninfo,
                    min_size=1,
                    max_size=4,
                    kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0},
                    open=True,
                )
                saver = PostgresSaver(pool)
                saver.setup()
                self._pool, self._saver = pool, saver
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
    run.status = "failed" if outcome in ("failed", "stale") else "completed"


def run_pipeline(
    run_id: uuid.UUID,
    *,
    resume: bool,
    session_scope: SessionScope,
    checkpointer: Any,
    connectors: ResearchConnectors,
    settings: Settings,
) -> None:
    """Start (resume=False) or continue (resume=True) a run. Never raises: an unexpected
    failure is recorded on the run."""
    graph = build_pipeline(
        checkpointer=checkpointer,
        session_scope=session_scope,
        connectors=connectors,
        settings=settings,
    )
    config: Any = {"configurable": {"thread_id": str(run_id)}, "recursion_limit": RECURSION_LIMIT}
    try:
        with session_scope() as db:
            run = db.get(WorkflowRun, run_id)
            if run is None:
                return
            run.status = "running"
            if resume:
                run.resume_count += 1
            state = {
                "run_id": str(run.id),
                "product_id": str(run.product_id),
                "selling_price": str(run.selling_price),
                "actor_id": str(run.created_by_id),
            }
            db.commit()
        result = graph.invoke(Command(resume=RESUME) if resume else state, config)
        with session_scope() as db:
            run = db.get(WorkflowRun, run_id)
            if run is not None:
                _apply(run, result)
                db.commit()
    except Exception as exc:  # noqa: BLE001 - background task: record, never propagate
        logger.warning("Workflow %s failed (%s)", run_id, type(exc).__name__)
        with session_scope() as db:
            db.rollback()
            run = db.get(WorkflowRun, run_id)
            if run is not None:
                run.status = "failed"
                run.error = f"Unexpected error ({type(exc).__name__})"
                db.commit()


def latest_approval(db: Session, run_id: uuid.UUID) -> Approval | None:
    return db.scalars(
        select(Approval)
        .where(Approval.run_id == run_id)
        .order_by(Approval.created_at.desc(), Approval.id.desc())
    ).first()
