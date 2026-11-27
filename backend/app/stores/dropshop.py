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
    StoreUncertain,
    same_listing,
)

UNREACHABLE = "Can't reach DropShop"
UNCERTAIN = (
    "DropShop did not answer, so the listing may have been created. "
    "Request approval again: it will be linked if it exists."
)
BAD_KEY = "The DropShop key is not valid"
READ_ONLY = "The DropShop key is read-only"
REFUSED = "DropShop refused the listing"
TAKEN = "Another DropShop product already uses this SKU"
ODD_ANSWER = "DropShop sent an unexpected answer"
TIMEOUT_SECONDS = 10.0


def _product(data: Any) -> StoreProduct:
    """A store product from the API's JSON; anything malformed is a rejection."""
    if not isinstance(data, dict) or not isinstance(data.get("id"), str):
        raise StoreRejected(REFUSED)
    try:
        image = data.get("image_url")
        return StoreProduct(
            id=data["id"],
            sku=str(data["sku"]),
            name=str(data["name"]),
            price=Decimal(str(data["price"])),
            status=str(data["status"]),
            description=str(data.get("description") or ""),
            stock=int(data.get("stock", 0)),
            image_url=str(image) if image else None,
            source=str(data.get("source", "")),
        )
    except (KeyError, InvalidOperation, TypeError, ValueError):
        raise StoreRejected(REFUSED) from None


def _json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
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
        """A connection that never opened is certainly not sent (StoreUnavailable); a
        request that went out without an answer may have arrived (StoreUncertain)."""
        try:
            return self._client.request(
                method,
                self._base + path,
                headers=self._headers,
                timeout=TIMEOUT_SECONDS,
                follow_redirects=False,
                **kwargs,
            )
        except (httpx.ConnectError, httpx.ConnectTimeout):
            raise StoreUnavailable(UNREACHABLE) from None
        except httpx.HTTPError:
            raise StoreUncertain(UNCERTAIN) from None

    @staticmethod
    def _raise_for(response: httpx.Response, *, expected: int) -> None:
        if response.status_code == 401:
            raise StoreAuthError(BAD_KEY)
        if response.status_code == 403:
            raise StoreAuthError(READ_ONLY)
        if response.status_code != expected:
            raise StoreRejected(REFUSED)

    def health_check(self) -> StoreHealth:
        try:
            response = self._call("GET", "/me")
        except StoreUnavailable:
            return StoreHealth(True, False, None, None, UNREACHABLE)
        if response.status_code == 401:
            return StoreHealth(True, True, None, None, BAD_KEY)
        try:
            data = response.json() if response.status_code == 200 else None
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return StoreHealth(True, True, None, None, ODD_ANSWER)
        scope, currency = data.get("scope"), data.get("currency")
        return StoreHealth(True, True, str(scope or ""), str(currency or ""), "Connected")

    def find_by_sku(self, sku: str) -> StoreProduct | None:
        response = self._call("GET", "/products", params={"sku": sku})
        self._raise_for(response, expected=200)
        rows = _json(response)
        if not isinstance(rows, list) or not rows:
            return None
        return _product(rows[0])

    def _link_existing(self, listing: ListingPayload) -> tuple[StoreProduct, bool]:
        """The SKU exists: link it only if it is exactly our own draft of this listing."""
        existing = self.find_by_sku(listing.sku)
        if existing is None or not same_listing(existing, listing):
            raise StoreRejected(TAKEN)
        return existing, True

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
        try:
            response = self._call("POST", "/products", json=body)
        except StoreUncertain:
            # It may have been created: look before saying anything.
            try:
                existing = self.find_by_sku(listing.sku)
            except StoreUnavailable:
                raise StoreUncertain(UNCERTAIN) from None
            if existing is None:
                raise StoreUnavailable(UNREACHABLE) from None  # it was not created
            if not same_listing(existing, listing):
                raise StoreRejected(TAKEN) from None
            return existing, True
        if response.status_code == 409:
            return self._link_existing(listing)
        self._raise_for(response, expected=201)
        return _product(_json(response)), False
