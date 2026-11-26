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

## Tests

| Suite | Result |
|---|---|
| DropShop API (`pytest`, Docker running) | **63 passed** (config, health, admin auth, products, integration, store, a two-shopper race on the last unit, admin orders) |
| DropShop website (`vitest`) | **54 passed**. Lint, type check and build are clean |
| DropGenius (unchanged) | backend and dashboard still green in `scripts/check.ps1` |

## Files

- **Created:**
  - `shop/api/`: `pyproject.toml`, `alembic.ini`, migrations 0001–0004, the `dropshop/` package (config, db, security, models, schemas, deps, services, api) and `tests/`.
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

- Payments are test mode only. There are no customer accounts, no emails, and no automatic expiry of unpaid orders (an admin can cancel them).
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
