"""Run and resume the product pipeline, with LangGraph checkpoints in PostgreSQL.

The graph's own state says where a run is; `workflow_runs` (the system of record) is
updated from it after every step so the API and dashboard never read LangGraph internals.
"""

import logging
import threading
import uuid
from typing import Any

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from psycopg.rows import DictRow, dict_row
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
