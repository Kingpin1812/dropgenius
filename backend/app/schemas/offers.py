"""Request/response models for supplier offers. Unknown values are None, never guessed."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.schemas.catalog import CountryCode, SupplierCreate, SupplierOut
from app.schemas.research import EvidenceOut

Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]  # ISO 4217
Days = Annotated[int, Field(ge=0, le=365)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]

SOURCE_URL_MAX_LENGTH = 1000


class OfferCreate(BaseModel):
    """One supplier offer. Give `supplier_id` (existing) or `supplier` (find or create by
    name). Verification status is never accepted here (FR-03)."""

    model_config = ConfigDict(extra="forbid")

    supplier_id: uuid.UUID | None = None
    supplier: SupplierCreate | None = None
    product_match: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)
    ]
    unit_price: Money | None = None
    currency: Currency | None = None
    moq: Annotated[int, Field(ge=1)] | None = None
    shipping_cost: Money | None = None
    shipping_destination: CountryCode | None = None
    delivery_min_days: Days | None = None
    delivery_max_days: Days | None = None
    return_policy: ShortText | None = None
    rating: Annotated[Decimal, Field(ge=0, le=5, max_digits=3, decimal_places=2)] | None = None
    rating_count: Annotated[int, Field(ge=0)] | None = None
    source_url: HttpUrl | None = None  # http/https only
    quoted_at: datetime | None = None
    expires_at: datetime | None = None
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None

    @field_validator("source_url")
    @classmethod
    def _url_fits(cls, value: HttpUrl | None) -> HttpUrl | None:
        if value is not None and len(str(value)) > SOURCE_URL_MAX_LENGTH:
            raise ValueError(f"source_url must be at most {SOURCE_URL_MAX_LENGTH} characters")
        return value

    @field_validator("quoted_at", "expires_at")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        """Times without a zone (e.g. "2026-11-23" from a CSV) are read as UTC."""
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value

    @field_validator("shipping_destination")
    @classmethod
    def _upper_country(cls, value: str | None) -> str | None:
        return value.upper() if value is not None else None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if (self.supplier_id is None) == (self.supplier is None):
            raise ValueError("Give either supplier_id or supplier, not both")
        if (self.unit_price is not None or self.shipping_cost is not None) and not self.currency:
            raise ValueError("currency is required when a price or shipping cost is given")
        if (
            self.delivery_min_days is not None
            and self.delivery_max_days is not None
            and self.delivery_min_days > self.delivery_max_days
        ):
            raise ValueError("delivery_min_days must not exceed delivery_max_days")
        if self.quoted_at and self.expires_at and self.expires_at < self.quoted_at:
            raise ValueError("expires_at must not be before quoted_at")
        return self


class OfferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    supplier: SupplierOut
    source: str
    product_match: str
    unit_price: Decimal | None
    currency: str | None
    moq: int | None
    shipping_cost: Decimal | None
    shipping_destination: str | None
    delivery_min_days: int | None
    delivery_max_days: int | None
    return_policy: str | None
    rating: Decimal | None
    rating_count: int | None
    source_url: str | None
    quoted_at: datetime | None
    expires_at: datetime | None
    notes: str | None
    is_preferred: bool
    created_at: datetime


class ComparedOfferOut(BaseModel):
    """Deterministic comparison result for one offer (see app/suppliers/compare.py)."""

    model_config = ConfigDict(from_attributes=True)

    offer_id: uuid.UUID
    landed_cost: Decimal | None
    currency: str | None
    rank: int | None  # 1-based within its currency; None when landed cost is unknown
    missing: list[str]
    confidence: str
    reasons: list[str]


class ComparisonRow(BaseModel):
    offer: OfferOut
    compared: ComparedOfferOut


class ComparisonOut(BaseModel):
    version: str
    currencies: list[str]
    offers: list[ComparisonRow]  # ranked (by currency, rank), then unranked


class RowError(BaseModel):
    """One CSV problem. `row` is the spreadsheet row (header = 1; 0 = the whole file).
    The message never repeats the cell's contents."""

    row: int
    field: str | None
    message: str


CSV_MAX_CHARS = 200 * 1024


class ImportRequest(BaseModel):
    """CSV text (the dashboard reads the file). preview=True: check only, write nothing."""

    model_config = ConfigDict(extra="forbid")

    csv: str = Field(max_length=CSV_MAX_CHARS)
    preview: bool = True


class ImportResult(BaseModel):
    rows: int
    created: int
    errors: list[RowError]
    preview: list[OfferCreate]


class LeadsOut(BaseModel):
    """Web search results to check by hand. Not offers, and never stored."""

    status: str  # the search source's own status: success / partial / unavailable / error …
    warnings: list[str]
    query: str
    leads: list[EvidenceOut]
