"""Risk rules and recommendation (`risk-rules-v1`). Pure; no AI, no I/O.

Every rule that applies adds a fixed-text reason. The status is decided in this order:
  1. any unknown input, or offer currency != store currency  -> needs_review
  2. contribution below zero (loses money on every order)    -> rejected
  3. below target margin, supplier unverified, quote stale
     (older than 30 days), expired, or undated               -> needs_review
  4. otherwise                                               -> approved
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from app.validation.pricing import PricingResult

RISK_VERSION = "risk-rules-v1"
QUOTE_MAX_AGE = timedelta(days=30)

Status = Literal["approved", "needs_review", "rejected"]

INPUT_LABELS = {
    "selling_price": "selling price",
    "tax_rate": "tax rate",
    "unit_cost": "unit cost",
    "shipping_cost": "shipping cost",
    "duty_rate": "import duty",
    "packaging_cost": "packaging",
    "fulfillment_cost": "fulfilment",
    "payment_fee_rate": "payment fee %",
    "payment_fee_fixed": "fixed payment fee",
    "store_fee_rate": "store fee %",
    "return_rate": "return rate",
    "ad_cost_per_order": "advertising per order",
}


@dataclass(frozen=True)
class Recommendation:
    status: Status
    reasons: list[str]
    version: str = RISK_VERSION


def quote_is_current(
    quoted_at: datetime | None, expires_at: datetime | None, now: datetime
) -> bool:
    """The same quote rules as `recommend`: dated, not expired, at most 30 days old."""
    if expires_at is not None and expires_at < now:
        return False
    return quoted_at is not None and now - quoted_at <= QUOTE_MAX_AGE


def _percent(rate: Decimal) -> str:
    return f"{(rate * 100).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}%"


def recommend(
    result: PricingResult,
    *,
    target_margin: Decimal,
    supplier_verification: str,
    quoted_at: datetime | None,
    expires_at: datetime | None,
    offer_currency: str | None,
    store_currency: str,
    now: datetime,
) -> Recommendation:
    reasons: list[str] = []
    review = False

    if result.missing:
        reasons.append("Unknown: " + ", ".join(INPUT_LABELS.get(m, m) for m in result.missing))
        review = True
    if offer_currency != store_currency:
        reasons.append(
            f"Offer is in {offer_currency or 'an unknown currency'} but your store sells in "
            f"{store_currency}; prices are never converted"
        )
        review = True

    loses = result.contribution is not None and result.contribution < 0
    if loses:
        reasons.append("Loses money on every order")

    rate = result.contribution_rate
    if result.contribution is not None and not loses and (rate is None or rate < target_margin):
        shown = _percent(rate) if rate is not None else "unknown"
        reasons.append(
            f"Contribution margin {shown} is below your target of {_percent(target_margin)}"
        )
        review = True
    if supplier_verification == "unverified":
        reasons.append("Supplier not verified")
        review = True
    if expires_at is not None and expires_at < now:
        reasons.append("Quote expired")
        review = True
    elif quoted_at is None:
        reasons.append("Quote date unknown")
        review = True
    elif now - quoted_at > QUOTE_MAX_AGE:
        reasons.append("Quote is older than 30 days")
        review = True

    if result.missing or offer_currency != store_currency:
        status: Status = "needs_review"
    elif loses:
        status = "rejected"
    elif review:
        status = "needs_review"
    else:
        status = "approved"
    return Recommendation(status=status, reasons=reasons)
