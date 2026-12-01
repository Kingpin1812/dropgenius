"""Build the app's Observer from what the app already has, and run its loop.

Probes are read-only: readiness checks (Postgres, Redis), the SearXNG health endpoint and
the model server's model list. Trace links come from workflow checkpoint metadata.
"""

import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI

from app.observability.metrics import health_probe
from app.observer.notify import make_notifier
from app.observer.service import Observer, run_loop
from app.services.readiness import make_postgres_check, make_redis_check, run_checks
from app.workflows.runner import workflow_traces

logger = logging.getLogger(__name__)


def build_observer(app: FastAPI) -> Observer:
    settings = app.state.settings
    state = app.state

    def dependencies() -> dict[str, str]:
        checks = {
            "postgres": make_postgres_check(settings.database_url.get_secret_value()),
            "redis": make_redis_check(settings.redis_url),
        }
        return asyncio.run(run_checks(checks))  # runs in the Observer's worker thread

    def provider_health() -> dict[str, str]:
        health: dict[str, str] = {}
        # Probes are not traffic: keep them out of provider metrics and the event log.
        with health_probe():
            for item in state.research_connectors.health():
                health[item.name] = item.status
            provider: Any = state.llm_provider
            if provider is not None:
                available = provider.is_model_available()
                health[provider.name] = "available" if available else "unavailable"
        return health

    def traces_for(run_id: uuid.UUID) -> list[str]:
        return [ref.trace_id for ref in workflow_traces(state.checkpoints.saver(), run_id)]

    return Observer(
        session_factory=state.session_factory,
        notifier=make_notifier(settings),
        dependency_checks=dependencies,
        provider_health=provider_health,
        traces_for=traces_for,
    )


@contextlib.asynccontextmanager
async def observer_lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Run the Observer loop while the app runs (OBSERVER_INTERVAL_SECONDS=0: off)."""
    interval = app.state.settings.observer_interval_seconds
    task: asyncio.Task[None] | None = None
    if interval > 0:
        task = asyncio.create_task(run_loop(app.state.observer, interval))
        app.state.observer_running = True
        logger.info(
            "Observer started (every %s s, %s)", interval, app.state.observer.notifier.channel
        )
    try:
        yield
    finally:
        app.state.observer_running = False
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
