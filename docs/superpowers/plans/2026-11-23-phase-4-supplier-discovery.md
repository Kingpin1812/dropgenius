# Phase 4 — Supplier Discovery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** For each shortlisted product, an operator can record supplier offers (by form or CSV import), find supplier leads on the web, compare offers side by side with an explainable, deterministic ranking that marks every missing field as unknown, mark a preferred offer, and (admin only) set a supplier's verification status with a reason. This meets the PRD Phase 4 exit criterion: "User can compare supplier offers without fabricated missing data."

**Architecture:**
- **Data:** a `supplier_offers` table (migration `0004`) links a product to a supplier. Money is stored as `Numeric` and handled as `Decimal`.
- **Comparison:** a pure, versioned service (`supplier-compare-v1`). It computes the landed cost only when both inputs are known and ranks offers only within the same currency. There is no currency conversion: no exchange rate is ever invented.
- **CSV import:** the API takes the file as text in JSON. `preview=true` returns parsed rows and errors without writing; a confirmed import is all-or-nothing.
- **Supplier leads:** found through the existing SearXNG connector. They are returned live and never stored as offers.
- **Verification:** admin-only, needs a reason, and is audited. No AI path can reach it.
- **Dashboard:** a product detail page, a suppliers page, and new routes in the proxy allowlist.

**Tech Stack:** FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 (`Decimal`), stdlib `csv`. Next.js 16 frontend as in Phase 3b. No new dependencies.

**Spec:**
- `PRD.md`: Journey B, FR-03, §12 "Supplier connectors", §15 Phase 4, MVP criterion 3.
- `FREE_APIS_AND_AGENT_TOOLS.md` §3.2 (Supplier Discovery Agent: tools, required fields, verification policy).
- `CLAUDE.md` §5.2, §7, §10 (Decimal money, UTC, audit), §15.

## Global Constraints

- **Never fabricate.**
  - Every optional offer field may be `null` = unknown, and the UI shows "Unknown".
  - No default prices, no estimated shipping, no currency conversion.
  - The comparison lists the missing fields for every offer.
- **Money:** `Numeric(12,2)` in the DB, `Decimal` in Python, strings in JSON. No `float` anywhere in the money path. The frontend only formats; it never calculates.
- **Currency:** ISO 4217, 3 uppercase letters. One currency per offer: the unit price and shipping cost share it. `currency` is required when `unit_price` or `shipping_cost` is set.
- **Verification:** values are `unverified` | `partially_verified` | `verified`.
  - Only `POST /suppliers/{id}/verification`, admin-only, can change it. It needs a `reason` of 5–500 characters.
  - The change is audited as `supplier.verification_changed` with the old status, the new status and the reason.
  - Offer, import and lead endpoints never set it. New suppliers are always `unverified`.
- **Roles:** viewers read. Admin and operator create offers, import, prefer and search leads. Only admin verifies.
- **CSV:**
  - UTF-8; a leading BOM is allowed. A header row is required. At most 200 data rows; the body is capped at 200 KiB on the proxy route.
  - Error messages name the row and field but **never echo cell values**.
  - Cells are stored as text, never evaluated.
- **No live supplier marketplace connector in this phase.** CJdropshipping/Alibaba need an account and API access the owner doesn't have yet. They are listed as optional keys at the end.
- **No AI in this phase's write path.** No model extracts or invents offers.
- The Phase 3b frontend rules carry over: text-only rendering, http(s)-only links, the token never in JS, and pinned dependencies (no new packages).

## Review Focus

1. **Offers in different currencies:** never ranked against each other, never converted. Each currency group is ranked on its own, and the UI says why. → Task 3 test `test_rank_only_within_a_currency`.
2. **CSV with hostile or odd content** (`=HYPERLINK(...)`, a 10k-character cell, BOM, Windows line endings, blank lines, a numeric with comma thousands `1,299.50`): stored as text or refused with a row/field error that does not echo the value. Nothing is half-imported. → Task 4 tests.
3. **Two operators marking different offers preferred at the same time:** exactly one preferred offer per product (DB partial unique index plus a row lock). → Task 5 test.
4. **SearXNG down or not running:** leads come back with an explicit `unavailable` status and an empty list. Never an error page; never fake leads. → Task 6 test.
5. **An offer whose supplier is later verified or unverified:** the comparison reads the supplier's current status every time. It is never cached on the offer. → Task 3 test `test_confidence_uses_current_supplier_status`.

