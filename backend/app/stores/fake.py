"""In-memory store for tests: records calls; can be told to fail."""

import uuid
from datetime import datetime

from app.stores.base import (
    ListingPayload,
    StoreError,
    StoreHealth,
    StoreOrder,
    StoreOrdersPage,
    StoreProduct,
    StoreRejected,
    same_listing,
)


class FakeStore:
    name = "dropshop"

    def __init__(self) -> None:
        self.products: dict[str, StoreProduct] = {}
        self.calls: list[str] = []
        self.fail_with: StoreError | None = None
        self.orders: list[StoreOrder] = []

    def health_check(self) -> StoreHealth:
        self.calls.append("health")
        return StoreHealth(True, True, "read_write", "INR", "Connected")

    def find_by_sku(self, sku: str) -> StoreProduct | None:
        self.calls.append(f"find {sku}")
        return self.products.get(sku)

    def create_draft(self, listing: ListingPayload) -> tuple[StoreProduct, bool]:
        self.calls.append(f"create {listing.sku}")
        if self.fail_with is not None:
            raise self.fail_with
        if listing.sku in self.products:
            existing = self.products[listing.sku]
            if not same_listing(existing, listing):
                raise StoreRejected("Another DropShop product already uses this SKU")
            return existing, True
        product = StoreProduct(
            id=str(uuid.uuid4()),
            sku=listing.sku,
            name=listing.name,
            price=listing.price,
            status="draft",
            description=listing.description,
            stock=listing.stock,
            image_url=listing.image_url,
            source="integration",
        )
        self.products[listing.sku] = product
        return product, False

    def list_orders(
        self,
        *,
        updated_since: datetime | None = None,
        cursor: str | None = None,
        limit: int = 100,
    ) -> StoreOrdersPage:
        """Pages by position (the cursor is the next index), oldest change first."""
        self.calls.append("orders")
        if self.fail_with is not None:
            raise self.fail_with
        rows = sorted(
            (o for o in self.orders if updated_since is None or o.updated_at >= updated_since),
            key=lambda o: (o.updated_at, o.id),
        )
        start = int(cursor) if cursor else 0
        page = rows[start : start + limit]
        more = start + limit < len(rows)
        return StoreOrdersPage(tuple(page), str(start + limit) if more else None)
