# Phase 5 — Product Validation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** For a product with a preferred supplier offer, the operator enters a selling price. A deterministic calculator (`pricing-v1`) works out:
- landed cost;
- gross margin;
- contribution margin;
- break-even price;
- break-even ROAS.

It uses the preferred offer and versioned store assumptions, and shows every formula, input source and missing input. Risk rules (`risk-rules-v1`) then recommend `approved`, `needs_review` or `rejected` with reasons, and an admin can override with a recorded reason. This meets the PRD Phase 5 exit criterion: "Pricing and margin results match deterministic test fixtures."

**Architecture:**
- **Calculator and risk rules:** pure functions in `app/validation/` (Decimal only, explicit rounding).
- **Assumptions:** an append-only versioned table (`pricing_assumptions`); the latest row is current. Each validation stores which assumptions version and which offer it used, plus a snapshot of every input and result as strings. Old results stay explainable after settings change.
- **Status:** the validation sets the product's status to the recommendation. An admin override changes it again, with a reason, audited.
- **AI:** none in the money path.
- **Dashboard:** a pricing-settings page and a validation panel on the product page.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic (migration `0005`), Pydantic v2 `Decimal`, Next.js 16 (as before). No new dependencies.

**Spec:**
- `PRD.md`: Journey C, FR-04, §15 Phase 5, MVP criterion 4.
- `FREE_APIS_AND_AGENT_TOOLS.md` §3.3: tools `calculate_landed_cost`, `calculate_contribution_margin`, `calculate_break_even_price`, `calculate_break_even_roas`, `validate_cost_inputs`. Rules:
  - Decimal money;
  - explicit currency and rounding;
  - show assumptions and missing costs;
  - no LLM maths;
  - **require review when tax, import duty, return rate or shipping costs are unknown**.
- `CLAUDE.md` §3 (deterministic arithmetic), §7, §10.

## Global Constraints

- **Money and ratios:** `Decimal` everywhere.
  - Money: `Numeric(12,2)`, rounded `ROUND_HALF_UP` to 0.01 at each displayed result.
  - Rates: `Numeric(6,4)`; percentages are shown as rates × 100 with 1 decimal.
  - Break-even price rounds **up** (`ROUND_CEILING`) to 0.01, so the shown price really breaks even.
  - No `float` in the backend money path. The frontend formats only.
- **Formulas (`pricing-v1`).**

  Symbols:
  - P = selling price as the customer pays; t = tax rate; N = net price (P ÷ (1+t) when the price includes tax, else P).
  - C = unit cost; S = shipping; d = duty rate; K = packaging; F = fulfilment.
  - pay% / pay fixed = payment fee rate / fixed amount; store% = store fee rate; r = return rate; A = advertising allowance per order.

  Values:
  - landed L = C + S + C×d + K + F
  - payment fee = P×pay% + pay fixed
  - store fee = P×store%
  - returns allowance R = N×r
  - gross margin = N − L; gross margin % = (N − L) ÷ N
  - contribution before ads CB = N − L − payment fee − store fee − R
  - contribution CM = CB − A; contribution % = CM ÷ N
  - break-even ROAS = P ÷ CB (only when CB > 0; otherwise "not reachable")
  - break-even price = (L + pay fixed + A) ÷ k, where k = (1 ÷ (1+t if the price includes tax, else 1)) × (1 − r) − pay% − store%. Only when k > 0; otherwise "not reachable".
- **Unknown inputs.** An unknown tax rate, duty rate, return rate, shipping cost or unit cost means:
  - the values that need it are `null`;
  - the input is listed as missing;
  - the recommendation is at best `needs_review`.

  An unknown advertising allowance gives CM = null, while CB and break-even ROAS still compute. Packaging, fulfilment and fees are required settings (0 is allowed and explicit).
- **Currency:** the offer currency must equal the assumptions currency. Otherwise there is no calculation, a risk "Offer is in USD, your store sells in INR; no conversion", and `needs_review`.
- **Recommendation rules (`risk-rules-v1`), first match wins:**
  1. No preferred offer → error 409 "Mark a preferred supplier offer first" (no validation stored).
  2. Any required input missing, or a currency mismatch → `needs_review`.
  3. CM < 0 → `rejected` ("Loses money on every order").
  4. CM% < target margin → `needs_review`.
  5. Supplier `unverified` → `needs_review`.
  6. Quote older than 30 days or expired → `needs_review`.
  7. Otherwise → `approved`.

  Every triggered rule adds a fixed-text reason, even when an earlier rule already decided the outcome.
