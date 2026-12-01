# Phase 7b — DropGenius ↔ DropShop listings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** DropGenius can see the owner's shop (DropShop), prepare a listing for a product that is **ready for listing**, preview it, and create it in DropShop **as a draft**, only after an admin approves the exact listing. Dry run is the default.

**Architecture:**
- A provider-neutral store adapter interface (`app/stores/`). `DropShopAdapter` uses the DropShop integration API; a fake adapter serves the tests.
- A `listings` table holds one draft per product.
- Publishing is a second LangGraph workflow kind, `publish_listing`. It reuses Phase 6's approvals, payload hash, execute-once claim and runner, so every Phase 6 guarantee applies.
- Writes happen only when `EXTERNAL_WRITES_ENABLED=true` and `DRY_RUN=false`. Otherwise the approved action is recorded as a **dry run** and DropShop is not called.

**Tech Stack:** the existing DropGenius backend (FastAPI, SQLAlchemy, Alembic, LangGraph 1.2.20, httpx) and dashboard (Next.js). No new dependencies.

**Spec:**
- `PRD.md` §15 Phase 7 ("Integrate … read-only first; listing draft generation and preview; enable approved product writes"), Journey D, FR-05.
- `CLAUDE.md` §5.4 (store agent: preview and dry-run; never publish without approval), §7 (approval rules), §8 (adapters, health_check, normalized errors, mock, dry-run, audit).
- Owner decision 2026-11-25 (`memory2.md`): DropShop is our store.
- Phase 7a API: `/api/v1/integration/{me,products}`.

## Global Constraints

- **Store API contract (DropShop 7a):**
  - `GET /api/v1/integration/me` → `{name, scope, currency}`.
  - `GET /api/v1/integration/products?sku=` → list.
  - `POST /api/v1/integration/products` takes `{sku, name, description, price, stock, status:"draft", image_url}` → 201 product.
  - 409 `{"detail":{"code":"duplicate_sku","product_id":…}}`; 401 invalid key; 403 read-only key.
  - Header `Authorization: Bearer <key>`.
- **New settings** (backend `Settings`):
  - `dropshop_api_url: str = "http://127.0.0.1:8020"`;
  - `dropshop_web_url: str = "http://127.0.0.1:3100"` (links only);
  - `dropshop_api_key: SecretStr = SecretStr("")` (empty means "not connected").
  - Env names `DROPSHOP_API_URL`, `DROPSHOP_WEB_URL`, `DROPSHOP_API_KEY`. `.env.example` gets placeholders only.
- **Writes:** DropShop is called to create only when `settings.external_writes_enabled and not settings.dry_run`. Otherwise the outcome is `dry_run`. The product is always created with `status: "draft"` in DropShop; DropGenius never publishes to shoppers.
- **Publishing is gated:**
  - It needs `products.ready_for_listing_at IS NOT NULL` (Phase 6), checked when the run starts **and** again at execution.
  - It needs an admin approval of the exact listing payload (Phase 6 hash rules).
- **Idempotency:** the store SKU is the idempotency key. A 409 `duplicate_sku` on create looks up the existing product by SKU and records it (outcome `already_in_store`), never creating a second one.
- **Money:** `Decimal`, `NUMERIC(12,2)`, sent as a string with 2 decimals.
- **Secrets:** the API key is never logged, returned or audited. Error text from the store is mapped to fixed messages.
- **Tests:** no real network. Use `httpx.MockTransport` for the adapter and `FakeStore` for workflows.

## Review Focus

1. **The listing is edited after the approval request.** The run stops as stale; DropShop is not called. Test: `test_listing_change_after_request_is_stale` (Task 3).
2. **The product stops being ready** (recalculated or overridden) between approval and execution. Execution refuses: no store call, outcome `not_ready`. Test: `test_not_ready_at_execution_refuses` (Task 3).
3. **A retry after a timeout, where the product was in fact created.** A second create gets 409, the existing id is recorded, nothing is duplicated. Test: `test_duplicate_sku_links_existing_product` (Task 1) and `test_execution_is_idempotent_on_store_retry` (Task 3).
4. **DropShop is down or the key is wrong or read-only** at execution. The run fails with a clear fixed message, the approval keeps its outcome, nothing is half-recorded, and the listing can be retried after fixing. Test: `test_store_errors_fail_cleanly` (Task 3).
5. **Dry run by default.** With the default flags an approval records `dry_run` and DropShop is never called. Test: `test_dry_run_never_calls_the_store` (Task 3).

