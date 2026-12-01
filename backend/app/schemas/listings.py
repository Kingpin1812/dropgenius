"""Listing drafts. The rules match DropShop's ProductIn, so an approved listing is never
refused by the store for a shape reason."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
)

MAX_PRICE = Decimal("9999999999.99")


def _price(value: Decimal) -> Decimal:
    if not value.is_finite() or value <= 0 or value > MAX_PRICE:
        raise ValueError("Use a price above 0 and at most 9999999999.99")
    if value.as_tuple().exponent < -2:  # type: ignore[operator]
        raise ValueError("Use at most 2 decimal places")
    return value.quantize(Decimal("0.01"))


def _http_url(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if not value.lower().startswith(("https://", "http://")):
        raise ValueError("Use an http(s) link")
    return value


Money = Annotated[Decimal, PlainSerializer(lambda v: f"{v:.2f}", return_type=str)]


class ListingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: Annotated[str, Field(max_length=5000)] = ""
    price: Annotated[Decimal, AfterValidator(_price)]
    stock: Annotated[int, Field(ge=0, le=1_000_000)]
    image_url: Annotated[str | None, Field(max_length=1000), AfterValidator(_http_url)] = None


class ListingSuggestion(BaseModel):
    """A starting point for a new listing; the price is None when no calculation exists."""

    sku: str
    title: str
    description: str
    price: Money | None
    stock: int
    image_url: str | None


class ListingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    sku: str
    title: str
    description: str
    price: Money
    stock: int
    image_url: str | None
    status: str
    store_name: str | None
    store_product_id: str | None
    store_url: str | None = None
    published_at: datetime | None
    error: str | None
    updated_at: datetime


class ListingView(BaseModel):
    listing: ListingOut | None
    suggestion: ListingSuggestion | None
