"""GET /metrics for Prometheus.

Locally (development) it is open: the backend listens on 127.0.0.1 only. When METRICS_TOKEN
is set, a scrape must send `Authorization: Bearer <token>`. In production the endpoint does
not exist (404) until a token is configured: fail closed.
"""

import asyncio
import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest

from app.observability.metrics import BUILD_INFO, DEPENDENCY_UP, OBSERVER_ENABLED
from app.services.readiness import DependencyCheck, get_readiness_checks, run_checks

router = APIRouter(tags=["monitoring"])


def _authorize(request: Request) -> None:
    settings = request.app.state.settings
    token = settings.metrics_token.get_secret_value()
    if not token:
        if settings.app_env == "production":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
        return
    sent = request.headers.get("authorization", "")
    expected = f"Bearer {token}"
    if not hmac.compare_digest(sent.encode(), expected.encode()):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Not authenticated", {"WWW-Authenticate": "Bearer"}
        )


@router.get("/metrics", include_in_schema=False)
async def metrics(
    request: Request,
    checks: Annotated[dict[str, DependencyCheck], Depends(get_readiness_checks)],
) -> Response:
    _authorize(request)
    settings = request.app.state.settings
    results = await run_checks(checks)  # bounded: 2 s per dependency
    for name, result in results.items():
        DEPENDENCY_UP.labels(name).set(1 if result == "ok" else 0)
    BUILD_INFO.labels(settings.app_version, settings.app_env).set(1)
    OBSERVER_ENABLED.set(1 if getattr(request.app.state, "observer_running", False) else 0)
    body = await asyncio.to_thread(generate_latest, REGISTRY)
    return Response(content=body, media_type=CONTENT_TYPE_LATEST)
