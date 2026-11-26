"""DropShop (our own shop) through its integration API. The API key is sent only in the
Authorization header and never appears in errors, logs or repr()."""

from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from app.stores.base import (
    ListingPayload,
    StoreAuthError,
    StoreHealth,
    StoreProduct,
    StoreRejected,
    StoreUnavailable,
)

UNREACHABLE = "Can't reach DropShop"
BAD_KEY = "The DropShop key is not valid"
READ_ONLY = "The DropShop key is read-only"
REFUSED = "DropShop refused the listing"
TIMEOUT_SECONDS = 10.0


def _product(data: Any) -> StoreProduct:
    """A store product from the API's JSON; anything malformed is a rejection."""
    if not isinstance(data, dict) or not isinstance(data.get("id"), str):
        raise StoreRejected(REFUSED)
    try:
        return StoreProduct(
            id=data["id"],
            sku=str(data["sku"]),
            name=str(data["name"]),
            price=Decimal(str(data["price"])),
            status=str(data["status"]),
        )
    except (KeyError, InvalidOperation):
        raise StoreRejected(REFUSED) from None


class DropShopAdapter:
    name = "dropshop"

    def __init__(self, base_url: str, api_key: str, client: httpx.Client) -> None:
        self._base = base_url.rstrip("/") + "/api/v1/integration"
        self._headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
        self._client = client

    def __repr__(self) -> str:
        return f"DropShopAdapter(base={self._base!r})"

    def _call(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            return self._client.request(
                method,
                self._base + path,
                headers=self._headers,
                timeout=TIMEOUT_SECONDS,
                follow_redirects=False,
                **kwargs,
            )
        except httpx.HTTPError:
            raise StoreUnavailable(UNREACHABLE) from None

    @staticmethod
    def _raise_for(response: httpx.Response) -> None:
        if response.status_code == 401:
            raise StoreAuthError(BAD_KEY)
        if response.status_code == 403:
            raise StoreAuthError(READ_ONLY)
        if response.status_code >= 400:
            raise StoreRejected(REFUSED)

    def health_check(self) -> StoreHealth:
        try:
            response = self._call("GET", "/me")
        except StoreUnavailable:
            return StoreHealth(True, False, None, None, UNREACHABLE)
        if response.status_code == 401:
            return StoreHealth(True, True, None, None, BAD_KEY)
        if response.status_code != 200:
            return StoreHealth(True, True, None, None, REFUSED)
        data = response.json()
        scope = data.get("scope") if isinstance(data, dict) else None
        currency = data.get("currency") if isinstance(data, dict) else None
        return StoreHealth(True, True, str(scope or ""), str(currency or ""), "Connected")

    def find_by_sku(self, sku: str) -> StoreProduct | None:
        response = self._call("GET", "/products", params={"sku": sku})
        self._raise_for(response)
        rows = response.json()
        if not isinstance(rows, list) or not rows:
            return None
        return _product(rows[0])

    def create_draft(self, listing: ListingPayload) -> tuple[StoreProduct, bool]:
        # No status: DropShop makes every integration product a draft (only its admin publishes).
        body = {
            "sku": listing.sku,
            "name": listing.name,
            "description": listing.description,
            "price": f"{listing.price:.2f}",
            "stock": listing.stock,
            "image_url": listing.image_url,
        }
        response = self._call("POST", "/products", json=body)
        if response.status_code == 409:
            existing = self.find_by_sku(listing.sku)
            if existing is None:
                raise StoreRejected(REFUSED)
            return existing, True
        self._raise_for(response)
        return _product(response.json()), False
