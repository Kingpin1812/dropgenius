"""FastAPI application factory."""

from fastapi import FastAPI

from app.api.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.request_id import RequestIDMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own settings; production uses the environment."""
    settings = settings or get_settings()
    app = FastAPI(title="DropGenius AI", version=settings.app_version)
    app.state.settings = settings
    app.add_middleware(RequestIDMiddleware)
    app.include_router(health_router)
    return app


app = create_app()
