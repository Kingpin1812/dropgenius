"""Request and response shapes. Money travels as a string with two decimals."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    PlainSerializer,
    StringConstraints,
    model_validator,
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


class ProductUpdate(ProductIn):
    """A full edit. `version` is the product's version when it was loaded: if the product
    changed since (an order took stock), the save is refused instead of overwriting it."""

    version: Annotated[int, Field(ge=1)]


class IntegrationProductIn(BaseModel):
    """What another app (DropGenius) may send: no status. Its products are always drafts;
    only an admin publishes."""

    model_config = ConfigDict(extra="forbid")

    sku: Sku
    name: Name
    description: Annotated[str, Field(max_length=5000)] = ""
    price: Price
    stock: Annotated[int, Field(ge=0, le=1_000_000)]
    image_url: ImageUrl = None


class IntegrationProductUpdate(IntegrationProductIn):
    version: Annotated[int, Field(ge=1)]


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version: int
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


# --- Store: catalog and orders ------------------------------------------------------------


class StoreProductOut(BaseModel):
    """What shoppers see: no SKU source, status or other internal fields."""

    id: uuid.UUID
    name: str
    description: str
    price: MoneyOut
    currency: str
    stock: int
    image_url: str | None


class OrderLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    quantity: Annotated[int, Field(ge=1, le=10)]


class CustomerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    email: EmailStr
    address_line: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
    ]
    city: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    postal_code: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9 -]{3,10}$")]
    country: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]


class OrderIn(BaseModel):
    """What a shopper sends: products and quantities only. Prices come from the database."""

    model_config = ConfigDict(extra="forbid")

    items: Annotated[list[OrderLineIn], Field(min_length=1, max_length=20)]
    customer: CustomerIn

    @model_validator(mode="after")
    def merge_lines(self) -> "OrderIn":
        merged: dict[uuid.UUID, int] = {}
        for line in self.items:
            merged[line.product_id] = merged.get(line.product_id, 0) + line.quantity
        if any(q > 10 for q in merged.values()):
            raise ValueError("At most 10 of each product per order")
        self.items = [OrderLineIn(product_id=p, quantity=q) for p, q in merged.items()]
        return self


class OrderLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sku: str
    name: str
    unit_price: MoneyOut
    quantity: int
    line_total: MoneyOut


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    currency: str
    total: MoneyOut
    items: list[OrderLineOut]
    customer_name: str
    email: str
    address_line: str
    city: str
    postal_code: str
    country: str
    created_at: datetime
    paid_at: datetime | None
    shipped_at: datetime | None
    cancelled_at: datetime | None


class PlacedOrderOut(BaseModel):
    order: OrderOut
    token: str  # the shopper key to this order, shown once


# --- Integration: orders for DropGenius analytics (no personal data) --------------------


class IntegrationOrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: uuid.UUID | None
    sku: str
    name: str
    unit_price: MoneyOut
    quantity: int
    line_total: MoneyOut


class IntegrationOrderOut(BaseModel):
    """An order without the shopper's name, email, address or order token."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    currency: str
    total: MoneyOut
    country: str
    created_at: datetime
    paid_at: datetime | None
    shipped_at: datetime | None
    cancelled_at: datetime | None
    updated_at: datetime
    items: list[IntegrationOrderItemOut]


class IntegrationOrdersPage(BaseModel):
    orders: list[IntegrationOrderOut]
    next_cursor: str | None
