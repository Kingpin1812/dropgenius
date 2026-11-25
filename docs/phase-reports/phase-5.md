# Phase 5 Report — Product Validation (costs and margin)

Date: 2026-11-25 · Branch: `phase-5-product-validation` · Plan: `docs/superpowers/plans/2026-11-24-phase-5-product-validation.md` · Spec: `PRD.md` Journey C, FR-04, §15 Phase 5; `FREE_APIS_AND_AGENT_TOOLS.md` §3.3

## What was implemented

- **A deterministic calculator (`pricing-v1`).** It uses exact decimal arithmetic and no AI. It works out:
  - customer payment and net revenue;
  - landed cost;
  - payment and store fees;
  - returns allowance;
  - gross margin;
  - contribution before and after ads;
  - break-even price (rounded up);
  - break-even ROAS.

  Every result carries its formula. An unknown input makes every value that needs it "Unknown"; nothing is filled in.
- **Risk rules (`risk-rules-v1`)** give a recommendation with fixed-text reasons:
  - **rejected** if the product loses money on every order;
  - **needs review** for any unknown input, a different currency, a margin below target, an unverified supplier, or an expired, undated or more-than-30-day-old quote;
  - otherwise **approved**.
- **Pricing settings** are saved in versions; old versions are kept. Only admins can change them.
- **Validation of a product** uses its preferred offer and the latest settings and stores a **frozen snapshot** of every input and result. The product's status becomes the recommendation.
- **Admin override** of that status requires a reason and is audited.
- **Dashboard:**
  - **Pricing** page: percentages are converted exactly, so 5.25% becomes 0.0525, never via floating-point maths.
  - **Costs and margin** panel on each product: the calculation table with formulas, the reasons, earlier calculations, and **Override decision** for admins.

**PRD Phase 5 exit criterion: "Pricing and margin results match deterministic test fixtures."** ✅ Met. Both fixtures (prices with and without tax) were worked out by hand before the code existed. The code, the API and the live dashboard all match them to the cent. **MVP criterion 4** ("deterministic calculations and exposes assumptions") ✅ met.

## Live verification (2026-11-25, this laptop)

The real backend (port 8010) was run with the built dashboard (port 3000), as admin and operator. **17/17 pass:**

| Check | Result |
|---|---|
| Admin saves settings through the dashboard | ✅ (an operator trying the same gets **403**) |
| Validation at 999.00 (fixture A) | ✅ landed **370.00**, contribution **251.31** (29.68%), break-even **674.77**, ROAS **2.49**, **approved** |
| Settings changed (tax 18% → 5%) | ✅ the old validation is unchanged; a new one gives **350.89** (checked by hand: 999 ÷ 1.05 = 951.43 − 370 − 22.98 − 9.99 − 47.57 − 150) |
| Override | ✅ operator gets **403**; admin sets **rejected** with a reason; audit row present |
| Pricing and product pages | ✅ render |

## Found and fixed during the work

- **The plan's fees were understated** when prices exclude tax. Gateways charge on what the customer pays, so fees now use that amount.
- **The plan's placeholder break-even price (630.46) was wrong.** Worked by hand it is **674.77**, verified one cent either side.
- **"-0.00"** is shown as 0.00.
- **"Newest settings" could be ambiguous** inside one transaction (the same kind of flaky test seen in Phase 4). Saves now record the wall-clock time.
- **The settings page could not tell "still loading" from "nothing saved yet"** (found while drafting it). Fixed.

## Final review (fresh reviewer, whole branch)

0 critical, 3 important, 7 minor. The reviewer re-derived both fixtures independently, using 40-digit arithmetic, and got the same numbers. It also confirmed there is no floating-point maths on the money path and that the snapshots and auditing are sound.

**Fixed, each with a test that failed first:**
- **"Not reachable" showed as "Unknown".** For example, with 100% returns no price can break even, yet the page said "Unknown", which suggested a missing setting. It now says **"Not reachable"**.
- **The page showed a stale, contradictory status after Calculate or Override.** It now reloads the product. The result card is labelled **"Recommendation"**, and the override dialog starts from the real status.
- **An operator's Calculate silently replaced an admin's override.** The plan allowed it; now **the admin decision stands**. The calculation is still saved, and the page says "An admin decision (…) stands". An admin's own Calculate replaces it. Migration **0006** adds this flag.

**Deferred minors** (listed in `memory.md`):
- A sub-cent loss rounds to 0.00 and can be approved when the target margin is 0.
- A 0.1% display rounding difference.
- An offer with no currency gives a vague message.
- A loss before advertising is not called out.
- Supplier names on old results update live.
- A failed history load is silent.
- A "-0.0000" rate.

## Tests

| Suite | Result |
|---|---|
| Backend (`pytest`) | all passing, including 11 pricing fixtures, 9 risk rules and 29 validation API tests |
| Dashboard (`vitest`) | **166 passed**. Lint, type check and build are clean |

## Files

- **Created:**
  - Backend: `app/validation/{__init__,pricing,risk}.py`, `app/models/validation.py`, `migrations/versions/0005_product_validation.py`, `app/schemas/validation.py`, `app/services/validation.py`, `app/api/v1/validation.py`.
  - Backend tests: `tests/unit/{test_pricing,test_risk_rules}.py`, `tests/integration/test_validation_api.py`.
  - Dashboard: `frontend/lib/percent.ts`, `frontend/components/validation/*`, `frontend/app/(app)/settings/pricing/page.tsx`.
- **Edited:**
  - Models and routers registration.
  - The gateway (PUT, only for pricing settings) and its allowlist.
  - API client, types, status labels and colours.
  - Product page and nav.
  - `README.md` (new §10; later sections renumbered), `docs/architecture.md` (decisions 47–51), `docs/threat-model.md` (T30, T31), `memory.md`.
- **Deleted:** none.

## How to use it

README §10.
1. **Once after pulling:** run `alembic upgrade head` in `backend` (migrations 0005 and 0006). The development database is already done.
2. An admin opens **Pricing** and saves the settings.
3. On a product with a preferred offer, open **Costs and margin**, enter a price and press **Calculate**.

## Keys and accounts

**None needed.**

## Known limitations

- One store-wide set of settings and one currency; no per-product settings yet.
- No competitor-price comparison yet (PRD tool `compare_competitor_prices`). It needs a sourced price feed.
- No automatic re-validation when an offer or the settings change; press **Calculate** again.

## Security and cost

- Nothing is published or bought. "Approved" is a status in your database.
- No AI touches any number.
- Settings changes and overrides are admin-only and audited.

## Next phase (not started)

**Phase 6: LangGraph workflows and approvals.** This connects research → supplier → validation into one supervised workflow, with real human-approval steps before any outside action.