---

### Task 1: Offer table, migration, schemas

**Files:**
- Create: `backend/app/models/offer.py`, `backend/migrations/versions/0004_supplier_offers.py`, `backend/app/schemas/offers.py`
- Modify: `backend/app/models/__init__.py` (export `SupplierOffer`)
- Test: `backend/tests/integration/test_offer_models.py`, `backend/tests/unit/test_offer_schemas.py`

**Interfaces:**
- Produces: the model `SupplierOffer` with these columns:

  | Column | Type | Notes |
  |---|---|---|
  | `id` | UUID PK | |
  | `product_id` | FK products | `ON DELETE RESTRICT` |
  | `supplier_id` | FK suppliers | `ON DELETE RESTRICT` |
  | `source` | `String(10)` | CHECK in (`manual`, `csv`) |
  | `product_match` | `String(300)` | not null |
  | `unit_price` | `Numeric(12,2)` | nullable, CHECK ≥ 0 |
  | `currency` | `String(3)` | nullable |
  | `moq` | int | nullable, CHECK ≥ 1 |
  | `shipping_cost` | `Numeric(12,2)` | nullable, CHECK ≥ 0 |
  | `shipping_destination` | `String(2)` | nullable |
  | `delivery_min_days`, `delivery_max_days` | int | nullable, CHECK 0–365 and min ≤ max when both are set |
  | `return_policy` | `String(500)` | nullable |
  | `rating` | `Numeric(3,2)` | nullable, CHECK 0–5 |
  | `rating_count` | int | nullable, CHECK ≥ 0 |
  | `source_url` | `String(1000)` | nullable |
  | `quoted_at`, `expires_at` | timestamptz | nullable |
  | `notes` | `String(1000)` | nullable |
  | `is_preferred` | bool | not null, default false |
  | `created_by_id` | FK users | `SET NULL` |
  | timestamps | | |

  Constraints and indexes:
  - CHECK: `currency` is not null when `unit_price` or `shipping_cost` is not null.
  - Partial unique index `uq_offer_preferred_per_product` on `(product_id) WHERE is_preferred`.
  - Index on `product_id`.
- Produces: the schemas.
  - `OfferCreate`, `extra="forbid"`:
    - exactly one of `supplier_id: UUID` or `supplier: SupplierCreate`;
    - `product_match` (3–300 characters, stripped);
    - the optional fields above;
    - `source_url: HttpUrl | None` (≤1000 characters);
    - `currency` pattern `^[A-Z]{3}$`;
    - money as `Decimal` with `max_digits=12, decimal_places=2, ge=0`;
    - the same validators as the DB CHECKs.
  - `OfferOut`: every column except `created_by_id`, plus `supplier: SupplierOut`.

- [ ] **Step 1: Write the failing tests.**
  - Migration test `test_0004_upgrade_and_downgrade`: run upgrade, then downgrade to 0003, then upgrade on the test DB.
  - DB constraint tests, each raising `IntegrityError`:
    - price without currency;
    - min delivery > max;
    - rating 5.5;
    - a second preferred offer for the same product.
  - Schema tests:
    - `OfferCreate` rejects both `supplier_id` and `supplier`, and neither;
    - it rejects `currency="inr"`, `unit_price="1,299.50"`, `unit_price=-1`, `unit_price="1.234"`, and a `javascript:` `source_url`;
    - it rejects `verification_status` as an extra field;
    - `OfferOut` serialises `Decimal("1299.50")` as `"1299.50"`.
