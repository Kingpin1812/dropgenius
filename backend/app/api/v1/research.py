"""/api/v1/research — product research runs, candidates, shortlist."""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from sqlalchemy import select

from app.api.deps import (
    DbSession,
    get_research_connectors,
    get_research_llm_provider,
    get_session_scope,
    require_roles,
)
from app.llm.provider import LLMProvider
from app.models import CandidateEvidence, ProductCandidate, ResearchRun, User
from app.research.service import (
    AGENTS_DISABLED,
    INTERRUPTED,
    AgentsDisabled,
    CandidateAlreadyShortlisted,
    ResearchConnectors,
    RunConflict,
    SessionScope,
    candidate_counts,
    dismiss_candidate,
    evidence_counts,
    execute_run,
    is_interrupted,
    shortlist_candidate,
    start_run,
)
from app.research.types import ConnectorHealth
from app.schemas.research import (
    CandidateDetailOut,
    CandidateOut,
    EvidenceOut,
    ResearchRunCreate,
    RunOut,
)

router = APIRouter(prefix="/research", tags=["research"])

Operator = Annotated[User, Depends(require_roles("admin", "operator"))]
Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]
Connectors = Annotated[ResearchConnectors, Depends(get_research_connectors)]


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _run_out(run: ResearchRun, count: int, *, boot_id: str | None = None) -> RunOut:
    """API view of a run. Given this process's boot_id, a run still marked active by an
    earlier process is *shown* as interrupted; the row itself is fixed by the next POST."""
    update: dict[str, object] = {"candidate_count": count}
    if boot_id is not None and is_interrupted(run, boot_id=boot_id):
        update |= {"status": "failed", "error": INTERRUPTED}
    return RunOut.model_validate(run).model_copy(update=update)


def _get_run(db: DbSession, run_id: uuid.UUID) -> ResearchRun:
    run = db.get(ResearchRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Research run not found")
    return run


def _get_candidate(db: DbSession, candidate_id: uuid.UUID) -> ProductCandidate:
    candidate = db.get(ProductCandidate, candidate_id)
    if candidate is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Candidate not found")
    return candidate


@router.get("/connectors")
def connectors_health(user: Operator, connectors: Connectors) -> list[ConnectorHealth]:
    """Which research sources are ready (no secrets are ever returned)."""
    return connectors.health()


@router.post("/runs", status_code=status.HTTP_202_ACCEPTED)
def create_run(
    body: ResearchRunCreate,
    request: Request,
    background: BackgroundTasks,
    db: DbSession,
    user: Operator,
    connectors: Connectors,
    session_scope: Annotated[SessionScope, Depends(get_session_scope)],
    provider: Annotated[LLMProvider | None, Depends(get_research_llm_provider)],
) -> RunOut:
    """Start a research run. It runs in the background: poll GET /runs/{id}."""
    settings = request.app.state.settings
    try:
        run = start_run(
            db,
            params=body,
            actor=user,
            settings=settings,
            request_id=_request_id(request),
            boot_id=request.app.state.boot_id,
        )
    except AgentsDisabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, AGENTS_DISABLED) from None
    except RunConflict:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A research run is already in progress."
        ) from None
    db.commit()
    background.add_task(
        execute_run,
        run.id,
        session_scope=session_scope,
        connectors=connectors,
        provider=provider,
        tracing=request.app.state.tracing,
        settings=settings,
        user_id=str(user.id),
        request_id=_request_id(request),
    )
    return _run_out(run, 0)


@router.get("/runs")
def list_runs(
    request: Request,
    db: DbSession,
    user: Reader,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[RunOut]:
    runs = list(
        db.scalars(
            select(ResearchRun).order_by(ResearchRun.created_at.desc()).limit(limit).offset(offset)
        )
    )
    counts = candidate_counts(db, [r.id for r in runs])
    boot_id = request.app.state.boot_id
    return [_run_out(r, counts.get(r.id, 0), boot_id=boot_id) for r in runs]


@router.get("/runs/{run_id}")
def get_run(run_id: uuid.UUID, request: Request, db: DbSession, user: Reader) -> RunOut:
    run = _get_run(db, run_id)
    db.refresh(run)  # background work may have changed it
    count = candidate_counts(db, [run.id]).get(run.id, 0)
    return _run_out(run, count, boot_id=request.app.state.boot_id)


@router.get("/runs/{run_id}/candidates")
def list_candidates(run_id: uuid.UUID, db: DbSession, user: Reader) -> list[CandidateOut]:
    _get_run(db, run_id)
    rows = list(
        db.scalars(
            select(ProductCandidate)
            .where(ProductCandidate.run_id == run_id)
            .order_by(ProductCandidate.score.desc(), ProductCandidate.name)
        )
    )
    counts = evidence_counts(db, [c.id for c in rows])
    return [
        CandidateOut.model_validate(c).model_copy(update={"evidence_count": counts.get(c.id, 0)})
        for c in rows
    ]


@router.get("/candidates/{candidate_id}")
def get_candidate(candidate_id: uuid.UUID, db: DbSession, user: Reader) -> CandidateDetailOut:
    candidate = _get_candidate(db, candidate_id)
    evidence = list(
        db.scalars(
            select(CandidateEvidence)
            .where(CandidateEvidence.candidate_id == candidate.id)
            .order_by(CandidateEvidence.published_at.desc().nulls_last(), CandidateEvidence.title)
        )
    )
    base = CandidateOut.model_validate(candidate).model_dump()
    base["evidence_count"] = len(evidence)
    return CandidateDetailOut(**base, evidence=[EvidenceOut.model_validate(e) for e in evidence])


@router.post("/candidates/{candidate_id}/shortlist")
def shortlist(
    candidate_id: uuid.UUID, request: Request, db: DbSession, user: Operator
) -> CandidateOut:
    """Turn a candidate into a product with status 'shortlisted'."""
    candidate = _get_candidate(db, candidate_id)
    try:
        shortlist_candidate(db, candidate, actor=user, request_id=_request_id(request))
    except CandidateAlreadyShortlisted:
        raise HTTPException(status.HTTP_409_CONFLICT, "Candidate is already shortlisted.") from None
    db.commit()
    return CandidateOut.model_validate(candidate)


@router.post("/candidates/{candidate_id}/dismiss")
def dismiss(
    candidate_id: uuid.UUID, request: Request, db: DbSession, user: Operator
) -> CandidateOut:
    candidate = _get_candidate(db, candidate_id)
    try:
        dismiss_candidate(db, candidate, actor=user, request_id=_request_id(request))
    except CandidateAlreadyShortlisted:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Candidate is already shortlisted; it is now a product."
        ) from None
    db.commit()
    return CandidateOut.model_validate(candidate)
