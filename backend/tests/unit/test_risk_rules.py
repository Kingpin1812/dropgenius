from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.validation.pricing import calculate
from app.validation.risk import RISK_VERSION, recommend
from tests.unit.test_pricing import BASE

D = Decimal
NOW = datetime(2026, 11, 24, tzinfo=UTC)
GOOD = calculate(BASE)  # contribution 251.31, 29.68% of net revenue


def rec(result: Any = GOOD, **kw: Any) -> Any:
    args: dict[str, Any] = {
        "target_margin": D("0.15"),
        "supplier_verification": "verified",
        "quoted_at": NOW - timedelta(days=3),
        "expires_at": None,
        "offer_currency": "INR",
        "store_currency": "INR",
        "now": NOW,
    }
    args.update(kw)
    return recommend(result, **args)


def test_version_is_pinned() -> None:
    assert RISK_VERSION == "risk-rules-v1"


def test_all_good_is_approved() -> None:
    r = rec()
    assert (r.status, r.reasons) == ("approved", [])


def test_missing_inputs_need_review() -> None:
    r = rec(calculate(replace(BASE, duty_rate=None, return_rate=None)))
    assert r.status == "needs_review"
    assert r.reasons[0] == "Unknown: import duty, return rate"


def test_currency_mismatch_needs_review() -> None:
    r = rec(offer_currency="USD")
    assert r.status == "needs_review"
    assert "Offer is in USD but your store sells in INR; prices are never converted" in r.reasons


def test_loss_is_rejected_even_if_also_unverified() -> None:
    losing = calculate(replace(BASE, selling_price=D("500.00")))
    assert losing.contribution is not None and losing.contribution < 0
    r = rec(losing, supplier_verification="unverified")
    assert r.status == "rejected"
    assert r.reasons[:2] == ["Loses money on every order", "Supplier not verified"]


def test_below_target_needs_review() -> None:
    r = rec(target_margin=D("0.40"))
    assert r.status == "needs_review"
    assert r.reasons == ["Contribution margin 29.7% is below your target of 40.0%"]


def test_cm_exactly_target_is_approved_when_all_good() -> None:
    assert GOOD.contribution_rate == D("0.2968")
    assert rec(target_margin=D("0.2968")).status == "approved"


def test_unverified_supplier_needs_review() -> None:
    r = rec(supplier_verification="unverified")
    assert (r.status, r.reasons) == ("needs_review", ["Supplier not verified"])
    assert rec(supplier_verification="partially_verified").status == "approved"


def test_stale_expired_or_undated_quote_needs_review() -> None:
    stale = rec(quoted_at=NOW - timedelta(days=31))
    expired = rec(expires_at=NOW - timedelta(seconds=1))
    undated = rec(quoted_at=None)
    assert (stale.status, stale.reasons) == ("needs_review", ["Quote is older than 30 days"])
    assert (expired.status, expired.reasons) == ("needs_review", ["Quote expired"])
    assert (undated.status, undated.reasons) == ("needs_review", ["Quote date unknown"])
    assert rec(quoted_at=NOW - timedelta(days=30)).status == "approved"  # 30 days is still fine
