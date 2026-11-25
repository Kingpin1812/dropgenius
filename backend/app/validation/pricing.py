"""Deterministic product economics (`pricing-v1`). Decimal only; no AI, no I/O.

Symbols: P selling price as entered, t tax rate, G what the customer pays, N net revenue.
  price includes tax: G = P,          N = P / (1 + t)
  price excludes tax: G = P x (1+t),  N = P
  landed L  = unit cost + shipping + unit cost x duty + packaging + fulfilment
  payment   = G x payment% + payment fixed      (gateways charge on what is paid)
  store fee = G x store%
  returns R = N x return%                        (expected refunds)
  gross margin       = N - L                     (rate: / N)
  contribution (CB)  = N - L - payment - store fee - R      (before advertising)
  contribution (CM)  = CB - ads per order                    (rate: / N)
  break-even ROAS    = G / CB                    (only when CB > 0)
  break-even price   = (L + payment fixed + ads) / k, k = n(1 - return%) - g(payment% + store%)
                       with n = N/P and g = G/P; only when k > 0; rounded UP to the cent

Rounding: everything is computed at full precision; each result is rounded once at the
end (money 0.01 half-up, rates 0.0001 half-up, ROAS 0.01 half-up, break-even price UP).
An unknown input makes every result that needs it unknown (None) and is listed in
`missing` — nothing is ever filled in.
"""

from dataclasses import dataclass, field, fields
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal, localcontext

PRICING_VERSION = "pricing-v1"

CENT = Decimal("0.01")
RATE = Decimal("0.0001")
ONE = Decimal(1)

FORMULAS = {
    "gross_price": "What the customer pays: P if the price includes tax, else P x (1 + tax)",
    "net_price": "Net revenue: P / (1 + tax) if the price includes tax, else P",
    "landed_cost": "Unit cost + shipping + unit cost x duty + packaging + fulfilment",
    "payment_fee": "Customer payment x payment fee % + fixed payment fee",
    "store_fee": "Customer payment x store fee %",
    "returns_allowance": "Net revenue x return rate",
    "gross_margin": "Net revenue - landed cost",
    "gross_margin_rate": "Gross margin / net revenue",
    "contribution_before_ads": "Net revenue - landed cost - payment fee - store fee - returns",
    "contribution": "Contribution before ads - advertising per order",
    "contribution_rate": "Contribution / net revenue",
    "break_even_roas": "Customer payment / contribution before ads",
    "break_even_price": "Lowest price where contribution is not negative (rounded up)",
}


@dataclass(frozen=True)
class PricingInputs:
    selling_price: Decimal | None
    price_includes_tax: bool
    tax_rate: Decimal | None
    unit_cost: Decimal | None
    shipping_cost: Decimal | None
    duty_rate: Decimal | None
    packaging_cost: Decimal | None
    fulfillment_cost: Decimal | None
    payment_fee_rate: Decimal | None
    payment_fee_fixed: Decimal | None
    store_fee_rate: Decimal | None
    return_rate: Decimal | None
    ad_cost_per_order: Decimal | None


@dataclass(frozen=True)
class PricingResult:
    gross_price: Decimal | None
    net_price: Decimal | None
    landed_cost: Decimal | None
    payment_fee: Decimal | None
    store_fee: Decimal | None
    returns_allowance: Decimal | None
    gross_margin: Decimal | None
    gross_margin_rate: Decimal | None
    contribution_before_ads: Decimal | None
    contribution: Decimal | None
    contribution_rate: Decimal | None
    break_even_roas: Decimal | None
    break_even_price: Decimal | None
    missing: list[str]
    # Every input is known, but no price can break even (k <= 0) or contribution before
    # ads is not positive: shown as "Not reachable", never as "Unknown".
    unreachable: list[str] = field(default_factory=list)
    formulas: dict[str, str] = field(default_factory=lambda: dict(FORMULAS))
    version: str = PRICING_VERSION


def _known(*values: Decimal | None) -> bool:
    return all(v is not None for v in values)


