"""Liveness and readiness endpoints."""

from typing import Any

from fastapi import APIRouter, Request

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    """Liveness: the process is up. Does not touch any dependency."""
    settings = request.app.state.settings
    return {"status": "ok", "version": settings.app_version, "env": settings.app_env}
