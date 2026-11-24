# Phase 4 Report — Supplier Discovery

Date: 2026-11-24 · Branch: `phase-4-supplier-discovery` · Plan: `docs/superpowers/plans/2026-11-23-phase-4-supplier-discovery.md` · Spec: `PRD.md` Journey B, FR-03, §12, §15 Phase 4; `FREE_APIS_AND_AGENT_TOOLS.md` §3.2

## What was implemented

- **Supplier offers** (migration `0004`). Each offer records:
  - what the supplier sells, unit price, currency, MOQ, shipping cost and destination;
  - delivery range, return policy, rating, source link, and quote and expiry dates.

  **Every field except "what they sell" can be unknown**, and is shown as "Unknown", never guessed. Money is stored and calculated exactly (Decimal), with one currency per offer.
- **Three ways to get offers in:**
  - **By hand:** a form on the product page.
  - **CSV import:** check the file first (nothing saved), then import all rows or none. At most 200 rows. Problems are listed by spreadsheet row with a fixed message that never repeats the cell's contents.
  - **Supplier leads:** your SearXNG search for "‹product› supplier wholesale". These are links to check and are never stored as offers.
- **Comparison** (`supplier-compare-v1`, plain code, no AI):
  - **Landed cost** = price + shipping, only when both are known.
  - **Ranking** is only among offers in the **same currency**, with **no currency conversion** (no invented exchange rates).
  - Every offer lists its missing details.
  - A **confidence** band (low / medium / high) is based on verification, the source link and the gaps.
- **Preferred offer:** one per product, with a confirmation. It orders nothing.
- **Supplier verification:** **admins only**, with a required reason. It's recorded in the audit log with the old and new status. No other path, including AI, can change it.
- **Dashboard:**
  - Products link to a product page with the comparison, add-offer form, CSV import and leads.
  - A new **Suppliers** page shows verification badges, and admins can change verification.

**PRD Phase 4 exit criterion: "User can compare supplier offers without fabricated missing data."** ✅ Met. **MVP criterion 3** ("returns sourced offers or clearly reports that no accessible result was found") ✅ met: leads carry the source's real status.

## Live verification (2026-11-24, this laptop)

The built dashboard on port 3000 was run against the real backend on port 8010, driven over HTTP the way a browser would. All checks were run as both an admin and an operator. **19/19 pass:**

| Check | Result |
|---|---|
| Manual offer with only a price | ✅ saved. Shipping and MOQ stay `null` ("Unknown") |
| CSV preview (3 rows) | ✅ 3 rows, 0 errors, **nothing written** |
| CSV with one bad row | ✅ **422**, nothing written |
| CSV import | ✅ 3 offers created; suppliers reused by name |
| Landed cost | ✅ exact: 100.00 + 20.00 = **120.00**; 90.00 + 35.50 = **125.50** |
| USD offer | ✅ ranked on its own (2.00 + 1.00 = 3.00 USD), **never converted** |
| Offer with unknown shipping | ✅ not ranked; "shipping_cost" listed as missing |
| Preferred offer | ✅ marked |
| Operator tries to verify a supplier | ✅ **403** |
| Admin verifies with a reason | ✅ verified; **audit row present** (checked in the database) |
| Supplier leads (real SearXNG) | ✅ status `success`, 10 links |
| Product and Suppliers pages | ✅ render |

## Found and fixed during the work

- **Two people marking different offers "preferred" at the same moment would deadlock.** Each request cleared the other's offer, then waited for it. The product row is now locked first. A two-thread test failed without the lock (`OperationalError`) and passes with it.
- **The form's hints were read out as part of the field names** by screen readers ("What they sellTheir product name…"). The hints are now separate descriptions.

## Final review (fresh reviewer, whole branch)

0 critical, 5 important, 12 minor. The core was confirmed sound: Decimal money from end to end, grouping by currency, the one-preferred index, verification read fresh, and admin-only verification with an audit event.

