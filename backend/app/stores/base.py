"""Store adapter interface. Providers (DropShop now, WooCommerce or Shopify later) sit behind
it, so workflows never depend on one store's API. Errors carry fixed, safe messages."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class StoreHealth:
    configured: bool
    reachable: bool
    scope: str | None
    currency: str | None
    message: str


@dataclass(frozen=True)
class StoreProduct:
    id: str
    sku: str
    name: str
    price: Decimal
    status: str
    description: str = ""
    stock: int = 0
    image_url: str | None = None
    source: str = "integration"


@dataclass(frozen=True)
class ListingPayload:
    sku: str
    name: str
    description: str
    price: Decimal
    stock: int
    image_url: str | None


class StoreError(Exception):
    """A store call failed. `message` is fixed text, safe to show and store."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class StoreNotConfigured(StoreError):
    pass


class StoreUnavailable(StoreError):
    pass


class StoreAuthError(StoreError):
    pass


class StoreRejected(StoreError):
    pass


class StoreUncertain(StoreUnavailable):
    """The request may have reached the store, but no answer came back. Asking again is
    safe: the SKU links the product if it was created."""


def same_listing(product: StoreProduct, listing: "ListingPayload") -> bool:
    """Is this store product exactly our draft of this listing (safe to link to)?"""
    return (
        product.source == "integration"
        and product.status == "draft"
        and product.sku == listing.sku
        and product.name == listing.name
        and product.price == listing.price
        and product.description == listing.description
        and product.stock == listing.stock
        and product.image_url == listing.image_url
    )


@dataclass(frozen=True)
class StoreOrderItem:
    product_id: str | None
    sku: str
    name: str
    unit_price: Decimal
    quantity: int
    line_total: Decimal


@dataclass(frozen=True)
class StoreOrder:
    """An order as the store reports it, without any personal data (Phase 11a)."""

    id: str
    status: str
    currency: str
    total: Decimal
    country: str
    created_at: datetime
    paid_at: datetime | None
    shipped_at: datetime | None
    cancelled_at: datetime | None
    updated_at: datetime
    items: tuple[StoreOrderItem, ...]


@dataclass(frozen=True)
class StoreOrdersPage:
    orders: tuple[StoreOrder, ...]
    next_cursor: str | None


class StoreAdapter(Protocol):
    name: str

    def health_check(self) -> StoreHealth: ...

    def find_by_sku(self, sku: str) -> StoreProduct | None: ...

    def create_draft(self, listing: ListingPayload) -> tuple[StoreProduct, bool]:
        """Create the product as a draft. Returns it and whether it already existed (same
        SKU), so a retry never creates a second one."""
        ...

    def list_orders(
        self,
        *,
        updated_since: datetime | None = None,
        cursor: str | None = None,
        limit: int = 100,
    ) -> StoreOrdersPage:
        """Orders, oldest change first (read-only)."""
        ...
