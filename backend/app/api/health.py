"""Liveness and readiness endpoints."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.services.readiness import DependencyCheck, get_readiness_checks, run_checks

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    """Liveness: the process is up. Does not touch any dependency."""
    settings = request.app.state.settings
    return {"status": "ok", "version": settings.app_version, "env": settings.app_env}


@router.get("/ready")
async def ready(
    checks: Annotated[dict[str, DependencyCheck], Depends(get_readiness_checks)],
) -> JSONResponse:
    """Readiness: every required dependency (Postgres, Redis) answers in time."""
    results = await run_checks(checks)
    all_ok = all(v == "ok" for v in results.values())
    return JSONResponse(
        status_code=200 if all_ok else 503,
        content={"status": "ready" if all_ok else "not_ready", "checks": results},
    )
