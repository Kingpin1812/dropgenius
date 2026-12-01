"""Sales report maths (Phase 11a): exact Decimal sums, currencies kept apart, honest notes."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.services.analytics import CostFact, ItemFact, OrderFact, summarize

END = datetime(2026, 12, 1, tzinfo=UTC)
FAN = ItemFact("DG-FAN", "Neck fan", 2, Decimal("1998.00"))
LAMP = ItemFact("LAMP-1", "Lamp", 1, Decimal("499.50"))


def order(
    status: str,
    days_ago: float,
    items: tuple[ItemFact, ...] = (FAN,),
    *,
    currency: str = "INR",
    country: str = "IN",
    paid: bool | None = None,
) -> OrderFact:
    total = sum((i.line_total for i in items), Decimal(0))
    was_paid = status in ("paid", "shipped") if paid is None else paid
    return OrderFact(
        status, currency, total, country, END - timedelta(days=days_ago), items, was_paid
    )


NO_TAX = {"DG-FAN": CostFact(Decimal("600.00"), "INR", END - timedelta(days=40))}


def test_revenue_counts_paid_and_shipped_only() -> None:
    orders = [
        order("paid", 1),
        order("shipped", 2, (FAN, LAMP)),
        order("pending", 3),
        order("cancelled", 4, paid=True),
    ]
    inr = summarize(orders, NO_TAX, end=END, days=30).currencies[0]
    assert (inr.paid_orders, inr.revenue, inr.units) == (2, Decimal("4495.50"), 5)
    assert inr.average_order_value == Decimal("2247.75")
    assert (inr.pending, inr.cancelled, inr.unpaid_expired) == (1, 1, 0)
    assert inr.cancel_rate == Decimal("0.3333")


def test_expired_checkouts_are_not_cancellations() -> None:
    # Review finding: unpaid checkouts that expired inflated the cancel rate and triggered
    # "check delivery times" advice.
    orders = [
        order("paid", 1),
        order("cancelled", 2, paid=False),
        order("cancelled", 3, paid=False),
    ]
    s = summarize(orders, NO_TAX, end=END, days=30)
    inr = s.currencies[0]
    assert (inr.cancelled, inr.unpaid_expired, inr.cancel_rate) == (0, 2, Decimal("0"))
    assert any(n.text.startswith("2 checkouts (INR) expired") for n in s.notes)
    assert not any(n.kind == "hypothesis" for n in s.notes)


def test_currencies_are_never_mixed() -> None:
    orders = [order("paid", 1), order("paid", 2, currency="USD", country="US")]
    s = summarize(orders, NO_TAX, end=END, days=30)
    assert [(c.currency, c.revenue) for c in s.currencies] == [
        ("INR", Decimal("1998.00")),
        ("USD", Decimal("1998.00")),
    ]
    usd_fan = next(p for p in s.products if p.currency == "USD")
    assert (usd_fan.gross_margin, usd_fan.unknown_reason) == (None, "other_currency")
    tops = [n.text for n in s.notes if n.text.startswith("Top product")]
    assert len(tops) == 2  # one per currency, never compared across currencies


def test_margin_uses_revenue_without_tax_like_the_validation() -> None:
    # Review finding: the margin included tax, unlike the validation's gross margin.
    taxed = {
        "DG-FAN": CostFact(
            Decimal("600.00"), "INR", END, price_includes_tax=True, tax_rate=Decimal("0.18")
        )
    }
    one = ItemFact("DG-FAN", "Neck fan", 1, Decimal("999.00"))
    fan = summarize([order("paid", 1, (one,))], taxed, end=END, days=30).products[0]
    assert (fan.revenue, fan.net_revenue, fan.gross_margin) == (
        Decimal("999.00"),
        Decimal("846.61"),
        Decimal("246.61"),
    )
    assert fan.margin_rate == Decimal("0.2913")


def test_estimated_gross_margin_and_unknown_costs() -> None:
    s = summarize([order("paid", 1, (FAN, LAMP))], NO_TAX, end=END, days=30)
    fan = next(p for p in s.products if p.sku == "DG-FAN")
    lamp = next(p for p in s.products if p.sku == "LAMP-1")
    assert (fan.net_revenue, fan.landed_cost, fan.gross_margin) == (
        Decimal("1998.00"),
        Decimal("600.00"),
        Decimal("798.00"),
    )
    assert fan.margin_rate == Decimal("0.3994")
    assert (lamp.gross_margin, lamp.unknown_reason, lamp.landed_cost) == (None, "no_listing", None)
    assert any("margin of 1 sold product is unknown" in n.text for n in s.notes)


def test_unknown_tax_rate_or_cost_is_unknown_not_zero() -> None:
    no_rate = {"DG-FAN": CostFact(Decimal("600"), "INR", END, price_includes_tax=True)}
    no_cost = {"DG-FAN": CostFact(None, "INR", END)}
    a = summarize([order("paid", 1)], no_rate, end=END, days=30).products[0]
    b = summarize([order("paid", 1)], no_cost, end=END, days=30).products[0]
    assert (a.gross_margin, a.unknown_reason) == (None, "no_tax_rate")
    assert (b.gross_margin, b.unknown_reason) == (None, "no_cost")


def test_period_boundaries_and_previous_period() -> None:
    orders = [
        order("paid", 0.5),  # this period
        order("paid", 30.0001),  # previous period
        order("paid", 31),
        order("paid", 61),  # older than both: ignored
    ]
    s = summarize(orders, NO_TAX, end=END, days=30)
    inr = s.currencies[0]
    assert (inr.paid_orders, inr.previous_paid_orders) == (1, 2)
    assert inr.revenue_change_pct == Decimal("-50.0000")
    assert any("down 50.0%" in n.text for n in s.notes)


def test_no_change_and_no_previous_revenue() -> None:
    same = summarize([order("paid", 1), order("paid", 31)], NO_TAX, end=END, days=30)
    assert any("is unchanged compared with" in n.text for n in same.notes)
    s = summarize([order("paid", 1)], NO_TAX, end=END, days=7)
    assert s.currencies[0].revenue_change_pct is None
    assert not any("compared with" in n.text for n in s.notes)
    assert s.notes[0].text.startswith("1 paid order, ")


def test_low_margin_and_many_cancellations_are_hypotheses() -> None:
    costly = {"DG-FAN": CostFact(Decimal("950.00"), "INR", END)}
    orders = [order("paid", i) for i in (1, 2, 3)] + [order("cancelled", 4, paid=True)] * 2
    s = summarize(orders, costly, end=END, days=30)
    hypotheses = [n.text for n in s.notes if n.kind == "hypothesis"]
    assert any(
        "Neck fan (DG-FAN): estimated gross margin 4.9% before fees" in h for h in hypotheses
    )
    assert any("40.0% of paid orders (INR) were cancelled" in h for h in hypotheses)


def test_one_cancellation_is_too_few_for_advice() -> None:
    s = summarize([order("cancelled", 1, paid=True)], NO_TAX, end=END, days=30)
    assert s.currencies[0].cancel_rate == Decimal("1.0000")
    assert not any(n.kind == "hypothesis" for n in s.notes)


def test_countries_and_empty_period() -> None:
    orders = [order("paid", 1), order("paid", 2, country="AE"), order("shipped", 3)]
    s = summarize(orders, NO_TAX, end=END, days=30)
    assert [(c.country, c.paid_orders) for c in s.countries] == [("IN", 2), ("AE", 1)]
    empty = summarize([], NO_TAX, end=END, days=7)
    assert (empty.currencies, empty.products, empty.notes) == ([], [], [])
