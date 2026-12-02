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

2026-12-01, this laptop. DropShop ran on 8020 with a read-only key, DropGenius on 8010, both on the dev databases, after the merge to main.

Test orders for a published DropShop product (`DG11A-…`, ₹999): 2 units paid; 1 unit paid and shipped; 1 unit paid then cancelled; 1 left unpaid. DropGenius had a product with a real validation (landed cost ₹370.00, prices include 18% tax) and a listing under the same SKU.

| Check | Result |
|---|---|
| First sync | fetched 9, created 9 (it includes orders from earlier phase checks) |
| Second sync | created 0, updated 0, **unchanged 4** |
| Product revenue | **2997.00** = 3 × 999 (hand maths: 2997.00) |
| Revenue without tax | **2539.83** = 2997 / 1.18 (hand maths: 2539.83) |
| Estimated gross margin | **1429.83** = 2539.83 − 3 × 370.00 (hand maths: 1429.83), 56.3% |
| Cancellations | 1 cancelled after payment; 2 older unpaid checkouts reported as "expired without payment", not as cancellations |
| Notes | facts only (revenue, expired checkouts, top product, unknown margins of older test products without a DropGenius listing); no advice, because there were too few orders |
| Personal data in DropShop's orders answer | **none** (buyer name, email and address absent) |
| Errors / servers left running | 0 / 0 |

## Final review (fresh reviewer, whole branch)

Verdict: **with fixes**. 0 critical, 3 important, 13 minor. All 3 important findings are fixed:

1. **The margin included tax, unlike the validation it takes its cost from.** On ₹999 with 18% tax and a ₹600 cost it showed 39.9% instead of 29.1%. The margin now uses revenue without tax, with the validation's own tax settings, and an unknown tax rate means an unknown margin. The revenue note says plainly that revenue includes tax and margins don't.
2. **Expired unpaid checkouts were counted as cancellations** and triggered "check delivery times" advice. Cancellations now mean cancelled after payment. Expired checkouts are shown apart, as a fact, and advice needs at least 5 orders.
3. **The SKU → listing → latest validation path was untested.** A database test now covers a real validation, "the newest validation wins" and "another currency means unknown".

Minors fixed:
- the top product is shown per currency;
- order-read errors have their own messages, never "refused the listing";
- dates without a time zone, odd currencies and over-long ids are rejected as an "unexpected answer";
- the first sync can't race (insert … on conflict do nothing, then a lock);
- re-reads in the overlap window count as "unchanged";
- an index on `ordered_at`;
- the unknown-margin reason is shown;
- the cost source and date are shown;
- "Sync again" appears when a sync stopped at its page limit;
- wording: "unchanged", "1 paid order", "Previous N days", rounding half up;
- note keys are unique.

Minors left, with the reason:
- **The sync is one transaction, with the state row locked across store calls.** Syncs are short and manual at this shop's size; a failed sync keeps nothing, so it can simply be retried.
- **Summary and sync state are per store name.** Pointing DropGenius at a different DropShop database needs the copy cleared first. This is noted here; there is a single shop today.
- **Cost lookups are one query per sold SKU.** Fine at this size.

## Tests

| Suite | Result |
|---|---|
| Backend (main, after the merge) | **879** passed: store orders 6, analytics maths 11, sync and summary 9, plus everything before |
| DropShop API | **80** (integration orders 6 new) |
| Dashboard | **254** (analytics page 4); DropShop website 56 unchanged. One dashboard test timed out once under heavy CPU load and passed on a rerun |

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
