"""Store adapter interface. Providers (DropShop now, WooCommerce or Shopify later) sit behind
it, so workflows never depend on one store's API. Errors carry fixed, safe messages."""

from dataclasses import dataclass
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


class StoreAdapter(Protocol):
    name: str

    def health_check(self) -> StoreHealth: ...

    def find_by_sku(self, sku: str) -> StoreProduct | None: ...

    def create_draft(self, listing: ListingPayload) -> tuple[StoreProduct, bool]:
        """Create the product as a draft. Returns it and whether it already existed (same
        SKU), so a retry never creates a second one."""
        ...