- [ ] **Step 2: Run the tests and confirm they fail.** `cd backend; .\.venv\Scripts\python -m pytest tests/unit/test_offer_schemas.py tests/integration/test_offer_models.py -q`. Expected: FAIL (modules missing).
- [ ] **Step 3: Implement** the model, the migration (upgrade and downgrade) and the schemas.
- [ ] **Step 4: Run the tests and confirm they pass.** Then run the full checks: `powershell -ExecutionPolicy Bypass -File scripts\check.ps1`. Expected: all pass.
- [ ] **Step 5: Commit.** `feat(suppliers): supplier offer table, migration 0004, schemas`

### Task 2: Offer service and manual-entry API

**Files:**
- Create: `backend/app/services/offers.py`, `backend/app/api/v1/offers.py`
- Modify: `backend/app/api/v1/__init__.py` (include the router)
- Test: `backend/tests/integration/test_offers_api.py`

**Interfaces:**
- Consumes: `SupplierOffer`, `OfferCreate`, `OfferOut`, `record_audit`, `catalog.create_supplier`.
- Produces:
  - `find_or_create_supplier(db, data: SupplierCreate, *, actor, request_id) -> Supplier`. It matches case-insensitively on the stripped `name`; on a miss it creates the supplier as `unverified`.
  - `create_offer(db, product: Product, data: OfferCreate, *, source: Literal["manual","csv"], actor, request_id) -> SupplierOffer`. It audits `offer.created` with the product, supplier and source. The caller commits.
  - `list_offers(db, product_id) -> list[SupplierOffer]`, which eager-loads `supplier`.
  - Routes:
    - `POST /api/v1/products/{product_id}/offers`: 201 `OfferOut`. Admin/operator only; 404 for an unknown product.
    - `GET /api/v1/products/{product_id}/offers`: list of `OfferOut`. All roles.

- [ ] **Step 1: Write the failing tests.**
  - `test_create_offer_with_new_supplier_creates_unverified_supplier`
  - `test_create_offer_reuses_supplier_by_name_case_insensitive`
  - `test_offer_unknown_fields_stay_null` (only `product_match` and a supplier given; every other field is `null` in the response)
  - `test_offer_created_is_audited`
  - `test_viewer_can_list_but_not_create` (403)
  - `test_unknown_product_404`
  - `test_money_round_trips_exactly` (`"0.10"` + `"0.20"` stored and returned unchanged)
- [ ] **Step 2: Run the tests and confirm they fail.** Expected: FAIL (404 route).
- [ ] **Step 3: Implement.** Keep the route handlers thin; the logic goes in `services/offers.py`.
- [ ] **Step 4: Run the full checks.** Expected: all pass.
- [ ] **Step 5: Commit.** `feat(suppliers): record supplier offers by hand`

### Task 3: Deterministic comparison

**Files:**
- Create: `backend/app/suppliers/compare.py`, `backend/app/suppliers/__init__.py`
- Modify: `backend/app/api/v1/offers.py` (comparison route), `backend/app/schemas/offers.py` (`ComparedOffer`, `ComparisonOut`)
- Test: `backend/tests/unit/test_supplier_compare.py`, an addition to `backend/tests/integration/test_offers_api.py`

**Interfaces:**
- Produces: `COMPARE_VERSION = "supplier-compare-v1"`.
- Produces: `compare_offers(offers: Sequence[OfferFacts]) -> list[ComparedOffer]`. `OfferFacts` is a frozen dataclass carrying the offer's fields plus `supplier_verification: str`.
- Each `ComparedOffer` has:
  - `offer_id`
  - `landed_cost: Decimal | None`. It is `unit_price + shipping_cost` when both are known; when shipping is unknown it stays `None` and is listed as missing.
  - `currency: str | None`
  - `rank: int | None`. It is 1-based within that currency group; `None` when the landed cost is unknown.
  - `missing: list[str]`, field names in this fixed order: `unit_price`, `shipping_cost`, `moq`, `delivery`, `return_policy`, `rating`, `source_url`.
  - `confidence: Literal["low","medium","high"]`
  - `reasons: list[str]`
