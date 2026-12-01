"""FastAPI application factory."""

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import psycopg
from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.health import router as health_router
from app.api.v1 import api_v1
from app.cache.research import CachedSearch, CachedTrends
from app.cache.store import RedisCache
from app.core.body_limit import BodySizeLimitMiddleware
from app.core.config import Settings, get_settings
from app.core.json_charset import JSONCharsetMiddleware
from app.core.request_id import RequestIDMiddleware
from app.core.security_headers import SecurityHeadersMiddleware
from app.core.tls import use_system_trust_store
from app.db.session import make_engine, make_session_factory
from app.llm.errors import ProviderNotSupported
from app.llm.factory import make_provider
from app.observability.setup import install_observability, start_observability
from app.observability.telemetry import flush_telemetry
from app.observability.tracing import init_tracing, shutdown_tracing
from app.observer.wiring import observer_lifespan
from app.research.connectors.google_trends import GoogleTrendsConnector
from app.research.connectors.searxng import SearxngConnector
from app.research.connectors.youtube import YouTubeConnector
from app.research.http import make_http_client
from app.research.service import ResearchConnectors
from app.services.rate_limit import InMemoryRateLimiter, RateLimiter, RedisRateLimiter
from app.stores import make_store, make_store_client
from app.workflows.runner import Checkpoints


def _make_research_connectors(settings: Settings, client: Any, cache: Any) -> ResearchConnectors:
    """The research sources, behind the research cache when it is on (Phase 10)."""
    trends: Any = GoogleTrendsConnector(client)
    searxng: Any = SearxngConnector(client, base_url=settings.searxng_base_url)
    youtube: Any = YouTubeConnector(client, api_key=settings.youtube_api_key)
    if cache is not None:
        trends = CachedTrends(trends, cache, ttl_seconds=settings.cache_ttl_trends_seconds)
        searxng = CachedSearch(
            searxng,
            cache,
            source="searxng",
            ttl_seconds=settings.cache_ttl_search_seconds,
            scope=settings.searxng_base_url,  # another instance gives other answers
        )
        youtube = CachedSearch(
            youtube, cache, source="youtube", ttl_seconds=settings.cache_ttl_youtube_seconds
        )
    return ResearchConnectors(trends=trends, searxng=searxng, youtube=youtube)


def _make_rate_limiter(settings: Settings) -> RateLimiter:
    if settings.rate_limit_backend == "memory":
        return InMemoryRateLimiter(window_seconds=settings.login_window_seconds)
    return RedisRateLimiter(settings.redis_url, window_seconds=settings.login_window_seconds)


async def _validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """422 without echoing what was sent: rejected input may be a password or other secret."""
    assert isinstance(exc, RequestValidationError)  # noqa: S101 - registered for this type only
    errors = [
        {"type": e.get("type"), "loc": e.get("loc"), "msg": e.get("msg")} for e in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": jsonable_encoder(errors)},
    )


logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own settings; production uses the environment."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # LangGraph's checkpoint tables are created here, before any request: inside a
        # request the setup would wait forever for that request's own transaction.
        try:
            await asyncio.to_thread(app.state.checkpoints.setup)
        except psycopg.Error as exc:  # the rest of the app still starts; /ready reports the DB
            logger.error(
                "Workflow checkpoints not set up (%s); workflows stay unavailable until the "
                "backend restarts with the database reachable.",
                type(exc).__name__,
            )
        async with observer_lifespan(app):  # the Observer's background loop (Phase 8)
            yield
        shutdown_tracing(app.state.tracing)  # send buffered traces before exit
        flush_telemetry()
        app.state.checkpoints.close()
        app.state.research_http.close()
        app.state.store_http.close()

    # The interactive docs list every route: handy locally, needless exposure in production.
    hide_docs = settings.app_env == "production"
    app = FastAPI(
        title="DropGenius AI",
        version=settings.app_version,
        lifespan=lifespan,
        docs_url=None if hide_docs else "/docs",
        redoc_url=None if hide_docs else "/redoc",
        openapi_url=None if hide_docs else "/openapi.json",
    )
    app.state.settings = settings
    # Identifies this server process; research runs record it (restart detection).
    app.state.boot_id = uuid.uuid4().hex
    if settings.tls_use_system_trust_store:
        use_system_trust_store()  # before any HTTPS client (Langfuse exporter) is created
    # OpenTelemetry first: Langfuse then joins the same tracer provider (one trace id).
    start_observability(app, settings)
    # Tracing starts before any model client is built (Langfuse instruments OpenAI).
    app.state.tracing = init_tracing(settings)
    # Creating the engine opens no connection; the first query does.
    app.state.engine = make_engine(settings.database_url.get_secret_value())
    app.state.session_factory = make_session_factory(app.state.engine)
    app.state.rate_limiter = _make_rate_limiter(settings)
    # One HTTP client shared by all research connectors (no request is made here).
    app.state.research_http = make_http_client(settings)
    # The store gets its own client: no redirects; the adapter sets a timeout per call.
    app.state.store_http = make_store_client(settings)
    app.state.store = make_store(settings, app.state.store_http)
    # LangGraph checkpoints in PostgreSQL: tables set up at startup, pool opened on first use.
    app.state.checkpoints = Checkpoints(settings.database_url.get_secret_value())
    # Research answers only; Redis is disposable and is never asked for business data.
    app.state.cache = RedisCache(settings.redis_url) if settings.cache_enabled else None
    app.state.research_connectors = _make_research_connectors(
        settings, app.state.research_http, app.state.cache
    )
    app.state.llm_provider, app.state.llm_provider_error = None, ""
    app.state.research_llm_provider = None
    try:
        app.state.llm_provider = make_provider(settings, tracing_enabled=app.state.tracing.enabled)
        # Same model, longer timeout: research runs in the background, nobody is waiting.
        research_settings = settings.model_copy(
            update={"llm_timeout_seconds": settings.research_llm_timeout_seconds}
        )
        app.state.research_llm_provider = make_provider(
            research_settings, tracing_enabled=app.state.tracing.enabled
        )
    except ProviderNotSupported as exc:
        app.state.llm_provider_error = str(exc)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    # Added inner -> outer: SecurityHeaders wraps everything, so even a 413 gets its headers.
    app.add_middleware(JSONCharsetMiddleware)
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.include_router(health_router)
    app.include_router(api_v1, prefix="/api/v1")
    install_observability(app)  # metrics, trace ids on errors, server spans
    return app


app = create_app()
