"""In-memory store for tests: records calls; can be told to fail."""

import uuid

from app.stores.base import ListingPayload, StoreError, StoreHealth, StoreProduct


class FakeStore:
    name = "dropshop"

    def __init__(self) -> None:
        self.products: dict[str, StoreProduct] = {}
        self.calls: list[str] = []
        self.fail_with: StoreError | None = None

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
            return self.products[listing.sku], True
        product = StoreProduct(
            id=str(uuid.uuid4()),
            sku=listing.sku,
            name=listing.name,
            price=listing.price,
            status="draft",
        )
        self.products[listing.sku] = product
        return product, False
