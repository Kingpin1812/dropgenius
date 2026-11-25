"""pricing-v1 against fixtures worked out by hand (the tests own these numbers).

Shared inputs: unit cost 250.00, shipping 60.00, duty 10% (25.00), packaging 15.00,
fulfilment 20.00 -> landed L = 370.00. Payment 2% + 3.00, store 1%, returns 5%,
ads 150.00 per order, tax 18%, selling price P = 999.00.

A) Price INCLUDES tax: customer pays G = P = 999.00; net N = 999 / 1.18 = 846.6101694…
   payment = 999 x 2% + 3 = 22.98; store = 9.99; returns R = N x 5% = 42.3305…
   GM = N - L = 476.61 (56.30%); CB = N - L - 22.98 - 9.99 - R = 401.3096…
   CM = CB - 150 = 251.31 (29.68%); ROAS = G / CB = 2.49
   break-even: k = (1/1.18)(1 - 0.05) - 0.03 = 0.7750847…; (370 + 3 + 150) / k = 674.765…
   -> 674.77 (checked: at 674.76 CM = -0.004, at 674.77 CM = +0.005)

B) Price EXCLUDES tax: N = P = 999.00; customer pays G = 999 x 1.18 = 1178.82
   payment = 1178.82 x 2% + 3 = 26.5764; store = 11.7882; R = 49.95
   GM = 629.00 (62.96%); CB = 999 - 370 - 26.5764 - 11.7882 - 49.95 = 540.6854
   CM = 390.69 (39.11%); ROAS = 1178.82 / 540.6854 = 2.18
   break-even: k = 0.95 - 1.18 x 0.03 = 0.9146; 523 / 0.9146 = 571.834… -> 571.84
   (checked: at 571.83 CM = -0.004, at 571.84 CM = +0.005)
"""

from dataclasses import fields, replace
from decimal import Decimal

from app.validation.pricing import PRICING_VERSION, PricingInputs, PricingResult, calculate

D = Decimal

BASE = PricingInputs(
    selling_price=D("999.00"),
    price_includes_tax=True,
    tax_rate=D("0.18"),
    unit_cost=D("250.00"),
    shipping_cost=D("60.00"),
    duty_rate=D("0.10"),
    packaging_cost=D("15.00"),
    fulfillment_cost=D("20.00"),
    payment_fee_rate=D("0.02"),
    payment_fee_fixed=D("3.00"),
    store_fee_rate=D("0.01"),
    return_rate=D("0.05"),
    ad_cost_per_order=D("150.00"),
)


def test_version_is_pinned() -> None:
    assert PRICING_VERSION == "pricing-v1"


def test_fixture_price_includes_tax() -> None:
    r = calculate(BASE)
    assert r.missing == []
    assert (r.gross_price, r.net_price, r.landed_cost) == (D("999.00"), D("846.61"), D("370.00"))
    assert (r.payment_fee, r.store_fee, r.returns_allowance) == (D("22.98"), D("9.99"), D("42.33"))
    assert (r.gross_margin, r.gross_margin_rate) == (D("476.61"), D("0.5630"))
    assert r.contribution_before_ads == D("401.31")
    assert (r.contribution, r.contribution_rate) == (D("251.31"), D("0.2968"))
    assert r.break_even_roas == D("2.49")
    assert r.break_even_price == D("674.77")


def test_fixture_price_excludes_tax() -> None:
    r = calculate(replace(BASE, price_includes_tax=False))
    assert (r.gross_price, r.net_price, r.landed_cost) == (D("1178.82"), D("999.00"), D("370.00"))
    assert (r.payment_fee, r.store_fee, r.returns_allowance) == (D("26.58"), D("11.79"), D("49.95"))
    assert (r.gross_margin, r.gross_margin_rate) == (D("629.00"), D("0.6296"))
    assert r.contribution_before_ads == D("540.69")
    assert (r.contribution, r.contribution_rate) == (D("390.69"), D("0.3911"))
    assert r.break_even_roas == D("2.18")
    assert r.break_even_price == D("571.84")


