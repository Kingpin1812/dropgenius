# Phase 11a — Sales analytics: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** DropGenius reads the orders from DropShop (without personal data), keeps a synced read copy, and shows sales reports that deterministic code computes: orders, revenue, average order value, cancellations, units and estimated contribution per product, and marketing activity. Every number says where it came from and when.

**Architecture:**
- **DropShop:** a new read-only integration endpoint `GET /api/integration/orders`. It needs the `read` key scope and returns no name, email or address.
- **DropGenius:**
  - `StoreAdapter.list_orders()`;
  - a `store_orders` / `store_order_items` read copy (migration 0012), synced idempotently by store order id;
  - `app/services/analytics.py`, which computes the numbers with Decimal;
  - `/api/v1/analytics/*` routes;
  - a dashboard **Analytics** page.
- **No AI decides or computes any number.** Explanations are fixed, data-backed sentences, labelled as facts or as hypotheses (CLAUDE.md §5.6).

**Spec:** `PRD.md` §15 Phase 11 ("Integrate order and campaign analytics. Add business reports."), `CLAUDE.md` §5.6 Sales Analytics Agent, §10 (money as Decimal, UTC), §9 (no unnecessary personal data).

## Global constraints

- **No personal data crosses into DropGenius.** No customer name, email, address, postal code or order token. The country stays, for an "orders by country" breakdown.
- Money is `Decimal` and is never mixed across currencies. Reports are per currency.
- Revenue counts `paid` and `shipped` orders only. `pending` orders are not revenue. `cancelled` orders are counted separately.
- **Estimated gross margin (before fees)** = line revenue − quantity × `landed_cost` from the product's latest validation (`ProductValidation.results`). When there is no validation, or it has no landed cost, the margin is "unknown", never 0. (Revenue in DropShop includes tax when prices include tax; the report says so.)
- **Campaigns:** DropGenius has no ad platform connection, so "campaign analytics" are marketing drafts per channel and their review status. Ad spend and clicks are shown as "not connected".
- The store copy is a cache of DropShop. DropShop stays the source of truth: sync replaces DropGenius's copy of a changed order, and it never writes to DropShop.
- Tests use `dropgenius_test` and `dropshop_test`, one suite at a time.

## Tasks (summary)

1. **DropShop orders read endpoint.**
   - `GET /api/integration/orders?updated_since=<ISO>&limit=<1..200>&cursor=<opaque>`, ordered by `(updated_at, id)`.
   - The response is `{orders: [...], next_cursor}`. Each order has id, status, currency, total, country, created/paid/shipped/cancelled timestamps, `updated_at`, and items (`product_id`, `sku`, `name`, `unit_price`, `quantity`, `line_total`).
   - It needs the read scope. Tests: no personal data in the response, pagination, scope, filtering.
2. **The DropGenius adapter and the synced copy.**
   - `list_orders()` in `DropShopAdapter` and `FakeStore`.
   - Models `StoreOrder` and `StoreOrderItem` (migration 0012).
   - `services/store_sync.py`: `sync_orders(db, store)` with an upsert by `(store_name, store_order_id)`, items replaced per order, a watermark in a `store_sync_state` row, and a 5-minute overlap.
   - `POST /api/v1/analytics/sync` (admin or operator; audited, with counts).
   - Tests: idempotency, status changes, store errors become fixed messages, and the watermark.
3. **Reports** (`services/analytics.py`, `GET /api/v1/analytics/summary?days=7|30|90`).
   - Per currency: paid orders, revenue, average order value, units, cancelled count and rate. The previous period is shown for comparison.
   - Per product: units, revenue, landed cost (its source and date), estimated gross margin or "unknown".
   - Orders by country.
   - Marketing drafts per channel (`draft`/`approved`/`rejected`).
   - Data freshness (last sync).
   - Fixed "notes", each tagged `fact` or `hypothesis`, for example "Revenue rose 40% vs the previous 30 days (fact)". A dropped estimated margin, for example, is a `hypothesis` that suggests a check.
   - Tests: exact Decimal sums, currencies never mixed, pending excluded, unknown costs, period boundaries in UTC.
4. **Dashboard "Analytics" page:**
   - KPIs, a per-product table, a countries table and marketing activity;
   - a "Sync orders from DropShop" button (admins and operators);
   - the last sync time;
   - every estimated value marked "estimate";
   - the allowlist updated.
5. **Live check and docs.**
   - Live check: place test-mode orders in DropShop (paid, shipped, one cancelled, one pending) for a product DropGenius listed, sync, and compare the summary with numbers worked out by hand.
   - Docs: README section, decisions 87–89, threats T53–T54, phase report.

## Review focus

1. Personal data leaking into DropGenius through the integration endpoint or the logs.
2. Money summed across currencies, or as floats.
3. Pending orders counted as revenue, or cancelled orders after payment double-counted.
4. Re-syncing duplicating orders or items, or losing a status change.
5. "Unknown" cost shown as a 0 margin.
