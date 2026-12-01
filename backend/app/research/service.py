"""Research runs: start, execute in the background, persist, shortlist.

A run never raises out of `execute_run`: any failure is recorded on the run. Each step
commits so progress is visible and `updated_at` acts as a heartbeat; a run whose
heartbeat is older than RESEARCH_RUN_TIMEOUT_MINUTES no longer blocks new runs.
"""

import logging
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.trend_candidates import extract_trend_candidates
from app.core.config import Settings
from app.llm.errors import LLMError
from app.llm.provider import LLMProvider
from app.models import CandidateEvidence, Product, ProductCandidate, ResearchRun, User
from app.observability.metrics import AGENT_RUNS
from app.observability.spans import finish_tool, tool_span
from app.observability.tracing import TracingState, traced_workflow
from app.research.scoring import (
    SCORE_VERSION,
    RawCandidate,
    dedupe_candidates,
    normalize_name,
    parse_approx_traffic,
    score_candidate,
)
from app.research.types import ConnectorHealth, ConnectorResult, ConnectorStatus, ResearchConnector
from app.schemas.research import ResearchRunCreate
from app.services.audit import record_audit

logger = logging.getLogger(__name__)

SessionScope = Callable[[], AbstractContextManager[Session]]
ACTIVE_STATUSES = ("queued", "running")
EVIDENCE_PER_SOURCE = 5
# Worst status wins when one connector is called several times in a run.
_SEVERITY: dict[str, int] = {
    "success": 0,
    "partial": 1,
    "not_configured": 2,
    "unavailable": 3,
    "error": 4,
}


INTERRUPTED = "Interrupted (server restarted)"
AGENTS_DISABLED = "AI features are disabled (AGENTS_ENABLED=false)"
# Postgres advisory-lock key ("DGRS") that serialises run starts across requests.
RESEARCH_START_LOCK = 0x44_47_52_53


class RunConflict(Exception):
    pass


class AgentsDisabled(Exception):
    """The AGENTS_ENABLED kill switch is off: research must not call any source."""


class CandidateAlreadyShortlisted(Exception):
    pass


class TrendsSource(Protocol):
    name: str

    def health_check(self) -> ConnectorHealth: ...

    def fetch_topics(self, *, geo: str, limit: int) -> ConnectorResult: ...


@dataclass
class ResearchConnectors:
    trends: TrendsSource
    searxng: ResearchConnector
    youtube: ResearchConnector

    def health(self) -> list[ConnectorHealth]:
        return [c.health_check() for c in (self.trends, self.searxng, self.youtube)]


# --- starting a run ----------------------------------------------------------------


def is_interrupted(run: ResearchRun, *, boot_id: str) -> bool:
    """Still marked active, but owned by an earlier server process (so nothing runs it)."""
    return (
        run.status in ACTIVE_STATUSES and run.executor_id is not None and run.executor_id != boot_id
    )