- **Roles:**
  - Admin edits assumptions; operators and viewers read them.
  - Admin and operator run validations.
  - Only admin overrides (a 5–500 character reason, audited `product.decision_overridden`).
- **No AI** reads or writes any financial value in this phase.

## Review Focus

1. **Price includes tax vs excludes tax.** The same inputs give different N and break-even values; fixtures cover both. → Task 1.
2. **Zero, tiny and huge values:** 100% return rate, fees summing over 100% (k ≤ 0 means break-even "not reachable", never a negative or infinite price), price 0.01, price 9,999,999.99. → Task 1.
3. **Settings changed after a validation:** the old validation still shows the old assumptions (snapshot), and a new validation uses the new ones. → Task 4.
4. **The offer changes after validation** (a new preferred offer): the stored result keeps the offer ID and input snapshot; the UI says which offer it used. → Task 4.
5. **Rounding at boundaries:** CM exactly 0 is not "rejected" (rule is CM < 0); CM% exactly equal to the target passes. → Tasks 1–2.

---

### Task 1: Deterministic calculator (`pricing-v1`)

**Files:** Create `backend/app/validation/__init__.py`, `backend/app/validation/pricing.py`. Test: `backend/tests/unit/test_pricing.py`.

**Interfaces:**
- Produces: `PRICING_VERSION = "pricing-v1"`.
- Produces: frozen dataclasses.
  - `PricingInputs` with fields `selling_price, price_includes_tax, tax_rate, unit_cost, shipping_cost, duty_rate, packaging_cost, fulfillment_cost, payment_fee_rate, payment_fee_fixed, store_fee_rate, return_rate, ad_cost_per_order`. All are `Decimal | None` except the bool.
  - `PricingResult` with fields `net_price, landed_cost, payment_fee, store_fee, returns_allowance, gross_margin, gross_margin_rate, contribution_before_ads, contribution, contribution_rate, break_even_price, break_even_roas` (`Decimal | None`), `missing: list[str]` (input names in field order), `formulas: dict[str, str]` (fixed text per result).
- Produces: `calculate(inputs: PricingInputs) -> PricingResult`.

- [ ] **Step 1: Write the failing tests.** Golden fixtures are worked by hand in the test docstrings.
  - `test_fixture_price_includes_tax`:
    - Inputs: P=999.00 incl. 18% tax, C=250.00, S=60.00, d=0.10, K=15.00, F=20.00, pay=2%+3.00, store=1%, r=5%, A=150.00.
    - Expected: N=846.61, L=370.00, payment fee 22.98, store fee 9.99, R=42.33, GM=476.61, GM%=0.5630, CB=401.31, CM=251.31, CM%=0.2968, BE price 630.46, BE ROAS 2.49.
  - `test_fixture_price_excludes_tax` (same inputs, `price_includes_tax=False`; expected values worked by hand).
  - `test_unknown_duty_and_tax_are_missing_and_dependent_values_null`
  - `test_unknown_ad_allowance_keeps_cb_and_roas`
  - `test_break_even_not_reachable_when_fees_eat_everything` (r=1.00 gives `break_even_price is None`, never ≤ 0)
  - `test_contribution_exactly_zero_is_zero`
  - `test_extreme_prices_do_not_crash` (0.01 and 9999999.99)
  - `test_no_float_anywhere` (every result is a `Decimal` or `None`)

  **Hand-calculate each fixture before writing the code. The tests own the numbers.**
- [ ] **Step 2: Run** `pytest tests/unit/test_pricing.py`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** with `decimal.localcontext` at precision 28, rounding as in Global Constraints.
- [ ] **Step 4: Run and confirm all pass,** then `scripts\check.ps1`.
- [ ] **Step 5: Commit.** `feat(validation): deterministic pricing calculator (pricing-v1)`

