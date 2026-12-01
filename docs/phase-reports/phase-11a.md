# Phase 11a Report — Sales analytics

Branch `phase-11a-analytics`. Plan: `docs/superpowers/plans/2026-12-01-phase-11a-analytics.md`.

PRD Phase 11, first half: "Integrate order and campaign analytics. Add business reports." The second half (backups, security scans, runbooks, secrets and HTTPS, deployment and rollback, end-to-end, load and security tests) is Phase 11b.

## What was implemented

- **DropShop: an orders endpoint for analytics.** `GET /api/v1/integration/orders` needs a read key and returns no personal data: only status, money, country, times and items. It pages by `(updated_at, id)` with an opaque cursor and accepts `updated_since`.
- **DropGenius: a synced read copy.**
  - `list_orders()` in the DropShop adapter and the fake store. Read failures carry a fixed message: "Can't read orders from DropShop right now".
  - The tables `store_orders`, `store_order_items` and `store_sync_state` (migration 0012).
  - `POST /api/v1/analytics/sync` (admin or operator; audited) runs `services/store_sync.py`, an idempotent upsert with a watermark and a 5-minute overlap, at most 50 pages per sync. A store error rolls back the whole sync.
- **Reports** (`services/analytics.py`, `GET /api/v1/analytics/summary?days=`), per currency:
  - paid orders, revenue, average order, units, cancellations and cancel rate, pending orders;
  - the previous period and the change;
  - per product: units, revenue, landed cost (from the latest validation, with its date), and the estimated gross margin before fees, or "unknown";
  - paid orders by country;
  - marketing drafts per channel and status; ads are "not connected";
  - notes tagged fact or hypothesis.
- **Dashboard:** the **Analytics** page. It has a period selector (7, 30 or 90 days), KPI cards, a "What the numbers say" list (Fact or To check), a products table with margins labelled as estimates, marketing activity, countries, and a Sync button for admins and operators.

## Live verification

LIVE_CHECK

## Tests

| Suite | Result |
|---|---|
| Backend | TESTS_BACKEND: store orders 4, analytics maths 7, sync and summary 8 |
| DropShop API | TESTS_SHOP: integration orders 6 |
| Dashboard | TESTS_DASH: analytics page 4 |

## How to use it

README §17. **Once after pulling:** in `backend`, run `.\.venv\Scripts\python.exe -m alembic upgrade head` (migration 0012). A DropShop key in `.env` is needed (section 13); a read-only key is enough.

## Keys and accounts

The existing `DROPSHOP_API_KEY`. Nothing new.

## Known limitations

- **No ad data:** no ad platform is connected, so ad spend, clicks and return on ad spend can't be shown.
- **The margin is an estimate before fees,** from the latest validation's landed cost. It is not the real cost of each order (that would need supplier invoices).
- **Revenue is what DropShop charged,** which includes tax when your prices include tax. Refunds are not modelled; cancelled orders are excluded.
- **No conversion rate:** DropShop doesn't record visits.
- **Sync is manual** (one button). No schedule yet.

## Security and cost

- No personal data leaves DropShop; DropGenius never stores shopper details.
- Sync is read-only on the store, limited to admins and operators, and audited.
- No paid services.
