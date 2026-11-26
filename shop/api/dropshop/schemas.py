"""Request and response shapes. Money travels as a string with two decimals."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
)

MAX_PRICE = Decimal("9999999999.99")


def _money(value: Decimal) -> Decimal:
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


Price = Annotated[Decimal, AfterValidator(_money)]
MoneyOut = Annotated[Decimal, PlainSerializer(lambda v: f"{v:.2f}", return_type=str)]
Sku = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ImageUrl = Annotated[str | None, Field(max_length=1000), AfterValidator(_http_url)]


class ProductIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: Sku
    name: Name
    description: Annotated[str, Field(max_length=5000)] = ""
    price: Price
    stock: Annotated[int, Field(ge=0, le=1_000_000)]
    status: Literal["draft", "published"] = "draft"
    image_url: ImageUrl = None


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sku: str
    name: str
    description: str
    price: MoneyOut
    currency: str
    stock: int
    status: str
    image_url: str | None
    source: str
    created_at: datetime
    updated_at: datetime
