"""/api/v1/store/status: is the shop connected, and do approved listings really get sent?"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.api.deps import get_store, require_roles
from app.models import User

router = APIRouter(tags=["store"])

Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]
NOT_CONNECTED = "DropShop is not connected: add DROPSHOP_API_KEY to .env and restart"


class StoreStatusOut(BaseModel):
    provider: str
    configured: bool
    reachable: bool
    scope: str | None
    currency: str | None
    writes: Literal["live", "dry_run"]
    message: str
    web_url: str


def writes_mode(settings: Any) -> Literal["live", "dry_run"]:
    """Live only when external writes are enabled AND dry run is off."""
    return "live" if settings.external_writes_enabled and not settings.dry_run else "dry_run"


@router.get("/store/status")
def store_status(
    request: Request, user: Reader, store: Annotated[Any, Depends(get_store)]
) -> StoreStatusOut:
    settings = request.app.state.settings
    common = {
        "provider": "dropshop",
        "writes": writes_mode(settings),
        "web_url": settings.dropshop_web_url.rstrip("/"),
    }
    if store is None:
        return StoreStatusOut(
            configured=False,
            reachable=False,
            scope=None,
            currency=None,
            message=NOT_CONNECTED,
            **common,
        )
    health = store.health_check()
    return StoreStatusOut(
        configured=health.configured,
        reachable=health.reachable,
        scope=health.scope or None,
        currency=health.currency or None,
        message=health.message,
        **common,
    )
