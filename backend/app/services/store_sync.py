"""Copy the store's orders into DropGenius for analytics (Phase 11a). Read-only on the store.

The store stays the source of truth: each sync replaces DropGenius's copy of every order
the store changed since the last watermark (minus a small overlap, so an order changed
during a sync is never missed). Upserts by (store, store order id) make re-syncs safe.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import StoreOrder as OrderRow
from app.models import StoreOrderItem as ItemRow
from app.models import StoreSyncState
from app.stores.base import StoreAdapter, StoreOrder

OVERLAP = timedelta(minutes=5)
PAGE_SIZE = 200
MAX_PAGES = 50  # 10 000 orders per sync; the next sync continues from the watermark


@dataclass
class SyncResult:
    fetched: int = 0
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    pages: int = 0
    complete: bool = True
    watermark: datetime | None = None
    statuses: dict[str, int] = field(default_factory=dict)


def _state(db: Session, store_name: str) -> StoreSyncState:
    """The sync state row, created if missing and locked: two syncs at once (two tabs) run
    one after the other instead of colliding on the first insert."""
    db.execute(
        insert(StoreSyncState)
        .values(store_name=store_name, last_result={})
        .on_conflict_do_nothing(index_elements=["store_name"])
    )
    state = db.get(StoreSyncState, store_name, with_for_update=True, populate_existing=True)
    assert state is not None  # noqa: S101 - inserted just above
    return state


def _apply(row: OrderRow, order: StoreOrder) -> None:
    row.status = order.status
    row.currency = order.currency
    row.total = order.total
    row.country = order.country[:2]
    row.ordered_at = order.created_at
    row.paid_at = order.paid_at
    row.shipped_at = order.shipped_at
    row.cancelled_at = order.cancelled_at
    row.store_updated_at = order.updated_at
    row.items = [
        ItemRow(
            store_product_id=i.product_id,
            sku=i.sku,
            name=i.name[:200],
            unit_price=i.unit_price,
            quantity=i.quantity,
            line_total=i.line_total,
        )
        for i in order.items
    ]


def sync_orders(db: Session, store: StoreAdapter, *, now: datetime) -> SyncResult:
    """Read changed orders page by page and upsert them (the caller commits). Store errors
    propagate (StoreError with a fixed message) and nothing of this sync is kept."""
    state = _state(db, store.name)
    since = state.watermark - OVERLAP if state.watermark is not None else None
    result = SyncResult(watermark=state.watermark)
    cursor: str | None = None
    while True:
        page = store.list_orders(updated_since=since, cursor=cursor, limit=PAGE_SIZE)
        result.pages += 1
        for order in page.orders:
            result.fetched += 1
            result.statuses[order.status] = result.statuses.get(order.status, 0) + 1
            row = db.scalars(
                select(OrderRow).where(
                    OrderRow.store_name == store.name, OrderRow.store_order_id == order.id
                )
            ).one_or_none()
            if row is None:
                row = OrderRow(store_name=store.name, store_order_id=order.id)
                db.add(row)
                result.created += 1
            elif row.store_updated_at == order.updated_at:
                result.unchanged += 1  # re-read in the overlap window: nothing changed
                continue
            else:
                result.updated += 1
            _apply(row, order)
            if result.watermark is None or order.updated_at > result.watermark:
                result.watermark = order.updated_at
        cursor = page.next_cursor
        if cursor is None:
            break
        if result.pages >= MAX_PAGES:
            result.complete = False
            break
    db.flush()
    state.watermark = result.watermark
    state.last_synced_at = now
    state.last_result = {
        "fetched": result.fetched,
        "created": result.created,
        "updated": result.updated,
        "unchanged": result.unchanged,
        "complete": result.complete,
    }
    return result