---

### Task 1: Store adapter, settings, and store status

**Files:**
- Create: `backend/app/stores/{__init__,base,dropshop,fake}.py`, `backend/tests/unit/test_store_adapter.py`, `backend/tests/integration/test_store_status_api.py`, `backend/app/api/v1/store.py`.
- Modify: `backend/app/core/config.py`, `backend/app/main.py` (`app.state.store`), `backend/app/api/deps.py` (`get_store`), the router registration, `.env.example`.

**Interfaces:**
- Produces:
  - `app.stores.base` types:
    - `StoreHealth(configured: bool, reachable: bool, scope: str | None, currency: str | None, message: str)` (frozen dataclass);
    - `StoreProduct(id: str, sku: str, name: str, price: Decimal, status: str)`;
    - `ListingPayload(sku, name, description, price: Decimal, stock: int, image_url: str | None)`;
    - errors `StoreError(message)` with subclasses `StoreNotConfigured`, `StoreUnavailable`, `StoreAuthError`, `StoreRejected`;
    - `class StoreAdapter(Protocol)`: `name: str`; `health_check() -> StoreHealth`; `find_by_sku(sku) -> StoreProduct | None`; `create_draft(listing) -> tuple[StoreProduct, bool]` (bool = it already existed).
  - `DropShopAdapter(base_url: str, api_key: str, client: httpx.Client)`:
    - 10 s timeout, no redirects;
    - `create_draft` POSTs with `status:"draft"`; on 409 duplicate it calls `find_by_sku` and returns `(existing, True)`;
    - 401 → `StoreAuthError("The DropShop key is not valid")`; 403 → `StoreAuthError("The DropShop key is read-only")`;
    - connect or timeout → `StoreUnavailable("Can't reach DropShop")`; 422 or other 4xx → `StoreRejected("DropShop refused the listing")`.
  - `FakeStore`: in memory, with `.calls`, and `.fail_with` to raise a given error.
  - `make_store(settings, client) -> StoreAdapter | None` (None when the key is empty).
  - Route `GET /api/v1/store/status` (any logged-in user) → `{"provider":"dropshop","configured":bool,"reachable":bool,"scope":…,"currency":…,"writes":"live"|"dry_run","message":str,"web_url":str}`.
- [ ] Step 1: Write failing tests:
  - `test_store_adapter.py` (MockTransport):
    - `test_health_reports_scope_and_currency`;
    - `test_health_unreachable_is_not_an_exception`;
    - `test_bad_key_is_auth_error` (401) and `test_read_only_key_cannot_create` (403);
    - `test_create_sends_draft_status_and_bearer_key`;
    - `test_duplicate_sku_links_existing_product` (409 then GET by sku → `(existing, True)`, one POST only);
    - `test_errors_never_contain_the_key`.
  - `test_store_status_api.py`:
    - not configured → `configured:false`, writes `dry_run`;
    - fake configured → `reachable:true`;
    - `writes:"live"` only with both flags;
    - a viewer may read it; no login → 401.
- [ ] Step 2: Run them. Expected: FAIL.
- [ ] Step 3: Implement.
- [ ] Step 4: Run ruff, mypy and pytest. Expected: pass.
- [ ] Step 5: Commit `feat(store): DropShop adapter, settings and store status`.

### Task 2: Listing drafts (table, service, API)

**Files:**
- Create: `backend/migrations/versions/0009_listings.py`, `backend/app/models/listing.py`, `backend/app/services/listings.py`, `backend/app/schemas/listings.py`, `backend/app/api/v1/listings.py`, `backend/tests/integration/test_listings_api.py`.
- Modify: `app/models/__init__.py`, the router registration.