### Task 2: Risk rules and recommendation (`risk-rules-v1`)

**Files:** Create `backend/app/validation/risk.py`. Test: `backend/tests/unit/test_risk_rules.py`.

**Interfaces:**
- Produces: `RISK_VERSION = "risk-rules-v1"`.
- Produces: `recommend(result: PricingResult, *, target_margin: Decimal, supplier_verification: str, quoted_at: datetime | None, expires_at: datetime | None, offer_currency: str | None, store_currency: str, now: datetime) -> Recommendation`, where `Recommendation = {status: Literal["approved","needs_review","rejected"], reasons: list[str]}`.

- [ ] **Step 1: Write the failing tests,** one per rule plus ordering:
  - `test_missing_inputs_need_review`
  - `test_currency_mismatch_needs_review`
  - `test_loss_is_rejected_even_if_also_unverified` (reasons list both)
  - `test_below_target_needs_review`
  - `test_cm_exactly_target_is_approved_when_all_good`
  - `test_unverified_supplier_needs_review`
  - `test_stale_or_expired_quote_needs_review`
  - `test_all_good_is_approved`
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run and confirm they pass,** then the full checks.
- [ ] **Step 5: Commit.** `feat(validation): risk rules and recommendation (risk-rules-v1)`

### Task 3: Assumptions and validation tables, assumptions API

**Files:**
- Create: `backend/app/models/validation.py` (`PricingAssumptions`, `ProductValidation`), `backend/migrations/versions/0005_product_validation.py`, `backend/app/schemas/validation.py`, `backend/app/services/validation.py`, `backend/app/api/v1/validation.py`.
- Test: `backend/tests/integration/test_validation_api.py`.

**Interfaces:**
- **`pricing_assumptions`** (append-only):
  - `currency` String(3);
  - `price_includes_tax` bool;
  - nullable rates `tax_rate`, `duty_rate`, `return_rate` (Numeric(6,4), CHECK 0–1);
  - required `payment_fee_rate`, `store_fee_rate` (0–1), `payment_fee_fixed`, `packaging_cost`, `fulfillment_cost` (Numeric(12,2) ≥ 0);
  - nullable `ad_cost_per_order`;
  - `target_margin` (0–1);
  - `created_by_id`, `created_at`.
- **`product_validations`:**
  - `product_id`, `offer_id`, `assumptions_id` (FKs);
  - `selling_price` Numeric(12,2);
  - `pricing_version`, `risk_version`;
  - `inputs` JSONB and `results` JSONB (money as strings), `missing` JSONB, `reasons` JSONB;
  - `recommendation` (CHECK in the 3 values);
  - `created_by_id`, `created_at`.
- **Routes:**
  - `GET /api/v1/pricing/assumptions`: the latest row, or 404 "No pricing settings yet". All roles.
  - `PUT /api/v1/pricing/assumptions`: admin only. Inserts a new row and audits `pricing.assumptions_changed`. Never updates the old row.

- [ ] **Step 1: Write the failing tests:**
  - `test_assumptions_404_before_first_save`
  - `test_admin_saves_new_version_old_kept`
  - `test_operator_cannot_change_assumptions`
  - `test_rates_outside_0_1_refused`
  - `test_migration_roundtrip_includes_0005`
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full checks.**
- [ ] **Step 5: Commit.** `feat(validation): versioned pricing assumptions`

### Task 4: Validate a product

**Files:** Modify `backend/app/services/validation.py`, `backend/app/api/v1/validation.py`. Test: additions to `test_validation_api.py`.

**Interfaces:**
- `POST /api/v1/products/{id}/validations {selling_price: Decimal}` (admin/operator) → 201 `ValidationOut`.
  - It uses the preferred offer (409 if none), the latest assumptions (409 "Save pricing settings first" if none), `calculate`, and `recommend` with `now=UTC`.
  - It stores the snapshot, sets `product.status = recommendation`, and audits `product.validated`.
- `GET /api/v1/products/{id}/validations`: newest first. All roles.
- `ValidationOut` holds:
  - every input and result as a string or null;
  - the formulas, missing inputs, reasons and recommendation;
  - `offer` (ID, supplier name, product match);
  - `assumptions_id`, `pricing_version`, `risk_version`, `created_at`.

