# Phase 7b Report — Listing products in DropShop

Date: 2026-11-27 · Branch: `phase-7b-store-listings` · Plan: `docs/superpowers/plans/2026-11-26-phase-7b-store-listings.md` · Spec: `PRD.md` §15 Phase 7 ("listing draft generation and preview; enable approved product writes"), Journey D, FR-05; `CLAUDE.md` §5.4, §7, §8

## What was implemented

- **A store adapter** (`app/stores/`). DropGenius talks to DropShop through an interface (health check, look up by SKU, create a draft), so another store can be added later.
  - The key is used only in the Authorization header. Errors are fixed messages, never the store's own text or the key.
- **Store status** (`GET /api/v1/store/status`): connected?, reachable?, key scope, currency, and whether writes are **live** or a **dry run**.
- **Listing drafts** (migration 0009, `GET/PUT /api/v1/products/{id}/listing`): one per product.
  - A suggestion fills in a SKU, the product's name and description, and the calculated price.
  - DropShop's own rules are checked first, so an approved listing is never refused for its shape.
- **Approval-gated publishing** (workflow kind `publish_listing`, `POST /api/v1/products/{id}/listing/publish`), using the Phase 6 approval gate:
  - only for a product that is ready for listing;
  - the admin approves the exact listing;
  - it runs once;
  - any change after the request makes it stale;
  - with the default flags it is a dry run;
  - live, it creates a draft in DropShop, or links the existing product with the same SKU.
- **Dashboard:**
  - a "Listing in DropShop" panel on the product page, with store status, form, preview, save, request approval, and status with a link to DropShop;
  - Approvals shows exactly what will be sent, and whether it is live or a dry run.

**PRD Phase 7 exit criterion, part 1:** "Approved listings can be created … publishing remains approval-gated." ✅ Met for listings. In the live check an approved listing was created in DropShop as a draft, and nothing was sent without approval. Part 2, "marketing drafts can be reviewed", is Phase 7c.

## Live verification (2026-11-27, this laptop)

Both apps ran for real: DropShop with its start script, DropGenius on port 8010. A DropShop "read and write" key was created through DropShop's admin API and given to DropGenius **only as a process environment variable**; `.env` was not changed.

| Check | Result |
|---|---|
| Store status | ✅ connected, reachable, scope read_write, **dry run** |
| Product made ready through the Phase 6 workflow | ✅ ready for listing |
| Suggestion | ✅ SKU `DG-…`, the product's name, price 999.00 |
| Request, then approve with the default flags | ✅ outcome **dry_run**; DropShop has **0** products with that SKU |
| Restart with `EXTERNAL_WRITES_ENABLED=true`, `DRY_RUN=false` | ✅ status says **live** |
| Approve with a wrong version | ✅ refused (409) |
| Approve for real | ✅ outcome **listed**; DropShop has the SKU **once**, same id, status **draft**, source integration, price 999.00, stock 12; the approval says "Created in DropShop as a draft" |
| Shoppers can see it | ✅ **no** (it is a draft until the shop admin publishes it) |
| Publish again | ✅ 409 "This listing is already in the shop" |
| Pending approvals left; servers left; errors in logs | ✅ 0; 0; 0 |
| Lines containing the DropShop key in DropGenius logs | ✅ **0** |

## Found and fixed during the work

- **The 7a review changed DropShop's contract:** integration products can't send a status (always draft). The adapter and its test were updated before any code relied on the old shape.
- **Background runs could not see a test or overridden store**, because they read `app.state`. They now get the store through the `get_store` dependency.
- **A listing could stay "waiting for approval" forever** if its run vanished (crash or restart). It now returns to draft automatically. The existing lock test was corrected to use a real waiting run.
- **A double click on "Request approval to publish" sent two requests** when the first answer was fast. The button now stays disabled until the page shows the new status.
- **The product-page tests' fake backend did not know the new calls.** It now answers them.

## Final review (fresh reviewer, whole branch)

Verdict before fixes: **ready after fixes**: 0 critical, 3 important, 12 minor. The reviewer found **no path to a store write without an approved, matching, current payload**, and confirmed all five Review Focus items.

