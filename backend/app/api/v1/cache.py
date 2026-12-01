"""/api/v1/cache: is the research cache on, and clearing it (Phase 10).

The cache holds research source answers only. Clearing it makes the next research run
fetch fresh data; it never touches products, prices or any other business record.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from app.api.deps import DbSession, require_roles
from app.cache.research import KEY_PREFIX
from app.cache.store import CacheError
from app.models import User
from app.services.audit import record_audit

router = APIRouter(prefix="/cache", tags=["cache"])

Admin = Annotated[User, Depends(require_roles("admin"))]
Operator = Annotated[User, Depends(require_roles("admin", "operator"))]


class CacheStatus(BaseModel):
    enabled: bool
    reachable: bool
    ttl_seconds: dict[str, int]


class Cleared(BaseModel):
    removed: int


def _reachable(cache: Any) -> bool:
    try:
        cache.get(f"{KEY_PREFIX}ping")
    except CacheError:
        return False
    return True


@router.get("/status")
def cache_status(request: Request, user: Operator) -> CacheStatus:
    settings = request.app.state.settings
    cache = request.app.state.cache
    return CacheStatus(
        enabled=cache is not None,
        reachable=cache is not None and _reachable(cache),
        ttl_seconds={
            "trends": settings.cache_ttl_trends_seconds,
            "searxng": settings.cache_ttl_search_seconds,
            "youtube": settings.cache_ttl_youtube_seconds,
        },
    )


@router.post("/research/clear")
def clear_research_cache(request: Request, db: DbSession, user: Admin) -> Cleared:
    """Remove every cached research answer (admins)."""
    cache = request.app.state.cache
    if cache is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "The cache is turned off (CACHE_ENABLED)")
    try:
        removed = cache.clear(KEY_PREFIX)
    except CacheError:
        # Some keys may already be gone: record the failed attempt too (CLAUDE.md §7.7).
        record_audit(
            db,
            action="cache.clear_failed",
            actor_user_id=user.id,
            request_id=getattr(request.state, "request_id", None),
            entity_type="cache",
            entity_id="research",
            details={"error": "The cache is not reachable"},
        )
        db.commit()
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "The cache is not reachable"
        ) from None
    record_audit(
        db,
        action="cache.cleared",
        actor_user_id=user.id,
        request_id=getattr(request.state, "request_id", None),
        entity_type="cache",
        entity_id="research",
        details={"removed": removed},
    )
    db.commit()
    return Cleared(removed=removed)