- [ ] **Step 1: Write the failing tests:**
  - `test_validation_uses_preferred_offer_and_latest_assumptions`
  - `test_no_preferred_offer_409`
  - `test_no_assumptions_409`
  - `test_snapshot_survives_assumption_change` (Review Focus 3)
  - `test_snapshot_survives_new_preferred_offer` (Review Focus 4)
  - `test_product_status_follows_recommendation`
  - `test_validation_is_audited`
  - `test_viewer_cannot_validate`
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full checks.**
- [ ] **Step 5: Commit.** `feat(validation): validate a product against its preferred offer`

### Task 5: Admin override

**Files:** Modify the service and routes. Test: additions.

**Interfaces:** `POST /api/v1/products/{id}/decision {status, reason (5–500)}`, **admin only**. It sets `product.status` and audits `product.decision_overridden` with `{old, new, reason, validation_id}` (the latest validation, if any).

- [ ] **Step 1: Write the failing tests:**
  - `test_admin_override_with_reason_audited`
  - `test_operator_cannot_override_403`
  - `test_override_needs_reason_422`
- [ ] **Steps 2–5:** confirm they fail, implement, run the full checks, commit `feat(validation): admin override with reason`.

### Task 6: Dashboard — pricing settings page

**Files:**
- Create: `frontend/app/(app)/settings/pricing/page.tsx`, `frontend/components/validation/PricingSettings.tsx`.
- Modify: allowlist (GET/PUT `pricing/assumptions`; the proxy gains a `PUT` export limited to that path), nav ("Pricing"), types.
- Test: `frontend/components/validation/settings.test.tsx`, plus allowlist and proxy additions.

**Interfaces:**
- Admins get an editable form; others see it read-only.
- Rates are typed as percentages (18 means 0.18) and converted by **string arithmetic in a tested helper** `percentToRate("18") === "0.18"`, never float maths.
- An unknown rate is left blank and shown as "Unknown".
- Saving creates a new version and shows the "Saved as version from <time>" timestamp.

- [ ] **Steps 1–5 (TDD):**
  - `percentToRate`/`rateToPercent` cases (including "5.25" → "0.0525");
  - read-only for non-admins;
  - blank rate sent as null;
  - PUT allowed only for that path.

  Commit `feat(frontend): pricing settings page`.

### Task 7: Dashboard — validation panel and override

**Files:** Create `frontend/components/validation/ValidationPanel.tsx`, `frontend/components/validation/OverrideDialog.tsx`. Modify `ProductDetail.tsx`. Test: `frontend/components/validation/validation.test.tsx`.

**Interfaces:**
- The panel has a selling-price input and a **Calculate** button. On 409 it shows the backend message ("Mark a preferred supplier offer first" / "Save pricing settings first").
- The result card shows:
  - the recommendation badge and reasons;
  - a table with one row per result: value, formula, and the inputs used with their source ("preferred offer from Fan Factory", "pricing settings of <date>");
  - missing inputs listed as "Unknown — needed for …";
  - the history of earlier validations.
- Admins get **Override decision** (a dialog with a status and a required reason).

- [ ] **Steps 1–5 (TDD):**
  - `shows formulas and sources`
  - `unknown inputs say Unknown and needs review`
  - `409 message shown`
  - `override only for admins, reason required`
  - `one request on double click`

  Commit `feat(frontend): product validation panel with admin override`.

### Task 8: Docs, live check, report

- **README:** a new section "Validation (Phase 5)" covering settings, how to read each number, the formulas, and when it says needs review.
- **Architecture** decisions 47–51.
- **Threat model** T30 (LLM-altered financial inputs: none possible) and T31 (stale assumptions: the snapshot).
- **`docs/phase-reports/phase-5.md`.**
- **`memory.md`.**
- **Live check:**
  1. Admin saves settings.
  2. The operator validates a product whose preferred offer is in INR, and the numbers match the Task 1 fixture computed by hand.
  3. Change settings → the old validation is unchanged.
  4. Override as admin.
  5. Operator override attempt → 403.
- **Full checks**, then commit `docs: Phase 5 product validation report…`.