def recover_interrupted_runs(db: Session, *, boot_id: str) -> int:
    """Fail queued/running runs owned by an earlier server process (caller commits).

    Runs execute inside the server process, so after a restart nothing will finish
    them. Assumes a single server process (uvicorn's default).
    """
    stale = db.scalars(
        select(ResearchRun).where(
            ResearchRun.status.in_(ACTIVE_STATUSES),
            ResearchRun.executor_id.is_not(None),
            ResearchRun.executor_id != boot_id,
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
    params: ResearchRunCreate,
    actor: User,
    settings: Settings,
    request_id: str | None,
    boot_id: str,
) -> ResearchRun:
    """Create a queued run (caller commits).

    Raises AgentsDisabled when the kill switch is off, RunConflict while another is active.
    """
    if not settings.agents_enabled:
        raise AgentsDisabled
    # Held until the caller commits: a second, simultaneous start waits here, then sees
    # the first run and gets RunConflict (a double click must not start two runs).
    db.execute(select(func.pg_advisory_xact_lock(RESEARCH_START_LOCK)))
    recover_interrupted_runs(db, boot_id=boot_id)
    fresh_after = datetime.now(UTC) - timedelta(minutes=settings.research_run_timeout_minutes)
    active = db.scalars(
        select(ResearchRun.id).where(
            ResearchRun.status.in_(ACTIVE_STATUSES), ResearchRun.updated_at > fresh_after
        )
    ).first()
    if active is not None:
        raise RunConflict
    stored = params.model_copy(update={"geo": params.geo or settings.research_default_geo})
    run = ResearchRun(
        status="queued", params=stored.model_dump(), created_by_id=actor.id, executor_id=boot_id
    )
    db.add(run)
    db.flush()
    record_audit(
        db,
        action="research.run_started",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="research_run",
        entity_id=str(run.id),
        details={"use_trends": stored.use_trends, "manual_topics": len(stored.manual_topics)},
    )
    return run


# --- executing a run -----------------------------------------------------------------


def _worse(current: str | None, new: ConnectorStatus) -> str:
    if current is None or _SEVERITY[new] > _SEVERITY.get(current, 0):
        return new
    return current


def _guarded(name: str, call: Callable[[], ConnectorResult]) -> ConnectorResult:
    """Run one source call; any crash becomes an `error` status, never a failed run.
    Each call is a `tool <name>` span (Langfuse tool observation + OTel)."""
    with tool_span(name, name) as span:
        try:
            result = call()
        except Exception as exc:  # noqa: BLE001 - a broken source must not sink the run
            logger.warning("Research source %s failed (%s)", name, type(exc).__name__)
            result = ConnectorResult(
                connector=name,
                status="error",
                warnings=[f"{name} failed unexpectedly ({type(exc).__name__})"],
            )
        finish_tool(span, result.status)
        return result


def _heartbeat(db: Session, run: ResearchRun) -> None:
    """Prove the run is alive: move updated_at explicitly, then commit.

    Assigning an equal value emits no UPDATE, so `onupdate` alone can't be relied on.
    """
    run.updated_at = datetime.now(UTC)
    db.commit()


def _add_unique(items: list[str], new: list[str]) -> None:
    items.extend(w for w in new if w not in items)


def execute_run(
    run_id: uuid.UUID,
    *,
    session_scope: SessionScope,
    connectors: ResearchConnectors,
    provider: LLMProvider | None,
    tracing: TracingState,
    settings: Settings,
    user_id: str,
    request_id: str | None,
) -> None:
    """Run the research pipeline for `run_id`. Never raises; failures land on the run."""
    try:
        with session_scope() as db:
            run = db.get(ResearchRun, run_id)
            if run is None:
                return
            _execute(db, run, connectors, provider, tracing, settings, user_id, request_id)
    except Exception as exc:  # noqa: BLE001 - background task: record, never propagate
        logger.warning("Research run %s failed (%s)", run_id, type(exc).__name__)
        try:
            with session_scope() as db:
                db.rollback()
                run = db.get(ResearchRun, run_id)
                if run is not None:
                    _finish(db, run, "failed", error=f"Unexpected error ({type(exc).__name__})")
        except Exception as inner:  # noqa: BLE001
            logger.warning("Could not mark run %s failed (%s)", run_id, type(inner).__name__)


def _finish(db: Session, run: ResearchRun, status: str, *, error: str | None = None) -> None:
    AGENT_RUNS.labels("product_research", "success" if status == "completed" else "failure").inc()
    run.status = status
    run.error = error
    run.finished_at = datetime.now(UTC)
    db.commit()


def _execute(
    db: Session,
    run: ResearchRun,
    connectors: ResearchConnectors,
    provider: LLMProvider | None,
    tracing: TracingState,
    settings: Settings,
    user_id: str,
    request_id: str | None,
) -> None:
    if not settings.agents_enabled:  # a run queued before the switch was turned off
        _finish(db, run, "failed", error=AGENTS_DISABLED)
        return
    params = ResearchRunCreate.model_validate(run.params)
    geo = params.geo or settings.research_default_geo
    run.status = "running"
    run.started_at = datetime.now(UTC)
    db.commit()

    statuses: dict[str, str] = {}
    warnings: list[str] = []
    with traced_workflow(
        tracing,
        name="product-research",
        input={
            "geo": geo,
            "use_trends": params.use_trends,
            "manual_topics": len(params.manual_topics),
            "max_candidates": params.max_candidates,
        },
        user_id=user_id,
        metadata={
            "request_id": request_id or "",
            "run_id": str(run.id),
            "score_version": SCORE_VERSION,
        },
    ) as workflow:
        run.trace_id = workflow.trace_id
        raw = [RawCandidate(t, "manual", None, []) for t in params.manual_topics]

        if params.use_trends:
            trends_source = connectors.trends
            trend = _guarded(
                trends_source.name,
                lambda: trends_source.fetch_topics(geo=geo, limit=params.max_topics),
            )
            statuses[connectors.trends.name] = trend.status
            _add_unique(warnings, trend.warnings)
            if trend.topics:
                try:
                    if provider is None:
                        raise LLMError("No model provider configured")
                    pairs, agent_warnings = extract_trend_candidates(
                        topics=trend.topics,
                        provider=provider,
                        settings=settings,
                        request_id=request_id,
                    )
                except LLMError as exc:
                    reason = f"AI model unavailable ({type(exc).__name__})"
                    if not params.manual_topics:
                        run.connector_status = statuses
                        run.warnings = warnings
                        workflow.set_output({"status": "failed", "error": reason})
                        _finish(db, run, "failed", error=reason)
                        return
                    pairs, agent_warnings = [], [f"{reason}; continued with typed-in topics only."]
                _add_unique(warnings, agent_warnings)
                for index, name in pairs:
                    topic = trend.topics[index]
                    raw.append(
                        RawCandidate(
                            name,
                            "trend",
                            parse_approx_traffic(topic.approx_traffic),
                            list(topic.news),
                        )
                    )

        candidates = dedupe_candidates(raw)[: params.max_candidates]
        run.connector_status = dict(statuses)
        _heartbeat(db, run)

        for cand in candidates:
            for source in (connectors.searxng, connectors.youtube):
                result = _guarded(
                    source.name,
                    lambda: source.search(cand.name, geo=geo, limit=EVIDENCE_PER_SOURCE),  # noqa: B023
                )
                statuses[source.name] = _worse(statuses.get(source.name), result.status)
                _add_unique(warnings, result.warnings)
                known = {e.url for e in cand.evidence}
                cand.evidence.extend(e for e in result.items if e.url not in known)
            run.connector_status = dict(statuses)
            _heartbeat(db, run)

        now = datetime.now(UTC)
        for cand in candidates:
            scored = score_candidate(cand, now=now)
            row = ProductCandidate(
                run_id=run.id,
                name=cand.name[:200],
                normalized_key=normalize_name(cand.name)[:200],
                origin=cand.origin,
                score=scored.score,
                score_breakdown=scored.breakdown,
                score_version=scored.version,
                confidence=scored.confidence,
                warnings=scored.warnings,
            )
            db.add(row)
            db.flush()
            db.add_all(
                CandidateEvidence(
                    candidate_id=row.id,
                    connector=e.connector,
                    title=e.title,
                    url=e.url,
                    snippet=e.snippet,
                    published_at=e.published_at,
                    retrieved_at=e.retrieved_at,
                    metrics=e.metrics,
                )
                for e in cand.evidence
            )
        if not candidates:
            _add_unique(warnings, ["No product candidates found."])
        run.connector_status = dict(statuses)
        run.warnings = warnings
        workflow.set_output(
            {"candidates": len(candidates), "connector_status": statuses, "warnings": warnings}
        )
        _finish(db, run, "completed")


# --- reading -------------------------------------------------------------------------------


def candidate_counts(db: Session, run_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not run_ids:
        return {}
    rows = db.execute(
        select(ProductCandidate.run_id, func.count())
        .where(ProductCandidate.run_id.in_(run_ids))
        .group_by(ProductCandidate.run_id)
    ).all()
    return {run_id: count for run_id, count in rows}


def evidence_counts(db: Session, candidate_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not candidate_ids:
        return {}
    rows = db.execute(
        select(CandidateEvidence.candidate_id, func.count())
        .where(CandidateEvidence.candidate_id.in_(candidate_ids))
        .group_by(CandidateEvidence.candidate_id)
    ).all()
    return {cid: count for cid, count in rows}


# --- operator decisions ---------------------------------------------------------------------


def shortlist_candidate(
    db: Session, candidate: ProductCandidate, *, actor: User, request_id: str | None
) -> ProductCandidate:
    """Turn a candidate into a shortlisted Product (caller commits)."""
    # Row lock, then re-read: a simultaneous second shortlist waits, then sees the first.
    db.refresh(candidate, with_for_update=True)
    if candidate.status == "shortlisted":
        raise CandidateAlreadyShortlisted
    product = Product(name=candidate.name, status="shortlisted", created_by_id=actor.id)
    db.add(product)
    db.flush()
    candidate.product_id = product.id
    candidate.status = "shortlisted"
    record_audit(
        db,
        action="research.candidate_shortlisted",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="product_candidate",
        entity_id=str(candidate.id),
        details={"product_id": str(product.id)},
    )
    return candidate


def dismiss_candidate(
    db: Session, candidate: ProductCandidate, *, actor: User, request_id: str | None
) -> ProductCandidate:
    """Mark a candidate dismissed (caller commits). A shortlisted one is already a product."""
    db.refresh(candidate, with_for_update=True)  # see shortlist_candidate
    if candidate.status == "shortlisted":
        raise CandidateAlreadyShortlisted
    candidate.status = "dismissed"
    record_audit(
        db,
        action="research.candidate_dismissed",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="product_candidate",
        entity_id=str(candidate.id),
    )
    return candidate
