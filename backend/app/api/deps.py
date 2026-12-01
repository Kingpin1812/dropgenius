"""Shared FastAPI dependencies: database session, current user, role checks."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import Role
from app.llm.provider import LLMProvider
from app.models import User
from app.research.service import ResearchConnectors, SessionScope
from app.services.auth import resolve_session
from app.services.rate_limit import RateLimiter
from app.workflows.runner import CheckpointsUnavailable

_bearer = HTTPBearer(auto_error=False)


def get_db(request: Request) -> Iterator[Session]:
    """One session per request, always closed afterwards."""
    db: Session = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


def get_rate_limiter(request: Request) -> RateLimiter:
    limiter: RateLimiter = request.app.state.rate_limiter
    return limiter


def get_bearer_token(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str | None:
    return creds.credentials if creds is not None else None


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    token: Annotated[str | None, Depends(get_bearer_token)],
) -> User:
    if not token:
        raise _unauthorized()
    user = resolve_session(db, token)
    if user is None:
        raise _unauthorized()
    request.state.user = user
    return user


def require_roles(*roles: Role) -> Callable[..., User]:
    """Dependency factory: the current user must hold one of `roles`, else 403."""

    def _check(user: Annotated[User, Depends(get_current_user)]) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions"
            )
        return user

    return _check


def get_llm_provider(request: Request) -> LLMProvider:
    """The configured model provider, or 503 when LLM_PROVIDER has no adapter."""
    provider: LLMProvider | None = request.app.state.llm_provider
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=request.app.state.llm_provider_error,
        )
    return provider


def get_research_llm_provider(request: Request) -> LLMProvider | None:
    """Provider for background research (longer timeout), or None when LLM_PROVIDER
    has no adapter (typed-in-topic runs still work without it)."""
    provider: LLMProvider | None = request.app.state.research_llm_provider
    return provider


def get_session_scope(request: Request) -> SessionScope:
    """Factory of independent DB sessions for background work (outlives the request)."""
    factory = request.app.state.session_factory

    @contextmanager
    def scope() -> Iterator[Session]:
        db: Session = factory()
        try:
            yield db
        finally:
            db.close()

    return scope


def get_research_connectors(request: Request) -> ResearchConnectors:
    connectors: ResearchConnectors = request.app.state.research_connectors
    return connectors


def get_store(request: Request) -> Any:
    """The configured store adapter, or None when DropShop is not connected."""
    return request.app.state.store


def get_checkpointer(request: Request) -> Any:
    """LangGraph's Postgres checkpointer, or 503 when its tables were not set up at startup."""
    try:
        return request.app.state.checkpoints.saver()
    except CheckpointsUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
