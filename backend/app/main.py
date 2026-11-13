"""FastAPI application factory."""

from fastapi import FastAPI

from app.api.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.request_id import RequestIDMiddleware
from app.db.session import make_engine, make_session_factory


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own settings; production uses the environment."""
    settings = settings or get_settings()
    app = FastAPI(title="DropGenius AI", version=settings.app_version)
    app.state.settings = settings
    # Creating the engine opens no connection; the first query does.
    app.state.engine = make_engine(settings.database_url.get_secret_value())
    app.state.session_factory = make_session_factory(app.state.engine)
    app.add_middleware(RequestIDMiddleware)
    app.include_router(health_router)
    return app


app = create_app()
