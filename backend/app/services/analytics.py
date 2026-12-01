"""Sales reports from the synced store orders (Phase 11a). Deterministic: Decimal money,
UTC periods, no AI. Every number traces back to order rows or a saved validation.

- Revenue = totals of `paid` and `shipped` orders placed in the period, per currency (never
  mixed), as charged (tax included when prices include tax). `pending` orders are not
  revenue. Orders cancelled after payment are counted as cancellations; checkouts that
  expired unpaid are counted apart (they are not a delivery or product problem).
- Estimated gross margin (before fees) = revenue without tax - units x `landed_cost` of the
  product's latest validation in the same currency, using that validation's tax settings,
  so the margin means the same here as in the validation. Missing cost, tax rate or
  currency match: "unknown" (with the reason), never 0.
- Notes are fixed sentences, each tagged `fact` (read from the data) or `hypothesis` (a
  possible reason to check), as the Sales Analytics agent rules require (CLAUDE.md §5.6).
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Listing, MarketingDraft, ProductValidation, StoreOrder, StoreSyncState

REVENUE = ("paid", "shipped")
CENT = Decimal("0.01")
LOW_MARGIN = Decimal("0.15")
HIGH_CANCEL = Decimal("0.20")
MIN_ORDERS_FOR_RATE_NOTE = 5
UnknownReason = Literal["no_listing", "no_cost", "other_currency", "no_tax_rate"]


@dataclass(frozen=True)
class ItemFact:
    sku: str
    name: str
    quantity: int
    line_total: Decimal


@dataclass(frozen=True)
class OrderFact:
    status: str
    currency: str
    total: Decimal
    country: str
    ordered_at: datetime
    items: tuple[ItemFact, ...]
    paid: bool = False  # True when the store recorded a payment (paid_at)


@dataclass(frozen=True)
class CostFact:
    landed_cost: Decimal | None
    currency: str
    validated_at: datetime
    price_includes_tax: bool = False
    tax_rate: Decimal | None = None


class CurrencySummary(BaseModel):
    currency: str
    paid_orders: int
    revenue: Decimal
    average_order_value: Decimal | None
    units: int
    cancelled: int  # cancelled after payment
    cancel_rate: Decimal | None
    unpaid_expired: int  # checkouts that were never paid
    pending: int
    previous_paid_orders: int
    previous_revenue: Decimal
    revenue_change_pct: Decimal | None


class ProductSummary(BaseModel):
    sku: str
    name: str
    currency: str
    units: int
    revenue: Decimal
    net_revenue: Decimal | None  # without tax, as in the validation
    landed_cost: Decimal | None
    cost_from: datetime | None
    gross_margin: Decimal | None
    margin_rate: Decimal | None
    unknown_reason: UnknownReason | None


class CountrySummary(BaseModel):
    country: str
    paid_orders: int


class Note(BaseModel):
    kind: Literal["fact", "hypothesis"]
    text: str


class Summary(BaseModel):
    days: int
    start: datetime
    end: datetime
    currencies: list[CurrencySummary]
    products: list[ProductSummary]
    countries: list[CountrySummary]
    notes: list[Note]


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _rate(part: Decimal | int, whole: Decimal | int) -> Decimal | None:
    if not whole:
        return None
    return (Decimal(part) / Decimal(whole)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _pct(rate: Decimal) -> str:
    return f"{(rate * 100).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}%"


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _margin(
    revenue: Decimal, units: int, cost: CostFact | None, currency: str
) -> tuple[Decimal | None, Decimal | None, UnknownReason | None]:
    """(net revenue, gross margin, reason when unknown) with the validation's tax rules."""
    if cost is None:
        return None, None, "no_listing"
    if cost.currency != currency:
        return None, None, "other_currency"
    if cost.price_includes_tax:
        if cost.tax_rate is None:
            return None, None, "no_tax_rate"
        net = _money(revenue / (1 + cost.tax_rate))
    else:
        net = revenue
    if cost.landed_cost is None:
        return net, None, "no_cost"
    return net, _money(net - units * cost.landed_cost), None


