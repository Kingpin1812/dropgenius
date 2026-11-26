# Phase 7a Report — DropShop (our own shop)

Date: 2026-11-26 · Branch: `phase-7a-dropshop` · Plan: `docs/superpowers/plans/2026-11-25-phase-7a-dropshop.md` · Spec: owner decision 2026-11-25 ("create own ecommerce website … admin page … CRUD"; "cart and order with pretend payment"), `PRD.md` §15 Phase 7 (part 1 of 3), `CLAUDE.md`

## What was implemented

**DropShop** is a small shop that belongs to the owner. It replaces a paid WooCommerce store, so DropGenius has a real store to list products into (Phase 7b). It is a separate app with its own database (`dropshop`, in the existing Postgres container):

- **API** (`shop/api`, FastAPI, port 8020):
  - **Admin:** login (argon2, hashed session token, 12 h, at most 10 attempts per 15 min); products add, list, search, edit and delete; orders list, ship and cancel (stock goes back); API keys.
  - **Storefront:** published products, placing an order, viewing it and paying it (test mode). Each order has its own secret token.
  - **Integration** (for DropGenius): with an API key, read products, and with a read-and-write key create and update them (drafts by default). It can never delete. A duplicate SKU returns the existing product, so a retry is safe.
- **Website** (`shop/web`, Next.js, port 3100):
  - **Storefront:** product grid, product page, cart (kept in this browser only), checkout, order page with **Pay (test mode)**.
  - **Admin** (`/admin`): products, orders and API keys. A new key is shown once.
- **Scripts:** `scripts/start-dropshop.ps1` and `scripts/stop-dropshop.ps1`.

**Owner request met:** your own shop, with an admin area to add, view, edit and delete products, a cart, orders and a pretend payment, ready for DropGenius to connect to.

## Live verification (2026-11-26, this laptop)

Both apps were started with `scripts/start-dropshop.ps1`, driven like an admin and a shopper, then stopped with `scripts/stop-dropshop.ps1`. **Every check passed:**

| Check | Result |
|---|---|
| Admin login; Products, Orders, API keys pages | ✅ 200; session in an httpOnly cookie |
| Admin adds a published product (999.00, stock 3) | ✅ appears on the storefront |
| Shopper orders 2 | ✅ the page gets only the order id; the token stays in an httpOnly cookie |
| Another browser opens that order | ✅ **404** |
| Pay (test mode) | ✅ order **paid**; the page says so; stock **3 → 1** |
| Ordering 2 more | ✅ **409** "Only 1 left of …" |
| Admin ships the paid order; cancels a pending one | ✅ shipped; cancelled; stock back to 1 |
| Read-only API key | ✅ reads (scope, currency, lookup by SKU); writing gives **403** |
| Read-and-write key creates a product | ✅ **draft**, source "integration", hidden from shoppers; a retry with the same SKU returns the **same id** |
| Revoked key | ✅ **401** |
| Admin write from another site | ✅ **403** |
| Stop script | ✅ 0 servers left running; 0 server errors in the logs |

## Found and fixed during the work

- **`/ready` hung when the database was unreachable.** There was no connection timeout. It now answers 503 within 5 seconds.
- **"Newest first" could be ambiguous** inside one transaction (the same trap as Phase 5). Products, keys and orders record the clock time.
- **A double click on "Pay (test mode)" could pay twice** when the first answer was fast. The button now stays disabled after a successful payment.
- **The cart caused an extra render on every change** (React 19 lint). It now uses a proper external-store hook.
- **The stop script left the real servers running.** The venv's `python.exe` and `node` start the real server as a child process. It now stops the whole process tree.
- **Environment:** a new virtual environment's pip (23.1) could not get past the antivirus HTTPS check. It is upgraded with the backend's pip first; TLS checking stays on.

## Final review (fresh reviewer, whole branch)