- **Ranking:** within the same currency, by `landed_cost` ascending, then `delivery_max_days` ascending (unknown last), then `moq` ascending (unknown last), then `offer_id` (stable).
- **Confidence:**
  - `high` when the supplier is `verified`, `source_url` is known, and `len(missing) ≤ 1`;
  - `medium` when the supplier is `partially_verified` or `verified` and `len(missing) ≤ 3`, **or** the supplier is unverified with `source_url` known and `len(missing) == 0`;
  - otherwise `low`.
- **Reasons** use fixed text, e.g. "Supplier not verified", "Shipping cost unknown, so landed cost unknown", "No source link".
- Route: `GET /api/v1/products/{product_id}/comparison` → `ComparisonOut {version, currencies: list[str], offers: list[{offer: OfferOut, compared: ComparedOffer}]}`. All roles. It reads the supplier's status at request time.

- [ ] **Step 1: Write the failing tests** (unit, pure):
  - `test_landed_cost_is_exact_decimal`: `Decimal("0.10")+Decimal("0.20") == Decimal("0.30")`.
  - `test_unknown_shipping_means_unknown_landed_cost_and_no_rank`.
  - `test_rank_only_within_a_currency`: 2 INR offers and 1 USD offer give INR ranks 1, 2 and USD rank 1, with no conversion.
  - `test_ties_break_by_delivery_then_moq_then_id`.
  - `test_missing_fields_listed_in_fixed_order`.
  - `test_confidence_rules` (one case per band).
  - Integration: `test_confidence_uses_current_supplier_status`. Verify the supplier through the service between two comparison calls; the confidence changes.
- [ ] **Step 2: Run the tests and confirm they fail.** Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `compare.py`: pure functions, no DB, no I/O.
- [ ] **Step 4: Run the full checks.** Expected: all pass.
- [ ] **Step 5: Commit.** `feat(suppliers): deterministic offer comparison (supplier-compare-v1)`

### Task 4: CSV import with preview

**Files:**
- Create: `backend/app/suppliers/csv_import.py`
- Modify: `backend/app/api/v1/offers.py`, `backend/app/schemas/offers.py` (`ImportRequest {csv: str (≤200 KiB), preview: bool = True}`, `ImportResult {rows: int, created: int, errors: list[RowError], preview: list[OfferCreate]}`, `RowError {row: int, field: str | None, message: str}`)
- Test: `backend/tests/unit/test_csv_import.py`, an addition to `backend/tests/integration/test_offers_api.py`

**Interfaces:**
- Produces: `parse_offer_csv(text: str) -> tuple[list[OfferCreate], list[RowError]]`.
  - **Columns:** case-insensitive with surrounding spaces ignored.
    - Required: `supplier_name`, `product_match`.
    - Optional: `supplier_website`, `supplier_country`, `unit_price`, `currency`, `moq`, `shipping_cost`, `shipping_destination`, `delivery_min_days`, `delivery_max_days`, `return_policy`, `rating`, `rating_count`, `source_url`, `quoted_at`, `expires_at`, `notes`.
    - An unknown column is a `RowError(row=0, field=<column>, message="Unknown column")`.
  - **Rows:** `row` is the 1-based data row number. Empty cells become `None`. Blank lines are skipped. More than 200 data rows gives one error, `row=0`, "At most 200 rows per import".
  - **Messages** are fixed per field type and never contain the cell value. Examples:
    - "Use a plain number like 1299.50"
    - "Use a 3-letter currency code like INR"
    - "Use a date like 2026-11-23"
- Route: `POST /api/v1/products/{product_id}/offers/import` (admin/operator).
  - With `preview=true`, it parses only and writes nothing.
  - With `preview=false` and any errors, it returns 422 with the errors and writes nothing.
  - Otherwise it creates every offer in one transaction (`source="csv"`), reusing or creating suppliers through `find_or_create_supplier`, and audits once with `offer.imported` and the row count.

