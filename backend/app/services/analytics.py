"""Sales reports from the synced store orders (Phase 11a). Deterministic: Decimal money,
UTC periods, no AI. Every number traces back to order rows or a saved validation.

- Revenue = totals of `paid` and `shipped` orders placed in the period, per currency (never
  mixed). `pending` orders are not revenue; `cancelled` ones are counted separately.
- Estimated gross margin (before fees) = item revenue - units x `landed_cost` of the
  product's latest validation in the same currency. No such validation: "unknown", never 0.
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


@dataclass(frozen=True)
class CostFact:
    landed_cost: Decimal
    currency: str
    validated_at: datetime


class CurrencySummary(BaseModel):
    currency: str
    paid_orders: int
    revenue: Decimal
    average_order_value: Decimal | None
    units: int
    cancelled: int
    cancel_rate: Decimal | None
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
    landed_cost: Decimal | None
    cost_from: datetime | None
    gross_margin: Decimal | None
    margin_rate: Decimal | None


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
    return f"{(rate * 100).quantize(Decimal('0.1'))}%"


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
        cancelled = sum(1 for o in here if o.status == "cancelled")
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
        known = cost is not None and cost.currency == cur
        margin = _money(revenue - units * cost.landed_cost) if known and cost else None
        products.append(
            ProductSummary(
                sku=sku,
                name=items[0].name,
                currency=cur,
                units=units,
                revenue=revenue,
                landed_cost=cost.landed_cost if known and cost else None,
                cost_from=cost.validated_at if known and cost else None,
                gross_margin=margin,
                margin_rate=_rate(margin, revenue) if margin is not None else None,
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
                text=f"{c.paid_orders} paid orders, revenue {c.currency} {c.revenue} "
                f"in the last {days} days.",
            )
        )
        if c.revenue_change_pct is not None:
            way = "up" if c.revenue_change_pct >= 0 else "down"
            notes.append(
                Note(
                    kind="fact",
                    text=f"Revenue ({c.currency}) is {way} "
                    f"{abs(c.revenue_change_pct).quantize(Decimal('0.1'))}% "
                    f"compared with the previous {days} days.",
                )
            )
        if c.cancel_rate is not None and c.cancel_rate > HIGH_CANCEL:
            notes.append(
                Note(
                    kind="hypothesis",
                    text=f"{_pct(c.cancel_rate)} of orders ({c.currency}) were cancelled: "
                    "check delivery times, stock and the product description.",
                )
            )
    if products:
        top = max(products, key=lambda p: (p.revenue, p.sku))
        notes.append(
            Note(
                kind="fact",
                text=f"Top product: {top.name} ({top.sku}), {top.units} units, "
                f"{top.currency} {top.revenue}.",
            )
        )
    for p in products:
        if p.margin_rate is not None and p.margin_rate < LOW_MARGIN:
            notes.append(
                Note(
                    kind="hypothesis",
                    text=f"{p.name}: estimated gross margin {_pct(p.margin_rate)} before fees "
                    "is low: check its supplier price or selling price.",
                )
            )
    unknown = [p for p in products if p.gross_margin is None]
    if unknown:
        notes.append(
            Note(
                kind="fact",
                text=f"{len(unknown)} sold product(s) have no validation in this currency, "
                "so their margin is unknown.",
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
        landed = (validation.results or {}).get("landed_cost")
        currency = (validation.inputs or {}).get("store_currency")
        if landed is None or not currency:
            continue
        costs[listing.sku] = CostFact(Decimal(str(landed)), str(currency), validation.created_at)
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
