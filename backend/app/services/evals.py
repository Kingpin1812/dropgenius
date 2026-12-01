"""Evaluation runs started from the API, saved in `eval_runs` (callers commit).

Replay runs finish inside the request. Live runs use the local model and run in the
background, one at a time per server process. A run only ever writes its own row and an
audit event: it never touches products, stores or workflows.
"""

import logging
import threading
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.evals.baseline import BaselineMismatch, Comparison, compare
from app.evals.datasets import AGENTS, AgentName, DatasetError, LoadedDataset, load_dataset
from app.evals.files import SetupError, load_baseline, load_recording
from app.evals.prompts import prompt_version_of
from app.evals.providers import MissingRecording, RecordingProvider, ReplayProvider
from app.evals.report import EvalReport
from app.evals.runner import run_dataset
from app.llm.errors import LLMError
from app.llm.provider import LLMProvider
from app.models import EvalRun, User
from app.research.service import SessionScope
from app.services.audit import record_audit

logger = logging.getLogger(__name__)

INTERRUPTED = "Interrupted: the server restarted. Start the evaluation again."
LIVE_LOCK = threading.Lock()  # one live (model) evaluation at a time in this process
SETUP_ERRORS = (DatasetError, SetupError, BaselineMismatch, MissingRecording)


def datasets() -> list[LoadedDataset]:
    return [load_dataset(agent) for agent in AGENTS]


def recover_interrupted(db: Session, *, boot_id: str) -> int:
    """Fail running runs owned by an earlier server process (caller commits)."""
    stale = db.scalars(
        select(EvalRun).where(
            EvalRun.status == "running",
            EvalRun.executor_id.is_not(None),
            EvalRun.executor_id != boot_id,
        )
    ).all()
    now = datetime.now(UTC)
    for run in stale:
        run.status, run.error, run.finished_at = "failed", INTERRUPTED, now
    db.flush()
    return len(stale)


def start_run(
    db: Session,
    *,
    agent: AgentName,
    mode: str,
    model: str,
    user: User,
    boot_id: str,
    request_id: str | None,
) -> EvalRun:
    recover_interrupted(db, boot_id=boot_id)
    loaded = load_dataset(agent)  # DatasetError → the caller answers 409
    run = EvalRun(
        agent=agent,
        dataset_version=loaded.dataset.version,
        dataset_sha256=loaded.sha256,
        prompt_version=prompt_version_of(agent),
        model=model,
        mode=mode,
        status="running",
        executor_id=boot_id,
        created_by_id=user.id,
        started_at=datetime.now(UTC),
    )
    db.add(run)
    db.flush()
    record_audit(
        db,
        action="eval.run_started",
        actor_user_id=user.id,
        request_id=request_id,
        entity_type="eval_run",
        entity_id=str(run.id),
        details={"agent": agent, "mode": mode, "model": model},
    )
    return run


def _finish(db: Session, run: EvalRun, report: EvalReport, comparison: Comparison) -> None:
    run.status = "completed"
    run.model = report.model
    run.metrics = {k: v.model_dump() for k, v in report.metrics.items()}
    run.comparison = comparison.model_dump(mode="json")
    run.blocking = comparison.blocking
    run.case_count = len(report.cases)
    run.failed_cases = [
        {
            "case_id": c.case_id,
            "critical": c.critical,
            "metrics": [m.name for m in c.metrics if not m.passed],
        }
        for c in report.cases
        if not c.passed
    ]
    run.report = report.model_dump(mode="json")
    run.finished_at = datetime.now(UTC)


def _fail(run: EvalRun, message: str) -> None:
    run.status, run.error, run.finished_at = "failed", message[:300], datetime.now(UTC)


def _audit_finish(db: Session, run: EvalRun) -> None:
    record_audit(
        db,
        action="eval.run_finished",
        actor_user_id=run.created_by_id,
        request_id=None,
        entity_type="eval_run",
        entity_id=str(run.id),
        details={"status": run.status, "blocking": run.blocking, "error": run.error},
    )


def run_replay(db: Session, run: EvalRun, settings: Settings) -> None:
    """Replay the committed recording against the baseline, inside the request."""
    agent: AgentName = run.agent  # type: ignore[assignment]
    try:
        loaded = load_dataset(agent)
        baseline = load_baseline(agent)
        wanted = baseline.model if baseline is not None else settings.active_model
        recording = load_recording(loaded, wanted)
        report = run_dataset(
            loaded, ReplayProvider(recording.cases, model=recording.model), settings, "replay"
        )
        _finish(db, run, report, compare(report, baseline, loaded.dataset.thresholds))
    except SETUP_ERRORS as exc:
        _fail(run, str(exc))
    _audit_finish(db, run)
    db.flush()


def run_live(
    session_scope: SessionScope,
    run_id: uuid.UUID,
    *,
    settings: Settings,
    provider: LLMProvider,
    lock: threading.Lock,
) -> None:
    """Background task: run the dataset with the real model. Always releases `lock`."""
    try:
        with session_scope() as db:
            run = db.get(EvalRun, run_id)
            if run is None:
                return
            agent: AgentName = run.agent  # type: ignore[assignment]
            db.commit()  # no transaction stays open during the model calls
            report: EvalReport | None = None
            comparison: Comparison | None = None
            error: str | None = None
            try:
                loaded = load_dataset(agent)
                report = run_dataset(loaded, RecordingProvider(provider), settings, "live")
                comparison = compare(report, load_baseline(agent), loaded.dataset.thresholds)
            except SETUP_ERRORS as exc:
                error = str(exc)
            except LLMError as exc:
                error = f"The AI model failed ({type(exc).__name__}). Is Ollama running?"
            except Exception as exc:  # noqa: BLE001 - background task: record, never raise
                logger.warning("Evaluation %s failed (%s)", run_id, type(exc).__name__)
                error = f"Unexpected error ({type(exc).__name__})"
            run = db.get(EvalRun, run_id)
            if run is None:
                return
            if report is not None and comparison is not None:
                _finish(db, run, report, comparison)
            else:
                _fail(run, error or "Failed")
            _audit_finish(db, run)
            db.commit()
    except Exception as exc:  # noqa: BLE001 - last resort: never leave a run "running"
        logger.warning("Evaluation %s could not be saved (%s)", run_id, type(exc).__name__)
        _mark_failed_last_resort(session_scope, run_id)
    finally:
        lock.release()


def _mark_failed_last_resort(session_scope: SessionScope, run_id: uuid.UUID) -> None:
    try:
        with session_scope() as db:
            db.rollback()
            run = db.get(EvalRun, run_id)
            if run is not None and run.status == "running":
                _fail(run, "Could not save the result. Try again.")
                db.commit()
    except Exception as exc:  # noqa: BLE001 - nothing more can be done here
        logger.warning("Evaluation %s left unsaved (%s)", run_id, type(exc).__name__)


def list_runs(db: Session, *, agent: str | None, limit: int, offset: int) -> list[EvalRun]:
    query = select(EvalRun).order_by(EvalRun.created_at.desc(), EvalRun.id.desc())
    if agent:
        query = query.where(EvalRun.agent == agent)
    return list(db.scalars(query.limit(limit).offset(offset)))


def detail(run: EvalRun) -> dict[str, Any]:
    cases = (run.report or {}).get("cases", [])
    return {"comparison": run.comparison, "cases": cases}
