"""/api/v1/evals: evaluation datasets and runs (the Testing and Evaluation agent).

Anyone signed in can read runs; only admins start them. Replay runs use the committed
recordings and finish at once; live runs use the local model in the background, one at a
time. Runs never touch products, stores or workflows.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse

from app.api.deps import DbSession, get_session_scope, require_roles
from app.evals.datasets import AgentName, DatasetError
from app.llm.provider import LLMProvider
from app.models import EvalRun, User
from app.research.service import SessionScope
from app.schemas.evals import DatasetOut, EvalRunDetail, EvalRunIn, EvalRunOut
from app.services import evals

router = APIRouter(prefix="/evals", tags=["evals"])

Admin = Annotated[User, Depends(require_roles("admin"))]
Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]
AGENTS_OFF = "AI features are disabled (AGENTS_ENABLED=false)"
MODEL_DOWN = "The local AI model is not available. Start Ollama and try again."
BUSY = "A live evaluation is already running. Wait for it to finish."


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


@router.get("/datasets")
def list_datasets(user: Reader) -> list[DatasetOut]:
    try:
        loaded = evals.datasets()
    except DatasetError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return [
        DatasetOut(
            agent=d.dataset.agent,
            version=d.dataset.version,
            name=d.dataset.name,
            description=d.dataset.description,
            case_count=len(d.dataset.cases),
            sha256=d.sha256,
        )
        for d in loaded
    ]


@router.get("/runs")
def list_runs(
    request: Request,
    db: DbSession,
    user: Reader,
    agent: AgentName | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[EvalRunOut]:
    if evals.recover_interrupted(db, boot_id=request.app.state.boot_id):
        db.commit()
    return [
        EvalRunOut.model_validate(r)
        for r in evals.list_runs(db, agent=agent, limit=limit, offset=offset)
    ]


@router.get("/runs/{run_id}")
def get_run(run_id: uuid.UUID, request: Request, db: DbSession, user: Reader) -> EvalRunDetail:
    if evals.recover_interrupted(db, boot_id=request.app.state.boot_id):
        db.commit()
    run = db.get(EvalRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Evaluation run not found")
    db.refresh(run)  # a background run may have changed it
    return EvalRunDetail(**EvalRunOut.model_validate(run).model_dump(), **evals.detail(run))


def optional_llm_provider(request: Request) -> LLMProvider | None:
    """The configured model provider, or None (only live runs need it)."""
    provider: LLMProvider | None = request.app.state.llm_provider
    return provider


def _live_provider(request: Request, provider: LLMProvider | None) -> LLMProvider:
    if not request.app.state.settings.agents_enabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, AGENTS_OFF)
    if provider is None or not provider.is_model_available():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, MODEL_DOWN)
    return provider


@router.post("/runs", status_code=status.HTTP_201_CREATED)
def start_run(
    body: EvalRunIn,
    request: Request,
    background: BackgroundTasks,
    db: DbSession,
    user: Admin,
    session_scope: Annotated[SessionScope, Depends(get_session_scope)],
    model: Annotated[LLMProvider | None, Depends(optional_llm_provider)],
) -> JSONResponse:
    """Replay: runs now (201). Live: starts in the background (202); poll GET /runs/{id}."""
    settings = request.app.state.settings
    provider = _live_provider(request, model) if body.mode == "live" else None
    lock = evals.LIVE_LOCK
    if provider is not None and not lock.acquire(blocking=False):
        raise HTTPException(status.HTTP_409_CONFLICT, BUSY)
    handed_off = False  # once the background task owns the lock, it releases it
    try:
        try:
            run = evals.start_run(
                db,
                agent=body.agent,
                mode=body.mode,
                model=provider.model if provider is not None else "",
                user=user,
                boot_id=request.app.state.boot_id,
                request_id=_request_id(request),
            )
        except DatasetError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
        if provider is None:
            evals.run_replay(db, run, settings)
            db.commit()
            out = EvalRunDetail(**EvalRunOut.model_validate(run).model_dump(), **evals.detail(run))
            return JSONResponse(out.model_dump(mode="json"), status_code=status.HTTP_201_CREATED)
        db.commit()
        out_live = EvalRunOut.model_validate(run)
        background.add_task(
            evals.run_live,
            session_scope,
            run.id,
            settings=settings,
            provider=provider,
            lock=lock,
        )
        handed_off = True
        return JSONResponse(out_live.model_dump(mode="json"), status_code=status.HTTP_202_ACCEPTED)
    finally:
        if provider is not None and not handed_off:
            lock.release()