def _money(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    rounded = value.quantize(CENT, rounding=ROUND_HALF_UP)
    return rounded if rounded != 0 else abs(rounded)  # never show "-0.00"


def _rate(value: Decimal | None) -> Decimal | None:
    return None if value is None else value.quantize(RATE, rounding=ROUND_HALF_UP)


def calculate(i: PricingInputs) -> PricingResult:
    """Pure: the same inputs always give the same result."""
    missing = [
        f.name
        for f in fields(PricingInputs)
        if f.name != "price_includes_tax" and getattr(i, f.name) is None
    ]
    with localcontext() as ctx:
        ctx.prec = 28
        t = i.tax_rate
        p = i.selling_price
        # n = N / P and g = G / P, from the tax treatment.
        n: Decimal | None
        g: Decimal | None
        if i.price_includes_tax:
            n = ONE / (ONE + t) if t is not None else None
            g = ONE
        else:
            n = ONE
            g = ONE + t if t is not None else None
        net = p * n if p is not None and n is not None else None
        gross = p * g if p is not None and g is not None else None

        landed = None
        if _known(i.unit_cost, i.shipping_cost, i.duty_rate, i.packaging_cost, i.fulfillment_cost):
            assert i.unit_cost is not None and i.duty_rate is not None  # noqa: S101 - narrowed above
            landed = (
                i.unit_cost
                + (i.shipping_cost or 0)
                + i.unit_cost * i.duty_rate
                + (i.packaging_cost or 0)
                + (i.fulfillment_cost or 0)
            )

        payment = (
            gross * i.payment_fee_rate + i.payment_fee_fixed
            if gross is not None
            and i.payment_fee_rate is not None
            and i.payment_fee_fixed is not None
            else None
        )
        store = (
            gross * i.store_fee_rate if gross is not None and i.store_fee_rate is not None else None
        )
        returns = net * i.return_rate if net is not None and i.return_rate is not None else None

        gm = net - landed if net is not None and landed is not None else None
        gm_rate = gm / net if gm is not None and net else None
        cb = (
            net - landed - payment - store - returns  # type: ignore[operator]
            if _known(net, landed, payment, store, returns)
            else None
        )
        cm = (
            cb - i.ad_cost_per_order if cb is not None and i.ad_cost_per_order is not None else None
        )
        cm_rate = cm / net if cm is not None and net else None
        roas = gross / cb if gross is not None and cb is not None and cb > 0 else None
        unreachable: list[str] = []

        break_even = None
        if _known(
            n,
            g,
            i.return_rate,
            i.payment_fee_rate,
            i.store_fee_rate,
            landed,
            i.payment_fee_fixed,
            i.ad_cost_per_order,
        ):
            k = n * (ONE - i.return_rate) - g * (i.payment_fee_rate + i.store_fee_rate)  # type: ignore[operator]
            if k > 0:
                raw = (landed + i.payment_fee_fixed + i.ad_cost_per_order) / k  # type: ignore[operator]
                break_even = raw.quantize(CENT, rounding=ROUND_CEILING)
            else:
                unreachable.append("break_even_price")
        if gross is not None and cb is not None and cb <= 0:
            unreachable.append("break_even_roas")

        return PricingResult(
            gross_price=_money(gross),
            net_price=_money(net),
            landed_cost=_money(landed),
            payment_fee=_money(payment),
            store_fee=_money(store),
            returns_allowance=_money(returns),
            gross_margin=_money(gm),
            gross_margin_rate=_rate(gm_rate),
            contribution_before_ads=_money(cb),
            contribution=_money(cm),
            contribution_rate=_rate(cm_rate),
            break_even_roas=_money(roas),
            break_even_price=break_even,
            missing=missing,
            unreachable=unreachable,
        )


def not_calculated() -> PricingResult:
    """Every result unknown, nothing missing: used when the offer's currency differs from
    the store's, because mixing currencies would give meaningless numbers."""
    return PricingResult(
        gross_price=None,
        net_price=None,
        landed_cost=None,
        payment_fee=None,
        store_fee=None,
        returns_allowance=None,
        gross_margin=None,
        gross_margin_rate=None,
        contribution_before_ads=None,
        contribution=None,
        contribution_rate=None,
        break_even_roas=None,
        break_even_price=None,
        missing=[],
    )
