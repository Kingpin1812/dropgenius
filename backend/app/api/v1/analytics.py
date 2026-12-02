"""/api/v1/analytics: sales numbers from the store's orders (Phase 11a).

`POST /analytics/sync` copies orders from the store (read-only there, no personal data).
All numbers are computed by deterministic code from that copy.
"""

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel

from app.api.deps import DbSession, get_store, require_roles
from app.api.v1.store import NOT_CONNECTED
from app.models import StoreSyncState, User
from app.services import analytics
from app.services.audit import record_audit
from app.services.store_sync import sync_orders
from app.stores.base import StoreAuthError, StoreError, StoreUnavailable

router = APIRouter(prefix="/analytics", tags=["analytics"])

Operator = Annotated[User, Depends(require_roles("admin", "operator"))]
Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]


class SyncOut(BaseModel):
    fetched: int
    created: int
    updated: int
    unchanged: int
    complete: bool
    last_synced_at: datetime
    statuses: dict[str, int]


class SyncStatus(BaseModel):
    connected: bool
    last_synced_at: datetime | None
    last_result: dict[str, Any]


@router.get("/sync")
def sync_status(
    db: DbSession, user: Reader, store: Annotated[Any, Depends(get_store)]
) -> SyncStatus:
    state = db.get(StoreSyncState, store.name) if store is not None else None
    return SyncStatus(
        connected=store is not None,
        last_synced_at=state.last_synced_at if state else None,
        last_result=state.last_result if state else {},
    )


@router.post("/sync")
def sync(
    request: Request, db: DbSession, user: Operator, store: Annotated[Any, Depends(get_store)]
) -> SyncOut:
    """Copy new and changed orders from the store. Safe to repeat."""
    if store is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, NOT_CONNECTED)
    now = datetime.now(UTC)
    try:
        result = sync_orders(db, store, now=now)
    except StoreError as exc:
        db.rollback()
        code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if isinstance(exc, (StoreUnavailable, StoreAuthError))
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(code, exc.message) from None
    record_audit(
        db,
        action="analytics.orders_synced",
        actor_user_id=user.id,
        request_id=getattr(request.state, "request_id", None),
        entity_type="store",
        entity_id=store.name,
        details={
            "fetched": result.fetched,
            "created": result.created,
            "updated": result.updated,
            "complete": result.complete,
        },
    )
    db.commit()
    return SyncOut(
        fetched=result.fetched,
        created=result.created,
        updated=result.updated,
        unchanged=result.unchanged,
        complete=result.complete,
        last_synced_at=now,
        statuses=result.statuses,
    )


class SummaryOut(BaseModel):
    summary: analytics.Summary
    marketing: dict[str, dict[str, int]]
    ads_connected: bool
    last_synced_at: datetime | None
    revenue_basis: str


REVENUE_BASIS = (
    "Revenue is what DropShop charged for paid and shipped orders (tax included when your "
    "prices include tax). Margins are estimates on revenue without tax, before fees, from "
    "each product's latest validation."
)


@router.get("/summary")
def summary(
    db: DbSession, user: Reader, days: Annotated[int, Query(ge=1, le=365)] = 30
) -> SummaryOut:
    """Sales for the last `days` days, compared with the period before, per currency."""
    return SummaryOut(
        summary=analytics.build_summary(db, now=datetime.now(UTC), days=days),
        marketing=analytics.marketing_activity(db),
        ads_connected=False,  # no ad platform is connected: no spend or clicks to report
        last_synced_at=analytics.last_synced(db),
        revenue_basis=REVENUE_BASIS,
    )