**Fixed, each with a test that failed first:**
- **A CSV price written as `1,299.50` without quotes was split and silently saved as 1.00.** The offer then ranked #1 and could not be deleted. Extra cells now refuse the row ("More cells than columns…"). A duplicated column (another silent wrong-price route) refuses the file.
- **A narrow race could leave a product with no preferred offer.** The flag is now written with an explicit database update after the lock.
- **A different company with the same name could inherit another supplier's "Verified" badge.** A same-name supplier is now reused only when the website and country you give don't contradict it.
- **Expired quotes looked fresh.** They now show "Quote expired" with low confidence. An expiry before the quote date is refused, and dates without a time zone are read as UTC. The table shows expiry, destination and return policy, and the form has "Quote valid until" and "Ships to".
- **A mistyped number ("100 pcs") was silently saved as Unknown.** The form now says which field is wrong.

**Left as a decision:** a supplier typed with **only a name** that matches an existing one is still reused, with its status. The 12 minors are listed in `memory.md`.

**Flaky test (found and fixed):** `test_same_name_but_different_website_or_country_is_a_new_supplier` failed in some runs. Inside one test transaction every row gets the same creation time, so "the oldest same-name supplier" was a random pick. The test now gives that supplier an older time (in real use each request is its own transaction), and it passed 8 times in a row. `scripts\check.ps1` now prints the name of any failing test.

## Tests

| Suite | Result |
|---|---|
| Backend (`pytest`, Docker up) | **362 passed**, 0 failed, 0 skipped (after the review fixes) |
| Dashboard (`vitest`) | **125 passed**. Lint, type check and production build are clean |

## Files

- **Created:**
  - Backend: `app/models/offer.py`, `migrations/versions/0004_supplier_offers.py`, `app/schemas/offers.py`, `app/services/offers.py`, `app/suppliers/{compare,csv_import}.py`, `app/api/v1/offers.py`.
  - Backend tests: `tests/unit/{test_offer_schemas,test_supplier_compare,test_csv_import}.py`, `tests/integration/{test_offer_models,test_offers_api,test_offer_concurrency}.py`.
  - Dashboard: the `frontend/app/(app)/products/[id]` and `suppliers` pages, `frontend/components/products/*`, `frontend/components/suppliers/*`, `frontend/lib/money.ts`, and `frontend/public/supplier-offers-template.csv`.
- **Edited:**
  - Backend: `app/models/__init__.py`, `app/schemas/catalog.py` (`VerificationChange`), `app/services/catalog.py`, `app/api/v1/{__init__,suppliers}.py`.
  - Dashboard: proxy allowlist and the import body cap, types, products list links, nav.
  - Docs: `README.md` (new §9 Suppliers; later sections renumbered), `docs/architecture.md` (decisions 41–46), `docs/threat-model.md` (T27–T29), `memory.md`.
- **Deleted:** none.

## How to use it

README §9. In short: **Products** → click a product → **Add an offer** or **Import offers from a CSV file** (download the template first) → compare → **Mark preferred**. Admins verify suppliers on the **Suppliers** page.

**After pulling this phase, run the database migration once**, in `backend` with the venv active:
```powershell
alembic upgrade head
```

## Keys and accounts

**None needed.** Everything above works without keys. These are optional, for a later connector:

| Provider | What it would add | What you'd need |
|---|---|---|
| CJdropshipping | Search CJ's catalogue and pull real product prices and stock into offers | A free CJ account plus an API key from their developer page |
| Alibaba Open Platform | Product and supplier records from Alibaba | An app registration **and approval** by Alibaba (not guaranteed) |

Neither is built yet. A connector is built only once real access exists (CLAUDE.md §8: no assumed APIs).

## Known limitations

- Offers can't be edited or deleted yet; add a corrected offer instead.
- A supplier typed with only a name that matches an existing one is reused (with its verification status). Give the website or country to keep two same-name companies apart.
- No currency conversion, so offers in different currencies can't be ranked together (deliberately).
- No live marketplace connector; offers come from you.

## Security and cost

- Nothing is ordered, paid or sent to a supplier. "Preferred" is a note.
- Each "Find supplier leads" makes one call to your own SearXNG. There is no paid API and no quota cost.
- Verification is admin-only and audited; the AI can't touch it.

## Next phase (not started)

**Phase 5 — Product validation:** a deterministic cost and margin calculator (`Decimal`) using the preferred offer's landed cost, your store fees and the selling price. It shows every assumption and refuses to calculate with unknown inputs.