- [ ] **Step 1: Write the failing tests:**
  - `test_parses_bom_crlf_and_blank_lines`
  - `test_required_columns_and_unknown_column_errors`
  - `test_bad_cells_report_row_and_field_without_echoing_value` (cell `1,299.50` → the message does not contain `"1,299.50"`)
  - `test_formula_like_text_is_kept_as_plain_text` (`product_match="=HYPERLINK(\"x\")"` is stored verbatim; nothing is evaluated)
  - `test_oversized_cell_is_a_field_error` (a 10k-character `product_match` gives an error, not a crash)
  - `test_more_than_200_rows_refused`
  - Integration:
    - `test_preview_writes_nothing`
    - `test_import_with_errors_writes_nothing_422`
    - `test_import_creates_offers_and_reuses_suppliers`
    - `test_import_is_audited_once`
- [ ] **Step 2: Run the tests and confirm they fail.** Expected: FAIL.
- [ ] **Step 3: Implement** with `csv.DictReader` over `io.StringIO(text.lstrip("﻿"))`, validating each row through `OfferCreate`. Pydantic errors are mapped to fixed messages by field, never `str(exc)`.
- [ ] **Step 4: Run the full checks.** Expected: all pass.
- [ ] **Step 5: Commit.** `feat(suppliers): CSV offer import with preview, all-or-nothing`

### Task 5: Preferred offer and admin verification

**Files:**
- Modify: `backend/app/services/offers.py`, `backend/app/services/catalog.py` (`set_supplier_verification`), `backend/app/api/v1/offers.py`, `backend/app/api/v1/suppliers.py`, `backend/app/schemas/catalog.py` (`VerificationChange {status: Literal[...], reason: str 5–500}`)
- Test: additions to `backend/tests/integration/test_offers_api.py`, `backend/tests/integration/test_suppliers_api.py`; `backend/tests/integration/test_offer_concurrency.py` (new)

**Interfaces:**
- Produces: `prefer_offer(db, offer, *, actor, request_id) -> SupplierOffer`.
  - It locks the product row first (`SELECT … FOR UPDATE` on `products`), clears any other preferred offer for that product, and sets this one.
  - It audits `offer.preferred` with the previous preferred offer ID.
  - Route: `POST /api/v1/offers/{offer_id}/prefer`, admin/operator.
- Produces: `set_supplier_verification(db, supplier, change: VerificationChange, *, actor, request_id) -> Supplier`.
  - It audits `supplier.verification_changed` with `{old, new, reason}`.
  - Route: `POST /api/v1/suppliers/{supplier_id}/verification`, **admin only**.
  - `SupplierOut` gains nothing: the reason lives in the audit log.

- [ ] **Step 1: Write the failing tests:**
  - `test_prefer_moves_the_flag_and_audits`
  - `test_operator_cannot_verify_403`
  - `test_admin_verifies_with_reason_and_audit`
  - `test_verification_needs_reason_422`
  - `test_offer_create_cannot_set_verification` (extra field gives 422)
  - Concurrency, with 2 threads and 2 sessions as in `test_research_concurrency.py`: `test_two_simultaneous_prefers_leave_one_preferred`. Exactly one `is_preferred` row; no IntegrityError reaches the user (the loser waits, then wins or loses cleanly).
- [ ] **Step 2: Run the tests and confirm they fail.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full checks.** Expected: all pass.
- [ ] **Step 5: Commit.** `feat(suppliers): preferred offer and admin-only verification`

### Task 6: Supplier leads from web search

**Files:**
- Modify: `backend/app/api/v1/offers.py`, `backend/app/schemas/offers.py` (`LeadsOut {status: ConnectorStatus, warnings: list[str], query: str, leads: list[EvidenceOut]}`)
- Test: addition to `backend/tests/integration/test_offers_api.py`

**Interfaces:**
- Consumes: `ResearchConnectors.searxng` (`search(query, geo=..., limit=...)`) through `get_research_connectors`.
- Produces: `GET /api/v1/products/{product_id}/supplier-leads` (admin/operator).
  - Query = `f"{product.name} supplier wholesale"`, with geo `settings.research_default_geo` and limit 10.
  - It returns the connector's status and warnings unchanged. **Nothing is stored.**
  - Responses carry the fixed note "Search results to check, not offers" on the UI side.

