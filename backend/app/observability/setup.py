"""Wire observability into the app in two calls, so `main.py` stays small.

- `start_observability` runs before Langfuse starts and before any client is built.
- `install_observability` runs after routes and middleware are added.
"""

from fastapi import FastAPI

from app.core.config import Settings
from app.core.errors import unhandled_error_handler
from app.observability import telemetry
from app.observability.log_context import configure_logging
from app.observability.metrics import MetricsMiddleware


def start_observability(app: FastAPI, settings: Settings) -> None:
    configure_logging()
    app.state.telemetry = telemetry.init_telemetry(settings)


def install_observability(app: FastAPI) -> None:
    from app.api.metrics import router as metrics_router

    app.include_router(metrics_router)
    app.add_middleware(MetricsMiddleware)  # outermost of our own middleware
    app.add_exception_handler(Exception, unhandled_error_handler)
    telemetry.instrument_app(app)
    telemetry.instrument_engine(app.state.engine)
    from app.observer.wiring import build_observer

    app.state.observer = build_observer(app)  # its loop starts in the lifespan
    app.state.observer_running = False