**Interfaces:**
- Produces:
  - Table `listings`:
    - `id`, `product_id` (FK, UNIQUE), `sku varchar(64) UNIQUE`, `title varchar(200)`, `description text`, `price numeric(12,2) > 0`, `stock int >= 0`, `image_url varchar(1000) null`;
    - `status` CHECK `draft|pending_approval|published|dry_run|failed`;
    - `store_name varchar(40) null`, `store_product_id varchar(64) null`, `published_at null`, `error varchar(300) null`;
    - `updated_by_id`, timestamps.
  - `ListingIn` (DropShop's `ProductIn` rules: SKU pattern, name 1–200, description ≤ 5000, price > 0 with ≤ 2 decimals, stock 0–1,000,000, image http(s) only; `extra="forbid"`).
  - `ListingOut` = the row plus `store_url: str | None` (`{dropshop_web_url}/admin/products/{store_product_id}`).
  - `services.listings.suggestion(db, product) -> ListingIn` fills:
    - `sku = "DG-" + product.id.hex[:8].upper()`, `title = product.name`, `description = product.description or ""`;
    - `price` = the latest validation's selling price (else none: the caller must enter one), `stock = 0`, `image_url = None`.
  - `save_draft(db, product, data, actor) -> Listing` refuses (`ListingLocked`) while `pending_approval` or `published`, and resets `failed` or `dry_run` back to `draft`.
  - Routes:
    - `GET /api/v1/products/{id}/listing` (Reader) → `{"listing": ListingOut | null, "suggestion": ListingIn-like | null}`;
    - `PUT /api/v1/products/{id}/listing` (Writer) → `ListingOut`;
    - 409 `"This listing is waiting for approval or already in the shop"`; a duplicate SKU on another product → 409 `"Another listing uses this SKU"`.
  - Audit `listing.saved`.
- [ ] Step 1: Write failing tests:
  - `test_suggestion_from_product_and_validation`;
  - `test_save_and_edit_draft`;
  - `test_validation_rules` (parametrized like DropShop's);
  - `test_locked_while_pending_or_published`;
  - `test_viewer_cannot_save`;
  - `test_duplicate_sku_across_products_409`.
- [ ] Step 2: Run them. Expected: FAIL.
- [ ] Step 3: Implement (migration, model, service, routes).
- [ ] Step 4: Run all gates. Expected: pass.
- [ ] Step 5: Commit `feat(listings): listing drafts with suggestion and validation`.

### Task 3: Publish workflow (approval → dry run or a DropShop draft)

**Files:**
- Create: `backend/app/workflows/listing.py`, `backend/tests/integration/test_listing_workflow.py`.
- Modify:
  - `backend/app/workflows/runner.py`: `run_pipeline` becomes `run_workflow`, which builds the graph by `run.kind`; keep `run_pipeline` as an alias.
  - `backend/app/api/v1/workflows.py`: the decision resumes by kind.
  - `backend/app/api/v1/listings.py`: `POST /api/v1/products/{id}/listing/publish`.
  - The `workflow_runs.kind` values (CHECK in migration 0009 if one exists; otherwise model-level validation).

**Interfaces:**
- Consumes:
  - Task 1's `StoreAdapter` (`app.state.store`, may be None) and Task 2's `Listing`;
  - Phase 6's `approvals.*`, `record_pass`, `claim_run`, `lock_run`, `recover_orphaned_runs`.
- Produces:
  - Workflow kind `publish_listing`, action type `publish_listing`.
  - `build_listing_payload(db, product_id, *, settings) -> dict | None` = `{action, product_id, product_name, ready_approval_id, listing_id, sku, title, description, price, stock, image_url, store: "dropshop", store_url_base, writes: "live"|"dry_run"}`.
  - Graph: `request_approval` → `await_approval` (interrupt `waiting_for:"approval"`) → `execute`. In execute:
    1. The resume value is ignored.
    2. Re-read the approval: pending → wait; rejected → listing back to `draft`, outcome `rejected_by_admin`; stale → `draft`.
    3. Rebuild the payload; a different hash → `mark_stale`, listing back to `draft`, outcome `stale`.
    4. Product not ready → outcome `not_ready` (listing `draft`).
    5. `claim_execution` (once).
    6. If writes are `dry_run`: listing `dry_run`, approval outcome `"Dry run: DropShop was not called"`.
    7. Else `store.create_draft` → listing `published` with `store_product_id` and `published_at`, outcome `listed` or `already_in_store`.
    8. On `StoreError`: listing `failed`, `error = exc.message`, outcome `store_error`; the run fails with that message.
  - Audit `listing.published` or `listing.dry_run`, with the store product id and never the key.
  - `POST /api/v1/products/{id}/listing/publish` (Writer) → 202 run. It refuses with 409:
    - `"Approve the product first (it is not ready for listing)"`;
    - `"Save the listing first"`;
    - `"A publish request is already active for this product"`;
    - when the listing is locked.
    It sets the listing to `pending_approval`.
- [ ] Step 1: Write failing tests (FakeStore; the real graph with InMemorySaver):
  - `test_approve_live_creates_one_draft_in_store` (flags live; one `create_draft` call; listing published with the store id; approval executed);
  - `test_dry_run_never_calls_the_store`;
  - `test_listing_change_after_request_is_stale`;
  - `test_not_ready_at_execution_refuses`;
  - `test_reject_returns_listing_to_draft`;
  - `test_execution_is_idempotent_on_store_retry` (FakeStore already holds the SKU → `already_in_store`, no duplicate);
  - `test_store_errors_fail_cleanly` (unavailable, auth: listing failed, the error is fixed text, no key in the audit);
  - `test_publish_requires_ready_and_saved_listing`;
  - `test_only_one_active_publish_per_product`;
  - `test_operator_cannot_decide` (re-check via the Phase 6 endpoint).
- [ ] Step 2: Run them. Expected: FAIL.
- [ ] Step 3: Implement.
- [ ] Step 4: Run the whole backend suite (Phase 6 workflow tests must still pass). Expected: pass.
- [ ] Step 5: Commit `feat(listings): approval-gated publish to DropShop (dry run by default)`.

### Task 4: Dashboard: listing panel, store status, approvals

**Files:**
- Create: `frontend/components/listings/{ListingPanel,ListingPreview,listings.test}.tsx`.
- Modify: `frontend/components/products/ProductDetail.tsx`, `frontend/components/workflows/ApprovalsList.tsx` (render the `publish_listing` payload), `frontend/lib/types.ts`, `frontend/lib/server/allowlist.ts` and its test, the proxy (`PUT products/{id}/listing`).

**Interfaces:**
- Allowlist additions:
  - GET `store/status`, GET `products/{id}/listing`;
  - PUT `products/{id}/listing`;
  - POST `products/{id}/listing/publish`.
- ListingPanel, shown on the product page:
  1. A store status line: "DropShop connected (read and write) · Dry run: nothing is sent" / "Live: approved listings are created as drafts in DropShop" / "DropShop not connected: add DROPSHOP_API_KEY".
  2. A form prefilled from `suggestion`; client checks like DropShop's.
  3. A **preview** card (title, price, description, image, "Draft in DropShop").
  4. **Save draft**.
  5. **Request approval to publish**, enabled only when the product is ready for listing and the draft is saved.
  6. A status line: pending → link to Approvals; published → "In DropShop as a draft" plus a link to `store_url`; dry_run → "Approved (dry run): DropShop was not called"; failed → the error and "Try again".
- ApprovalsList: for `publish_listing` it shows the title, SKU, price, stock, store and writes mode ("Dry run" or "Live: creates a draft in DropShop").
- [ ] Step 1: Write failing tests:
  - `listings.test.tsx`: the prefill shows the suggestion; a bad price is blocked; save sends PUT once; request is disabled until ready; each status renders (pending / published link / dry run / failed + retry); the status line shows Dry run vs Live;
  - ApprovalsList shows publish_listing fields;
  - allowlist cases.
- [ ] Step 2: Run them. Expected: FAIL.
- [ ] Step 3: Implement.
- [ ] Step 4: Run lint, typecheck, vitest and build. Expected: pass.
- [ ] Step 5: Commit `feat(dashboard): listing panel with preview and approval-gated publish`.

### Task 5: Docs, live check, report

- **Docs:**
  - a README section "Listing products in DropShop (Phase 7b)": create a key in DropShop admin (Read and write), put `DROPSHOP_API_KEY` in `.env`, restart; dry run vs live (`EXTERNAL_WRITES_ENABLED=true`, `DRY_RUN=false`);
  - architecture decisions 62–65; threat model T37–T38;
  - `docs/phase-reports/phase-7b.md`; `memory.md`; `memory2.md`.
- **Live check** (both apps running; the key is created through the DropShop admin and passed to the DropGenius process by environment variable only, never written to `.env`):
  1. A product made ready via the Phase 6 workflow.
  2. Save a listing; request publish; the admin approves; with default flags → `dry_run`, and DropShop has no such SKU.
  3. Restart the backend with live flags (process env only); publish again → DropShop has the SKU as a **draft** (hidden from the storefront); the listing links to it.
  4. A second publish of the same SKU → `already_in_store`, still one product.
  5. A read-only key → a clear failure.
  6. Edit after the request → stale.

---
