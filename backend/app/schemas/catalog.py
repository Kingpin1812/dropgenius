"""Request/response models for core catalog records: products and suppliers."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Category = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
CountryCode = Annotated[str, StringConstraints(pattern=r"^[A-Za-z]{2}$")]  # ISO 3166-1 alpha-2

WEBSITE_MAX_LENGTH = 500


class ProductCreate(BaseModel):
    """Status is not accepted here: products always start as `candidate`."""

    model_config = ConfigDict(extra="forbid")

    name: Name
    category: Category | None = None
    description: str | None = Field(None, max_length=5000)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    category: str | None
    description: str | None
    status: str
    created_at: datetime
    # Set only by an admin-approved, executed "mark ready for listing" action.
    ready_for_listing_at: datetime | None = None


class SupplierCreate(BaseModel):
    """Verification status is not accepted: it needs defined evidence, never API input (FR-03)."""

    model_config = ConfigDict(extra="forbid")

    name: Name
    website: HttpUrl | None = None  # http/https only — rejects javascript:, data:, etc.
    country: CountryCode | None = None

    @field_validator("website")
    @classmethod
    def _website_fits(cls, value: HttpUrl | None) -> HttpUrl | None:
        if value is not None and len(str(value)) > WEBSITE_MAX_LENGTH:
            raise ValueError(f"website must be at most {WEBSITE_MAX_LENGTH} characters")
        return value

    @field_validator("country")
    @classmethod
    def _upper_country(cls, value: str | None) -> str | None:
        return value.upper() if value is not None else None


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    website: str | None
    country: str | None
    verification_status: str
    created_at: datetime


class VerificationChange(BaseModel):
    """Admin decision on a supplier. The reason is kept in the audit log (FR-03: verified
    needs defined evidence, e.g. provider identity data, direct contact, a sample order)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["unverified", "partially_verified", "verified"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