def summarize(
    orders: list[OrderFact],
    costs: dict[str, CostFact],
    *,
    end: datetime,
    days: int,
) -> Summary:
    start = end - timedelta(days=days)
    prev_start = start - timedelta(days=days)
    now_orders = [o for o in orders if start <= o.ordered_at < end]
    prev_orders = [o for o in orders if prev_start <= o.ordered_at < start]

    currencies: list[CurrencySummary] = []
    for cur in sorted({o.currency for o in now_orders + prev_orders}):
        here = [o for o in now_orders if o.currency == cur]
        sold = [o for o in here if o.status in REVENUE]
        before = [o for o in prev_orders if o.currency == cur and o.status in REVENUE]
        revenue = _money(sum((o.total for o in sold), Decimal(0)))
        previous = _money(sum((o.total for o in before), Decimal(0)))
        cancelled = sum(1 for o in here if o.status == "cancelled" and o.paid)
        expired = sum(1 for o in here if o.status == "cancelled" and not o.paid)
        change = _rate(revenue - previous, previous)
        currencies.append(
            CurrencySummary(
                currency=cur,
                paid_orders=len(sold),
                revenue=revenue,
                average_order_value=_money(revenue / len(sold)) if sold else None,
                units=sum(i.quantity for o in sold for i in o.items),
                cancelled=cancelled,
                cancel_rate=_rate(cancelled, len(sold) + cancelled),
                unpaid_expired=expired,
                pending=sum(1 for o in here if o.status == "pending"),
                previous_paid_orders=len(before),
                previous_revenue=previous,
                revenue_change_pct=change * 100 if change is not None else None,
            )
        )

    lines: dict[tuple[str, str], list[ItemFact]] = defaultdict(list)
    for o in now_orders:
        if o.status in REVENUE:
            for i in o.items:
                lines[(o.currency, i.sku)].append(i)
    products: list[ProductSummary] = []
    for (cur, sku), items in sorted(lines.items()):
        units = sum(i.quantity for i in items)
        revenue = _money(sum((i.line_total for i in items), Decimal(0)))
        cost = costs.get(sku)
        net, margin, reason = _margin(revenue, units, cost, cur)
        usable = cost is not None and reason is None
        products.append(
            ProductSummary(
                sku=sku,
                name=items[0].name,
                currency=cur,
                units=units,
                revenue=revenue,
                net_revenue=net,
                landed_cost=cost.landed_cost if usable and cost else None,
                cost_from=cost.validated_at if usable and cost else None,
                gross_margin=margin,
                margin_rate=_rate(margin, net) if margin is not None and net else None,
                unknown_reason=reason,
            )
        )

    by_country: dict[str, int] = defaultdict(int)
    for o in now_orders:
        if o.status in REVENUE:
            by_country[o.country or "?"] += 1
    countries = [
        CountrySummary(country=c, paid_orders=n)
        for c, n in sorted(by_country.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    return Summary(
        days=days,
        start=start,
        end=end,
        currencies=currencies,
        products=products,
        countries=countries,
        notes=_notes(currencies, products, days),
    )


def _notes(
    currencies: list[CurrencySummary], products: list[ProductSummary], days: int
) -> list[Note]:
    notes: list[Note] = []
    for c in currencies:
        notes.append(
            Note(
                kind="fact",
                text=f"{_plural(c.paid_orders, 'paid order')}, revenue {c.currency} {c.revenue} "
                f"in the last {days} days.",
            )
        )
        if c.revenue_change_pct is not None:
            change = c.revenue_change_pct.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            text = (
                f"Revenue ({c.currency}) is unchanged"
                if change == 0
                else f"Revenue ({c.currency}) is {'up' if change > 0 else 'down'} {abs(change)}%"
            )
            notes.append(Note(kind="fact", text=f"{text} compared with the previous {days} days."))
        if c.unpaid_expired:
            notes.append(
                Note(
                    kind="fact",
                    text=f"{_plural(c.unpaid_expired, 'checkout')} ({c.currency}) expired "
                    "without payment.",
                )
            )
        enough = c.paid_orders + c.cancelled >= MIN_ORDERS_FOR_RATE_NOTE
        if enough and c.cancel_rate is not None and c.cancel_rate > HIGH_CANCEL:
            notes.append(
                Note(
                    kind="hypothesis",
                    text=f"{_pct(c.cancel_rate)} of paid orders ({c.currency}) were cancelled: "
                    "check delivery times, stock and the product description.",
                )
            )
    for cur in sorted({p.currency for p in products}):
        top = max((p for p in products if p.currency == cur), key=lambda p: (p.revenue, p.sku))
        notes.append(
            Note(
                kind="fact",
                text=f"Top product ({cur}): {top.name} ({top.sku}), "
                f"{_plural(top.units, 'unit')}, {cur} {top.revenue}.",
            )
        )
    for p in products:
        if p.margin_rate is not None and p.margin_rate < LOW_MARGIN:
            notes.append(
                Note(
                    kind="hypothesis",
                    text=f"{p.name} ({p.sku}): estimated gross margin {_pct(p.margin_rate)} "
                    "before fees is low: check its supplier price or selling price.",
                )
            )
    unknown = [p for p in products if p.gross_margin is None]
    if unknown:
        notes.append(
            Note(
                kind="fact",
                text=f"The margin of {_plural(len(unknown), 'sold product')} is unknown: "
                "see the products table for why.",
            )
        )
    return notes


# --- loading from the database --------------------------------------------------------


def _order_facts(db: Session, since: datetime) -> list[OrderFact]:
    rows = db.scalars(
        select(StoreOrder)
        .where(StoreOrder.ordered_at >= since)
        .options(selectinload(StoreOrder.items))
    )
    return [
        OrderFact(
            status=r.status,
            currency=r.currency,
            total=r.total,
            country=r.country,
            ordered_at=r.ordered_at,
            items=tuple(ItemFact(i.sku, i.name, i.quantity, i.line_total) for i in r.items),
            paid=r.paid_at is not None,
        )
        for r in rows
    ]


def _cost_facts(db: Session, skus: set[str]) -> dict[str, CostFact]:
    """Landed cost per SKU from the latest validation of the product listed under it."""
    costs: dict[str, CostFact] = {}
    if not skus:
        return costs
    listings = db.scalars(select(Listing).where(Listing.sku.in_(skus)))
    for listing in listings:
        validation = db.scalars(
            select(ProductValidation)
            .where(ProductValidation.product_id == listing.product_id)
            .order_by(ProductValidation.created_at.desc(), ProductValidation.id.desc())
        ).first()
        if validation is None:
            continue
        results, inputs = validation.results or {}, validation.inputs or {}
        landed, tax = results.get("landed_cost"), inputs.get("tax_rate")
        currency = inputs.get("store_currency")
        if not currency:
            continue
        costs[listing.sku] = CostFact(
            landed_cost=Decimal(str(landed)) if landed is not None else None,
            currency=str(currency),
            validated_at=validation.created_at,
            price_includes_tax=bool(inputs.get("price_includes_tax")),
            tax_rate=Decimal(str(tax)) if tax is not None else None,
        )
    return costs


def build_summary(db: Session, *, now: datetime, days: int) -> Summary:
    orders = _order_facts(db, now - timedelta(days=2 * days))
    skus = {i.sku for o in orders for i in o.items}
    return summarize(orders, _cost_facts(db, skus), end=now, days=days)


def marketing_activity(db: Session) -> dict[str, dict[str, int]]:
    """Marketing drafts per channel and review status (no ad platform is connected)."""
    rows = db.execute(
        select(MarketingDraft.channel, MarketingDraft.status, func.count()).group_by(
            MarketingDraft.channel, MarketingDraft.status
        )
    ).all()
    out: dict[str, dict[str, int]] = defaultdict(dict)
    for channel, status, count in rows:
        out[channel][status] = int(count)
    return dict(out)


def last_synced(db: Session) -> datetime | None:
    return db.scalar(select(func.max(StoreSyncState.last_synced_at)))
