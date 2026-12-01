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
) -> OrderFact:
    total = sum((i.line_total for i in items), Decimal(0))
    return OrderFact(status, currency, total, country, END - timedelta(days=days_ago), items)


COSTS = {"DG-FAN": CostFact(Decimal("600.00"), "INR", END - timedelta(days=40))}


def test_revenue_counts_paid_and_shipped_only() -> None:
    orders = [
        order("paid", 1),
        order("shipped", 2, (FAN, LAMP)),
        order("pending", 3),
        order("cancelled", 4),
    ]
    s = summarize(orders, COSTS, end=END, days=30)
    inr = s.currencies[0]
    assert (inr.paid_orders, inr.revenue, inr.units) == (2, Decimal("4495.50"), 5)
    assert inr.average_order_value == Decimal("2247.75")
    assert (inr.pending, inr.cancelled) == (1, 1)
    assert inr.cancel_rate == Decimal("0.3333")


def test_currencies_are_never_mixed() -> None:
    orders = [order("paid", 1), order("paid", 2, currency="USD", country="US")]
    s = summarize(orders, COSTS, end=END, days=30)
    assert [(c.currency, c.revenue) for c in s.currencies] == [
        ("INR", Decimal("1998.00")),
        ("USD", Decimal("1998.00")),
    ]
    usd_fan = next(p for p in s.products if p.currency == "USD")
    assert usd_fan.gross_margin is None  # the cost is in INR: unknown, never converted


def test_estimated_gross_margin_and_unknown_costs() -> None:
    s = summarize([order("paid", 1, (FAN, LAMP))], COSTS, end=END, days=30)
    fan = next(p for p in s.products if p.sku == "DG-FAN")
    lamp = next(p for p in s.products if p.sku == "LAMP-1")
    assert (fan.revenue, fan.landed_cost, fan.gross_margin) == (
        Decimal("1998.00"),
        Decimal("600.00"),
        Decimal("798.00"),
    )
    assert fan.margin_rate == Decimal("0.3994")
    assert (lamp.gross_margin, lamp.margin_rate, lamp.landed_cost) == (None, None, None)
    assert any("margin is unknown" in n.text and n.kind == "fact" for n in s.notes)


def test_period_boundaries_and_previous_period() -> None:
    orders = [
        order("paid", 0.5),  # this period
        order("paid", 30.0001),  # previous period
        order("paid", 31),
        order("paid", 61),  # older than both: ignored
    ]
    s = summarize(orders, COSTS, end=END, days=30)
    inr = s.currencies[0]
    assert (inr.paid_orders, inr.previous_paid_orders) == (1, 2)
    assert inr.revenue_change_pct == Decimal("-50.0000")
    assert any("down 50.0%" in n.text for n in s.notes)


def test_no_previous_revenue_has_no_change() -> None:
    s = summarize([order("paid", 1)], COSTS, end=END, days=7)
    assert s.currencies[0].revenue_change_pct is None
    assert not any("compared with" in n.text for n in s.notes)


def test_low_margin_and_many_cancellations_are_hypotheses() -> None:
    costly = {"DG-FAN": CostFact(Decimal("950.00"), "INR", END)}
    orders = [order("paid", 1), order("cancelled", 2), order("cancelled", 3)]
    s = summarize(orders, costly, end=END, days=30)
    hypotheses = [n.text for n in s.notes if n.kind == "hypothesis"]
    assert any("Neck fan: estimated gross margin 4.9% before fees is low" in h for h in hypotheses)
    assert any("66.7% of orders (INR) were cancelled" in h for h in hypotheses)


def test_countries_and_empty_period() -> None:
    orders = [order("paid", 1), order("paid", 2, country="AE"), order("shipped", 3)]
    s = summarize(orders, COSTS, end=END, days=30)
    assert [(c.country, c.paid_orders) for c in s.countries] == [("IN", 2), ("AE", 1)]
    empty = summarize([], COSTS, end=END, days=7)
    assert (empty.currencies, empty.products, empty.notes) == ([], [], [])