Verdict before fixes: **ready after fixes**: 0 critical, 6 important, 12 minor. The reviewer confirmed these were sound:
- locked stock, including two cancels at once restocking only once;
- order tokens;
- order history after a product delete;
- the cookie and proxy layer;
- migrations matching the models.

**Fixed, each with a test that failed first:**
- **A read-and-write key could publish products, or change any product's price or stock.** Integration input now has no status (always draft), and a key may change only drafts it added.
- **Saving a product from an older copy put sold stock back.** Products now carry a version; a stale save is refused with "This product changed since you opened it. Reload and try again."
- **The duplicate-SKU race guard never ran**, so a truly simultaneous retry got a 500. The insert now happens inside the savepoint. Tested with two real database connections.
- **The order limit applied to the whole shop**, because every shopper arrives through the website. The website now forwards the shopper's address. Next.js fills it in from the connection.
- **Unpaid orders held stock forever.** They now expire after 30 minutes, and paying an expired order says so.
- **The stop script could stop unrelated programs** if a leftover process-id file matched reused ids. It now checks each process's start time too.
- **API validation errors echoed the input**, for example a too-long password. They no longer do.

**Deferred minors** (in the ledger and `memory.md`):
- a very large price gives a 500 on the order total;
- checkout validation messages are generic;
- the cart quantity select is wrong when stock is lower than the cart;
- no paging (cart 100, storefront 48, admin 200 products);
- error alerts appear behind open dialogs;
- some double-click guards use state instead of refs;
- the store body-size check counts characters, not bytes; login has no body limit;
- one cookie per order (an issue only after about 180 orders in one browser);
- the login limiter is per email only;
- `order_items` has no timestamps.

## Tests

| Suite | Result |
|---|---|
| DropShop API (`pytest`, Docker running) | **74 passed** (config, health, admin auth, products, integration, store, a two-shopper race on the last unit, admin orders) |
| DropShop website (`vitest`) | **56 passed**. Lint, type check and build are clean |
| DropGenius (unchanged) | backend and dashboard still green in `scripts/check.ps1` |

## Files

- **Created:**
  - `shop/api/`: `pyproject.toml`, `alembic.ini`, migrations 0001–0005, the `dropshop/` package (config, db, security, models, schemas, deps, services, api) and `tests/`.
  - `shop/web/`: the Next.js app (pages, server routes, components, lib, tests). Its `package.json` and lock file were copied from `frontend/`.
  - `scripts/start-dropshop.ps1`, `scripts/stop-dropshop.ps1`, `docs/phase-reports/phase-7a.md`.
- **Edited:**
  - `scripts/check.ps1` (shop API and shop website gates), `.env.example` (an optional DropShop block), `.gitignore`.
  - `README.md` (new §12; later sections renumbered), `docs/architecture.md` (decisions 57–60), `docs/threat-model.md` (T34–T36), `memory.md`, `memory2.md`.
- **Deleted:** none.

## How to use it

README §12: one-time setup, start and stop, and how to add products, take a test order and create an API key.

## Keys and accounts

**None needed for 7a.**

For **Phase 7b**, create a DropShop API key in **Admin → API keys** ("Read and write"), then copy it into DropGenius's `.env` when asked.

## Known limitations

- Payments are test mode only. There are no customer accounts and no emails. Unpaid orders expire after 30 minutes.
- The cart page prices at most the first 100 published products.
- Product images are links, not uploads.
- One shop currency (INR by default).
- Local only: no HTTPS or deployment yet (Phase 11).

## Security and cost

- No money moves and no payment data exists.
- Passwords use argon2. Session tokens, order tokens and API keys are random and stored only as hashes.
- The website keeps tokens in httpOnly, SameSite=Strict cookies and forwards only the calls it needs.
- No paid services.

## Next phase (not started)

**Phase 7b: DropGenius ↔ DropShop.** A store adapter in DropGenius:

1. Read-only health and product lookup.
2. Listing drafts with a preview.
3. An approval-gated create in DropShop as a **draft**, only for products that are **ready for listing**.
