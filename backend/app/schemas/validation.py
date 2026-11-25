"""Request/response models for pricing settings and product validation."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

RateIn = Annotated[Decimal, Field(ge=0, le=1, max_digits=6, decimal_places=4)]
MoneyIn = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


class AssumptionsIn(BaseModel):
    """Store-wide pricing settings. Rates are fractions (0.18 = 18%). Tax, import duty,
    return rate and advertising may be unknown (null); fees and costs may be 0, never
    unknown. Saving creates a new version; the old one is kept."""

    model_config = ConfigDict(extra="forbid")

    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
    price_includes_tax: bool
    tax_rate: RateIn | None
    duty_rate: RateIn | None
    return_rate: RateIn | None
    payment_fee_rate: RateIn
    payment_fee_fixed: MoneyIn
    store_fee_rate: RateIn
    packaging_cost: MoneyIn
    fulfillment_cost: MoneyIn
    ad_cost_per_order: MoneyIn | None
    target_margin: RateIn


class AssumptionsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    currency: str
    price_includes_tax: bool
    tax_rate: Decimal | None
    duty_rate: Decimal | None
    return_rate: Decimal | None
    payment_fee_rate: Decimal
    payment_fee_fixed: Decimal
    store_fee_rate: Decimal
    packaging_cost: Decimal
    fulfillment_cost: Decimal
    ad_cost_per_order: Decimal | None
    target_margin: Decimal
    created_at: datetime


class ValidationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selling_price: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class ValidationOfferOut(BaseModel):
    id: uuid.UUID
    supplier_name: str
    product_match: str


class ValidationOut(BaseModel):
    """A frozen calculation: money and rates are exact strings; null means unknown."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    offer: ValidationOfferOut
    assumptions_id: uuid.UUID
    selling_price: Decimal
    pricing_version: str
    risk_version: str
    inputs: dict[str, Any]
    results: dict[str, Any]
    formulas: dict[str, str]
    missing: list[str]
    unreachable: list[str]
    reasons: list[str]
    recommendation: str
    # True when an admin decision was kept: this calculation did not change the status.
    override_kept: bool
    created_at: datetime


class DecisionIn(BaseModel):
    """Admin decision that replaces the recommendation. The reason goes to the audit log."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["approved", "needs_review", "rejected"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
