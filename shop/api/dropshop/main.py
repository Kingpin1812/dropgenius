"""DropShop API application factory."""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from dropshop.api import (
    admin_api_keys,
    admin_auth,
    admin_orders,
    admin_products,
    integration,
    store,
)
from dropshop.config import Settings, get_settings
from dropshop.db import make_engine, make_session_factory
from dropshop.services.auth import LoginLimiter


async def validation_error(request: Request, exc: Exception) -> JSONResponse:
    """422 without echoing what was sent: rejected input may be a password."""
    assert isinstance(exc, RequestValidationError)  # noqa: S101 - registered for this type only
    errors = [
        {"type": e.get("type"), "loc": e.get("loc"), "msg": e.get("msg")} for e in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": jsonable_encoder(errors)},
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="DropShop API", version="0.1.0")
    app.add_exception_handler(RequestValidationError, validation_error)
    app.state.settings = settings
    app.state.engine = make_engine(settings.database_url)
    app.state.session_factory = make_session_factory(app.state.engine)
    app.state.login_limiter = LoginLimiter()
    app.state.order_limiter = LoginLimiter(limit=10, window=60)  # orders/minute/address
    app.include_router(admin_auth.router)
    app.include_router(admin_products.router)
    app.include_router(admin_orders.router)
    app.include_router(admin_api_keys.router)
    app.include_router(integration.router)
    app.include_router(store.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        """The process is up (no dependencies checked)."""
        return {"status": "ok"}

    @app.get("/ready", response_model=None)
    def ready() -> Any:
        """The database answers."""
        try:
            with app.state.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except SQLAlchemyError:
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready", "checks": {"postgres": "unavailable"}},
            )
        return {"status": "ready", "checks": {"postgres": "ok"}}

    return app