- [ ] **Step 1: Write the failing tests:**
  - `test_leads_come_from_search_and_are_not_stored` (FakeSearch; the `supplier_offers` row count is unchanged)
  - `test_leads_report_unavailable_without_error` (FakeSearch status `unavailable` gives 200, `status=="unavailable"`, `leads==[]`)
  - `test_viewer_cannot_search_leads` (403)
- [ ] **Step 2: Run the tests and confirm they fail.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full checks.** Expected: all pass.
- [ ] **Step 5: Commit.** `feat(suppliers): supplier leads from web search (not stored)`

### Task 7: Dashboard — product page with comparison

**Files:**
- Modify:
  - `frontend/lib/server/allowlist.ts`, adding:
    - GET `products/{ID}`, `products/{ID}/comparison`, `products/{ID}/supplier-leads`, `suppliers`;
    - POST `products/{ID}/offers`, `products/{ID}/offers/import`, `offers/{ID}/prefer`, `suppliers/{ID}/verification`.
  - `frontend/app/api/backend/[...path]/route.ts`: body cap 200 KiB for `products/{ID}/offers/import` only, 16 KiB otherwise.
  - `frontend/lib/types.ts` (`Supplier`, `Offer`, `ComparedOffer`, `Comparison`, `Leads`, `ImportResult`, `RowError`).
  - `frontend/components/products/ProductsList.tsx` (names link to `/products/{id}`).
- Create: `frontend/app/(app)/products/[id]/page.tsx`, `frontend/components/products/ProductDetail.tsx`, `frontend/components/products/ComparisonTable.tsx`, `frontend/lib/money.ts`
- Test: `frontend/components/products/comparison.test.tsx`, `frontend/lib/money.test.ts`, additions to `allowlist.test.ts` and `proxy.test.ts`

**Interfaces:**
- Produces: `formatMoney(amount: string | null, currency: string | null): string`.
  - It returns "Unknown" when either value is null; otherwise `Intl.NumberFormat(undefined, {style:"currency", currency})`.
  - On an invalid code it falls back to `"<amount> <CODE>"`.
  - Display only.
- The comparison table has one section per currency, headed "Prices in INR". Offers with an unknown landed cost go to a final "Not ranked (price or shipping unknown)" section.
  - Columns: rank, supplier with a verification badge (Unverified / Partly verified / Verified), product match, unit price, shipping, landed cost, MOQ, delivery ("3–7 days" / "Unknown"), rating ("4.5 (120)" / "Unknown"), confidence with reasons, missing fields, source link (ExternalLink), quoted date.
  - Every unknown value reads **"Unknown"**.

- [ ] **Step 1: Write the failing tests:**
  - `formatMoney` cases (null gives "Unknown"; `("1299.50","INR")` contains `1,299.50`; bad code falls back).
  - Allowlist and proxy tests for the new routes, including the 200 KiB import cap and 16 KiB elsewhere.
  - `ComparisonTable`:
    - `groups by currency and never mixes ranks`;
    - `shows Unknown for missing fields and lists them`;
    - `unranked offers are listed with the reason`;
    - `source link only for http(s)`.
- [ ] **Step 2: Run the tests and confirm they fail.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the frontend checks** (lint, typecheck, test, build). Expected: pass.
- [ ] **Step 5: Commit.** `feat(frontend): product page with supplier offer comparison`

### Task 8: Dashboard — add offer, CSV import, prefer, leads

**Files:**
- Create: `frontend/components/products/AddOfferForm.tsx`, `frontend/components/products/CsvImport.tsx`, `frontend/components/products/LeadsPanel.tsx`
- Modify: `frontend/components/products/ProductDetail.tsx`, `frontend/components/products/ComparisonTable.tsx` (a "Mark preferred" button with ConfirmDialog for admin/operator, and a "Preferred" badge)
- Test: `frontend/components/products/offers-actions.test.tsx`

**Interfaces:**
- **Add offer form:**
  - Supplier: either pick an existing one (select from GET `suppliers`) or type a new name, website and country.
  - Fields mirror `OfferCreate`; blanks are sent as `null`, never `0`.
  - A double click sends one request. On success the comparison reloads.