def test_break_even_price_really_breaks_even() -> None:
    # Around the break-even price: profit above it, loss below it.
    # (Exact: +0.0049 at 674.77 and -0.0038 at 674.76; both show as 0.00 in cents.)
    at = calculate(replace(BASE, selling_price=D("674.77")))
    below = calculate(replace(BASE, selling_price=D("674.76")))
    assert at.contribution == below.contribution == D("0.00")
    assert str(below.contribution) == "0.00"  # never "-0.00"
    one_more = calculate(replace(BASE, selling_price=D("675.77")))
    one_less = calculate(replace(BASE, selling_price=D("673.77")))
    assert one_more.contribution is not None and one_less.contribution is not None
    assert one_more.contribution > 0 > one_less.contribution


def test_unknown_duty_and_tax_are_missing_and_dependent_values_null() -> None:
    r = calculate(replace(BASE, duty_rate=None, tax_rate=None))
    assert r.missing == ["tax_rate", "duty_rate"]
    assert r.landed_cost is None and r.net_price is None
    assert r.gross_margin is None and r.contribution is None and r.break_even_price is None


def test_unknown_return_rate_keeps_gross_margin_only() -> None:
    r = calculate(replace(BASE, return_rate=None))
    assert r.missing == ["return_rate"]
    assert r.gross_margin == D("476.61")
    assert r.contribution_before_ads is None and r.contribution is None
    assert r.break_even_roas is None and r.break_even_price is None


def test_unknown_ad_allowance_keeps_cb_and_roas() -> None:
    r = calculate(replace(BASE, ad_cost_per_order=None))
    assert r.missing == ["ad_cost_per_order"]
    assert r.contribution_before_ads == D("401.31")
    assert r.break_even_roas == D("2.49")
    assert r.contribution is None and r.break_even_price is None


def test_break_even_not_reachable_when_fees_eat_everything() -> None:
    r = calculate(replace(BASE, return_rate=D("1.00")))
    assert r.break_even_price is None
    assert r.break_even_roas is None  # contribution before ads is negative
    assert r.contribution is not None and r.contribution < 0


def test_contribution_exactly_zero_is_zero() -> None:
    # No tax, no fees, no returns, no ads: price equal to landed cost leaves exactly 0.
    zero = replace(
        BASE,
        price_includes_tax=True,
        tax_rate=D("0"),
        selling_price=D("370.00"),
        payment_fee_rate=D("0"),
        payment_fee_fixed=D("0"),
        store_fee_rate=D("0"),
        return_rate=D("0"),
        ad_cost_per_order=D("0"),
    )
    r = calculate(zero)
    assert r.contribution == D("0.00")
    assert r.break_even_price == D("370.00")


def test_extreme_prices_do_not_crash() -> None:
    tiny = calculate(replace(BASE, selling_price=D("0.01")))
    huge = calculate(replace(BASE, selling_price=D("9999999.99")))
    assert tiny.contribution is not None and tiny.contribution < 0
    assert huge.contribution is not None and huge.contribution > 0
    assert huge.break_even_price == D("674.77")  # does not depend on the price


def test_no_float_anywhere() -> None:
    r = calculate(BASE)
    for f in fields(PricingResult):
        value = getattr(r, f.name)
        if f.name not in ("missing", "unreachable", "formulas", "version"):
            assert value is None or isinstance(value, Decimal), f.name
    assert set(r.formulas) >= {"landed_cost", "contribution", "break_even_price", "break_even_roas"}


def test_unreachable_break_even_is_marked_not_unknown() -> None:
    # Review I-1: with every input known, "no price breaks even" must not look like a
    # missing input ("Unknown"); it is reported as unreachable.
    r = calculate(replace(BASE, return_rate=D("1.00")))
    assert r.missing == []
    assert r.unreachable == ["break_even_price", "break_even_roas"]
    assert calculate(BASE).unreachable == []
    # Unknown inputs are "missing", never "unreachable".
    assert calculate(replace(BASE, return_rate=None)).unreachable == []