**Fixed, each with a test that failed first:**
- **Linking a different product with the same SKU.** If DropShop already had that SKU (for example a product the shop admin made, possibly visible and at another price), DropGenius would have recorded it as "our approved draft". It now links only an identical draft of our own; anything else fails with "Another DropShop product already uses this SKU".
- **A timeout after the request had reached DropShop was recorded as "Not sent".** DropGenius now checks: it links the product if it was created, says "Can't reach DropShop" if it was not, and records **"Unknown: DropShop did not answer…"** when it cannot tell.
- **The approver could not see everything being sent.** The approval now shows the description, the image link, the price with its currency, and a warning when the price differs from the calculated price.
- **Re-graded to important: unexpected answers** (a redirect, an HTML page, a wrong status) are now clean rejections instead of a crash; the store status never fails on them.

**Deferred minors** (in `memory.md`):
- a lost execution claim is labelled "listed";
- the status line does not warn about a read-only key (publishing then fails cleanly);
- the store currency is not compared with the pricing currency (both INR by default);
- no row locks while executing or saving (the hash keeps it safe);
- `GET listing` performs orphan recovery;
- the store product id is not checked as a UUID;
- the audits lack approval and run ids;
- the panel does not poll;
- `resume` passes no store (unused for publish runs);
- an https check for non-local DropShop URLs.

## Tests

| Suite | Result |
|---|---|
| Backend (`pytest`, Docker running) | **542**: adapter 29, store status 7, listings 18, publish workflow 19, plus everything before |
| Dashboard (`vitest`) | **210**. Lint, type check and build are clean |
| DropShop | unchanged: API 74, website 56 |

## Files

- **Created:**
  - Backend: `app/stores/{__init__,base,dropshop,fake}.py`, `app/api/v1/store.py`, `app/models/listing.py`, `migrations/versions/0009_listings.py`, `app/schemas/listings.py`, `app/services/listings.py`, `app/api/v1/listings.py`, `app/workflows/listing.py`.
  - Backend tests: `tests/unit/test_store_adapter.py`, `tests/integration/{test_store_status_api,test_listings_api,test_listing_workflow,conftest}.py`.
  - Dashboard: `frontend/components/listings/{ListingPanel,listings.test}.tsx`.
- **Edited:**
  - `app/core/config.py`, `app/main.py`, `app/api/deps.py`, `app/api/v1/{__init__,workflows}.py`, `app/workflows/runner.py`, `app/models/__init__.py`.
  - `.env.example`.
  - Dashboard: types, the allowlist and its test, the proxy, the product page, ApprovalsList, WorkflowPanel, and the product-page tests.
  - `README.md` (new §13; later sections renumbered), `docs/architecture.md` (decisions 62–65), `docs/threat-model.md` (T37, T38), `memory.md`, `memory2.md`.
- **Deleted:** none.

## How to use it

README §13.
1. **Once after pulling:** in `backend`, run `.\.venv\Scripts\python.exe -m alembic upgrade head` (migration 0009). The development database is already done.
2. Create a "Read and write" key in DropShop admin, put it in `.env` as `DROPSHOP_API_KEY`, and restart the backend.
3. On a product that is ready for listing: **Listing in DropShop**, then **Save listing**, then **Request approval to publish**, then an admin approves on **Approvals**.

## Keys and accounts

- **`DROPSHOP_API_KEY`:** created by you in your own DropShop (free, local).
- **To really send listings:** `EXTERNAL_WRITES_ENABLED=true` and `DRY_RUN=false`. Until then every approval is a dry run.

## Known limitations

- Create only: a listing already in DropShop is not updated from DropGenius, and stock and price are not synced back. Edit it in the DropShop admin.
- One store (DropShop); no WooCommerce or Shopify adapter yet.
- Listing text is typed or suggested, not written by AI (AI drafting comes with the marketing work in 7c, with content checks).

## Security and cost

- Nothing reaches shoppers without the shop admin: DropGenius creates drafts only and can never delete.
- Every send needs an admin approval of the exact listing, and dry run is the default.
- The key never appears in pages, logs, audit details or errors.
- No paid services.

## Next phase (not started)

**Phase 7c: marketing drafts.** Product copy, social captions, email and ad copy drafts, written with the local AI model and checked by content guardrails: no unsupported claims, no fake reviews or scarcity. They are saved as versioned drafts for review. Nothing is posted.
