import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from app.suppliers.compare import COMPARE_VERSION, OfferFacts, compare_offers

NOW = datetime(2026, 11, 24, tzinfo=UTC)


def facts(**kw: Any) -> OfferFacts:
    data: dict[str, Any] = {
        "offer_id": uuid.uuid4(),
        "unit_price": Decimal("100.00"),
        "currency": "INR",
        "shipping_cost": Decimal("20.00"),
        "moq": 10,
        "delivery_min_days": 3,
        "delivery_max_days": 7,
        "return_policy": "30 days",
        "rating": Decimal("4.5"),
        "source_url": "https://supplier.example.com/fan",
        "supplier_verification": "verified",
        "expires_at": None,
    }
    data.update(kw)
    return OfferFacts(**data)


def by_id(results: list[Any]) -> dict[uuid.UUID, Any]:
    return {r.offer_id: r for r in results}


def test_version_is_pinned() -> None:
    assert COMPARE_VERSION == "supplier-compare-v1"


def test_landed_cost_is_exact_decimal() -> None:
    [r] = compare_offers(
        [facts(unit_price=Decimal("0.10"), shipping_cost=Decimal("0.20"))], now=NOW
    )
    assert r.landed_cost == Decimal("0.30")
    assert r.rank == 1


def test_unknown_shipping_means_unknown_landed_cost_and_no_rank() -> None:
    [r] = compare_offers([facts(shipping_cost=None)], now=NOW)
    assert r.landed_cost is None
    assert r.rank is None
    assert "shipping_cost" in r.missing
    assert "Shipping cost unknown, so landed cost unknown" in r.reasons


def test_unknown_price_means_no_rank() -> None:
    [r] = compare_offers([facts(unit_price=None)], now=NOW)
    assert (r.landed_cost, r.rank) == (None, None)
    assert "Unit price unknown, so landed cost unknown" in r.reasons


def test_rank_only_within_a_currency() -> None:
    cheap_inr = facts(unit_price=Decimal("50.00"))
    dear_inr = facts(unit_price=Decimal("500.00"))
    usd = facts(unit_price=Decimal("1.00"), shipping_cost=Decimal("1.00"), currency="USD")
    results = by_id(compare_offers([dear_inr, usd, cheap_inr], now=NOW))
    assert results[cheap_inr.offer_id].rank == 1
    assert results[dear_inr.offer_id].rank == 2
    # 2.00 USD is never compared with INR amounts: it is first in its own group.
    assert results[usd.offer_id].rank == 1
    assert results[usd.offer_id].currency == "USD"
    assert results[usd.offer_id].landed_cost == Decimal("2.00")


def test_ranked_first_by_currency_then_rank_then_unranked() -> None:
    unranked = facts(shipping_cost=None)
    a = facts(unit_price=Decimal("10.00"), currency="USD")
    b = facts(unit_price=Decimal("5.00"))
    c = facts(unit_price=Decimal("1.00"))
    ordered = [r.offer_id for r in compare_offers([unranked, a, b, c], now=NOW)]
    assert ordered == [c.offer_id, b.offer_id, a.offer_id, unranked.offer_id]


def test_ties_break_by_delivery_then_moq_then_id() -> None:
    slow = facts(delivery_max_days=20)
    fast_big_moq = facts(delivery_max_days=5, moq=500)
    fast_small_moq = facts(delivery_max_days=5, moq=5)
    unknown_delivery = facts(delivery_min_days=None, delivery_max_days=None)
    ranks = by_id(compare_offers([slow, unknown_delivery, fast_big_moq, fast_small_moq], now=NOW))
    assert ranks[fast_small_moq.offer_id].rank == 1
    assert ranks[fast_big_moq.offer_id].rank == 2
    assert ranks[slow.offer_id].rank == 3
    assert ranks[unknown_delivery.offer_id].rank == 4  # unknown sorts last, never "fast"

    ids = sorted([uuid.uuid4(), uuid.uuid4()], key=str)
    twins = [facts(offer_id=ids[1]), facts(offer_id=ids[0])]
    first = next(r for r in compare_offers(twins, now=NOW) if r.rank == 1)
    assert first.offer_id == ids[0]


def test_missing_fields_listed_in_fixed_order() -> None:
    [r] = compare_offers(
        [
            facts(
                source_url=None,
                rating=None,
                return_policy=None,
                delivery_max_days=None,
                moq=None,
                shipping_cost=None,
                unit_price=None,
                currency=None,
            )
        ],
        now=NOW,
    )
    assert r.missing == [
        "unit_price",
        "shipping_cost",
        "moq",
        "delivery",
        "return_policy",
        "rating",
        "source_url",
    ]


def test_confidence_rules() -> None:
    high = facts()
    one_missing_verified = facts(rating=None)
    partly = facts(supplier_verification="partially_verified", rating=None, moq=None)
    unverified_complete = facts(supplier_verification="unverified")
    unverified_gap = facts(supplier_verification="unverified", rating=None)
    verified_no_source = facts(source_url=None)
    many_missing = facts(rating=None, moq=None, return_policy=None, shipping_cost=None)
    got = by_id(
        compare_offers(
            [
                high,
                one_missing_verified,
                partly,
                unverified_complete,
                unverified_gap,
                verified_no_source,
                many_missing,
            ],
            now=NOW,
        )
    )
    assert got[high.offer_id].confidence == "high"
    assert got[one_missing_verified.offer_id].confidence == "high"
    assert got[partly.offer_id].confidence == "medium"
    assert got[unverified_complete.offer_id].confidence == "medium"
    assert got[unverified_gap.offer_id].confidence == "low"
    assert got[verified_no_source.offer_id].confidence == "medium"
    assert got[many_missing.offer_id].confidence == "low"
    assert "Supplier not verified" in got[unverified_gap.offer_id].reasons
    assert "No source link" in got[verified_no_source.offer_id].reasons


def test_expired_quote_is_low_confidence_with_reason() -> None:
    # Review I-4: an expired quote ranked #1 with "high" confidence.
    from datetime import UTC, datetime, timedelta

    now = datetime(2026, 11, 24, tzinfo=UTC)
    fresh = facts(expires_at=now + timedelta(days=5))
    expired = facts(expires_at=now - timedelta(days=1))
    got = by_id(compare_offers([fresh, expired], now=now))
    assert got[fresh.offer_id].confidence == "high"
    assert got[expired.offer_id].confidence == "low"
    assert "Quote expired" in got[expired.offer_id].reasons
