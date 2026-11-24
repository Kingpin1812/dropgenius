"""Deterministic supplier offer comparison (`supplier-compare-v1`).

Pure functions: same offers in, same result out. No currency conversion — offers are
ranked only against offers in the same currency, because an exchange rate would be an
invented number. A value that is unknown is reported as missing, never filled in.

- landed cost = unit price + shipping cost, only when both are known
- rank (1-based, per currency): landed cost, then max delivery days, then MOQ (unknown
  sorts last for both), then offer id; offers without a landed cost are not ranked
- confidence: high / medium / low from supplier verification, source link and gaps;
  an expired quote is always low, with the reason "Quote expired"
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal

COMPARE_VERSION = "supplier-compare-v1"

Confidence = Literal["low", "medium", "high"]

# Fixed order: the UI lists missing details in this order.
FIELD_ORDER = (
    "unit_price",
    "shipping_cost",
    "moq",
    "delivery",
    "return_policy",
    "rating",
    "source_url",
)


@dataclass(frozen=True)
class OfferFacts:
    offer_id: uuid.UUID
    unit_price: Decimal | None
    currency: str | None
    shipping_cost: Decimal | None
    moq: int | None
    delivery_min_days: int | None
    delivery_max_days: int | None
    return_policy: str | None
    rating: Decimal | None
    source_url: str | None
    supplier_verification: str  # read fresh from the supplier on every comparison
    expires_at: datetime | None = None


@dataclass(frozen=True)
class ComparedOffer:
    offer_id: uuid.UUID
    landed_cost: Decimal | None
    currency: str | None
    rank: int | None
    missing: list[str]
    confidence: Confidence
    reasons: list[str]


def _missing(f: OfferFacts) -> list[str]:
    known = {
        "unit_price": f.unit_price is not None,
        "shipping_cost": f.shipping_cost is not None,
        "moq": f.moq is not None,
        "delivery": f.delivery_max_days is not None,  # the upper bound is what matters
        "return_policy": f.return_policy is not None,
        "rating": f.rating is not None,
        "source_url": f.source_url is not None,
    }
    return [name for name in FIELD_ORDER if not known[name]]


def _expired(f: OfferFacts, now: datetime) -> bool:
    return f.expires_at is not None and f.expires_at < now


def _confidence(f: OfferFacts, missing: list[str], *, expired: bool) -> Confidence:
    if expired:
        return "low"  # an expired quote is not a price you can count on
    has_source = f.source_url is not None
    if f.supplier_verification == "verified" and has_source and len(missing) <= 1:
        return "high"
    if f.supplier_verification in ("verified", "partially_verified") and len(missing) <= 3:
        return "medium"
    if f.supplier_verification == "unverified" and has_source and not missing:
        return "medium"
    return "low"


def _reasons(f: OfferFacts, *, expired: bool) -> list[str]:
    reasons: list[str] = []
    if expired:
        reasons.append("Quote expired")
    if f.supplier_verification == "unverified":
        reasons.append("Supplier not verified")
    elif f.supplier_verification == "partially_verified":
        reasons.append("Supplier only partly verified")
    if f.unit_price is None:
        reasons.append("Unit price unknown, so landed cost unknown")
    elif f.shipping_cost is None:
        reasons.append("Shipping cost unknown, so landed cost unknown")
    if f.source_url is None:
        reasons.append("No source link")
    return reasons


def _landed(f: OfferFacts) -> Decimal | None:
    if f.unit_price is None or f.shipping_cost is None:
        return None
    return f.unit_price + f.shipping_cost


def _rank_key(f: OfferFacts, landed: Decimal) -> tuple[Decimal, bool, int, bool, int, str]:
    return (
        landed,
        f.delivery_max_days is None,
        f.delivery_max_days or 0,
        f.moq is None,
        f.moq or 0,
        str(f.offer_id),
    )


def compare_offers(offers: Sequence[OfferFacts], *, now: datetime) -> list[ComparedOffer]:
    """Ranked offers (by currency, then rank), followed by unranked ones in input order.
    `now` is passed in (never read from the clock here) so results stay reproducible."""
    landed = {f.offer_id: _landed(f) for f in offers}

    ranks: dict[uuid.UUID, int] = {}
    groups: dict[str, list[OfferFacts]] = {}
    for f in offers:
        if landed[f.offer_id] is not None and f.currency is not None:
            groups.setdefault(f.currency, []).append(f)
    for members in groups.values():
        members.sort(key=lambda f: _rank_key(f, landed[f.offer_id] or Decimal(0)))
        for position, f in enumerate(members, start=1):
            ranks[f.offer_id] = position

    results = []
    for f in offers:
        missing = _missing(f)
        expired = _expired(f, now)
        results.append(
            ComparedOffer(
                offer_id=f.offer_id,
                landed_cost=landed[f.offer_id],
                currency=f.currency,
                rank=ranks.get(f.offer_id),
                missing=missing,
                confidence=_confidence(f, missing, expired=expired),
                reasons=_reasons(f, expired=expired),
            )
        )
    ranked = sorted(
        (r for r in results if r.rank is not None),
        key=lambda r: (r.currency or "", r.rank or 0),
    )
    unranked = [r for r in results if r.rank is None]
    return ranked + unranked
