"""FastAPI application factory."""

from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.v1 import api_v1
from app.core.config import Settings, get_settings
from app.core.request_id import RequestIDMiddleware
from app.db.session import make_engine, make_session_factory
from app.services.rate_limit import InMemoryRateLimiter, RateLimiter, RedisRateLimiter


def _make_rate_limiter(settings: Settings) -> RateLimiter:
    if settings.rate_limit_backend == "memory":
        return InMemoryRateLimiter(window_seconds=settings.login_window_seconds)
    return RedisRateLimiter(settings.redis_url, window_seconds=settings.login_window_seconds)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own settings; production uses the environment."""
    settings = settings or get_settings()
    app = FastAPI(title="DropGenius AI", version=settings.app_version)
    app.state.settings = settings
    # Creating the engine opens no connection; the first query does.
    app.state.engine = make_engine(settings.database_url.get_secret_value())
    app.state.session_factory = make_session_factory(app.state.engine)
    app.state.rate_limiter = _make_rate_limiter(settings)
    app.add_middleware(RequestIDMiddleware)
    app.include_router(health_router)
    app.include_router(api_v1, prefix="/api/v1")
    return app


app = create_app()