- **CSV import:**
  - The flow: a file input (`accept=".csv,text/csv"`, ≤200 KB, checked client-side), read as text, then **Preview**: POST with `preview:true`.
  - The preview shows a table of parsed rows plus row errors, and the button "Import N offers" is enabled only when there are no errors. That posts with `preview:false`.
  - A downloadable template link (static `public/supplier-offers-template.csv`, with the header and one example row).
- **Leads panel:**
  - A "Find supplier leads" button. The panel shows the status word, warnings, and a links list with the title as ExternalLink, the snippet as text, and the retrieved time.
  - The fixed caption reads "Search results to check, not offers. Add an offer only after you confirm the details with the supplier."

- [ ] **Step 1: Write the failing tests:**
  - `add offer sends null for blank fields and one request on double click`
  - `csv preview shows row errors and blocks import`
  - `csv import enabled only after a clean preview, then reloads comparison`
  - `rejects a file over 200 KB without a request`
  - `mark preferred asks for confirmation then shows the Preferred badge`
  - `leads show unavailable status without crashing`
  - `actions hidden for viewers`
- [ ] **Step 2: Run the tests and confirm they fail.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the frontend checks.** Expected: pass.
- [ ] **Step 5: Commit.** `feat(frontend): add offers, CSV import with preview, preferred offer, supplier leads`

### Task 9: Dashboard — suppliers page and admin verification

**Files:**
- Create: `frontend/app/(app)/suppliers/page.tsx`, `frontend/components/suppliers/SuppliersList.tsx`, `frontend/components/suppliers/VerificationDialog.tsx`
- Modify: `frontend/app/(app)/layout.tsx` (a "Suppliers" nav link)
- Test: `frontend/components/suppliers/suppliers.test.tsx`

**Interfaces:**
- The page lists suppliers: name, website (ExternalLink), country, verification badge.
- **Admin only:**
  - "Change verification" opens a dialog: a status select plus a required reason (5–500 characters, with a counter). It POSTs `suppliers/{id}/verification`.
  - The dialog explains: "Only mark Verified with real evidence: provider identity data, direct contact, a sample order, or your own check."
- Operators and viewers see the badge only.

- [ ] **Step 1: Write the failing tests:**
  - `lists suppliers with badges`
  - `verification control only for admins`
  - `reason required before submit`
  - `posts status and reason, then shows the new badge`
- [ ] **Step 2: Run the tests and confirm they fail.** Expected: FAIL.
- [ ] **Step 3: Implement.** The page passes `isAdmin` from `requireUser()`.
- [ ] **Step 4: Run the frontend checks.** Expected: pass.
- [ ] **Step 5: Commit.** `feat(frontend): suppliers page with admin-only verification`

### Task 10: Docs, live verification, report

**Files:**
- Create: `docs/phase-reports/phase-4.md`
- Modify:
  - `README.md` (new section "Suppliers (Phase 4)": add an offer, CSV template and import, leads, comparison rules, verification policy, "Unknown" meaning);
  - `docs/architecture.md` (decisions: offer model, no FX, comparison v1, CSV all-or-nothing, verification admin-only);
  - `docs/threat-model.md` (T27 CSV injection/oversize; T28 verification spoofing; T29 fabricated supplier data);
  - `memory.md`.

- [ ] **Step 1: Live check.** Backend on 8010 and dashboard on 3000, driven over HTTP:
  1. Shortlist a product (or reuse one), add a manual offer with unknowns, and import a 3-row CSV in two currencies (preview, then import).
  2. The comparison shows the per-currency ranks and "Unknown" values.
  3. Mark one offer preferred. Admin verifies a supplier with a reason, and the audit row exists.
  4. Supplier leads return SearXNG results or an explicit status.
  5. An operator verification attempt gives 403.
- [ ] **Step 2: Full checks:** `scripts\check.ps1` and `npm run build`. Expected: all green.
- [ ] **Step 3: Write the report.** List the optional keys: CJdropshipping (free account + API key), Alibaba Open Platform (application and approval), each with what it would add and that neither is needed.
- [ ] **Step 4: Commit.** `docs: Phase 4 supplier discovery report, README, architecture, threat model`
