# Phase 7a — DropShop (our own shop) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A small, separate e-commerce app the owner controls: a storefront with cart, checkout and a pretend ("test mode") payment, an `/admin` area with products CRUD, orders and API keys, and an integration API that DropGenius will use in Phase 7b.

**Architecture:** Two new apps in `shop/`, independent of DropGenius:
- `shop/api`: a FastAPI modular monolith (package `dropshop`, port **8020**) with its own PostgreSQL database `dropshop` in the existing Postgres container.
- `shop/web`: a Next.js app (port **3100**). Its server talks to the API; the browser never sees tokens. Admin requests go through an allow-listed proxy (as in the DropGenius dashboard).

DropGenius is not changed in 7a.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy 2 (sync) + psycopg 3, Alembic, Pydantic v2, argon2-cffi, pytest. These are the same pinned versions as `backend/requirements-lock.txt`, installed with `-c` on that file. Next.js 16.4.5, React 19.3.1, TypeScript 5.9.3, Tailwind 4.3.5 and Vitest 5.1.0, with the same versions as `frontend/package.json`.

**Spec:**
- The owner's request (2026-11-25): "create own ecommerce website … admin page … CRUD … dropgenius works"; "cart and order with pretend payment"; "just dive in".
- Decisions recorded in `memory2.md` (OWNER DECISION, 2026-11-25).
- `CLAUDE.md` §3, §9, §10, §12, §14–16.
- `PRD.md` §15 Phase 7 (this is part 7a of 3).

## Global Constraints

- **Money:** `Decimal` only, `NUMERIC(12,2)` in the database, sent as strings with 2 decimals (`"999.00"`). One shop-wide currency, `DROPSHOP_CURRENCY` (default `INR`, 3 uppercase letters); products have no currency column.
- **Timestamps:** UTC (`timestamptz`); `created_at` and `updated_at` on every business table.
- **Schema:** every schema change is an Alembic migration under `shop/api/migrations/versions/`.
- **Databases:** development uses `dropshop`; tests use `dropshop_test`, created and reset by the test fixture. Tests never touch `dropshop`, `dropgenius` or `dropgenius_test`.
- **Configuration:** the database URL is built from the existing `.env` keys `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_PORT` (host `127.0.0.1`), plus `DROPSHOP_DB_NAME` (default `dropshop`). The owner adds no new secret. New optional keys go into `.env.example` with placeholders only.
- **Secrets:** passwords use argon2 (copy `backend/app/core/security.py`'s `hash_password`/`verify_password`/`DUMMY_PASSWORD_HASH`). Session tokens, order tokens and API keys are random (`secrets.token_urlsafe(32)`), and only their SHA-256 is stored. API keys look like `dsk_<token>`; only the first 12 characters are shown after creation.
- **Payment:** test mode only. There are no card, bank or payment-detail fields anywhere (API, database or UI). The UI says "Test mode — no money moves".
- **Prices come only from the database.** Order lines snapshot `sku`, `name` and `unit_price` at order time; the client never sends prices.
- **Stock:** order creation locks the products (`SELECT … FOR UPDATE`, ordered by id), checks `stock >= quantity`, decrements, and inserts in one transaction. Cancelling a pending or paid order restocks the items whose product still exists.
- **Statuses:** product `draft` | `published`. Order `pending` → `paid` → `shipped`; `pending` or `paid` → `cancelled`. Enforced by CHECK constraints and the service.
- **Ports bind to 127.0.0.1:** API 8020, web 3100. Never use 8000 (another project) or 8010/3000 (DropGenius).
- **Errors:** FastAPI `{"detail": ...}`. Conflicts that DropGenius must act on use `{"detail": {"code": "...", "message": "...", ...}}`. Error text never echoes user-supplied values.
- **Gates:**
  - `shop/api`: `ruff check .`, `ruff format --check .`, `mypy dropshop` (strict), `pytest`.
  - `shop/web`: `lint`, `typecheck`, `test`, `build`.
  - All of these are added to `scripts/check.ps1`.

## Review Focus

1. **Two shoppers buy the last unit at the same moment.** Exactly one order succeeds; the other gets 409 "Only 0 left of <name>"; stock never goes negative. Test: `test_concurrent_orders_never_oversell` (Task 5).
2. **Someone guesses or changes an order id in the URL.** Without that order's token they get 404 (not 403, so nothing reveals that the order exists), and cannot pay it. Test: `test_order_needs_its_token` (Task 5).
3. **An admin deletes a product that past orders contain.** The orders still show the snapshotted name, SKU and price; the delete succeeds. Test: `test_delete_product_keeps_order_history` (Task 6).
4. **The same create call arrives twice (a DropGenius retry).** The second call gets 409 `duplicate_sku` with the existing product's id, and no second product is created. Test: `test_create_duplicate_sku_returns_existing_id` (Task 4).
5. **The cart in the browser holds a product that was unpublished or deleted, or a quantity above stock.** Checkout refuses with a clear message naming the product; nothing is charged or reserved. Test: `test_order_refuses_unpublished_or_missing_product` (Task 5); the cart page shows the server message (Task 7).

---

## File Structure

```text
shop/
├── api/
│   ├── pyproject.toml              package "dropshop"; ruff/mypy/pytest config (same rules as backend)
│   ├── alembic.ini
│   ├── migrations/env.py, versions/0001_admins.py, 0002_products.py, 0003_api_keys.py, 0004_orders.py
│   ├── dropshop/
│   │   ├── main.py                 create_app(settings) -> FastAPI; /health, /ready; routers
│   │   ├── config.py               Settings (env prefix DROPSHOP_, plus POSTGRES_*)
│   │   ├── db.py                   make_engine, make_session_factory
│   │   ├── security.py             hashing helpers (copied from the backend)
│   │   ├── cli.py                  create-db, create-admin
│   │   ├── deps.py                 get_db, current_admin, integration_key(scope)
│   │   ├── models.py               Admin, AdminSession, Product, ApiKey, Order, OrderItem
│   │   ├── schemas.py              Pydantic request/response models
│   │   ├── services/{auth,products,api_keys,orders}.py
│   │   └── api/{admin_auth,admin_products,admin_orders,admin_api_keys,store,integration}.py
│   └── tests/{conftest.py, test_*.py}
└── web/
    ├── package.json                dropshop-web; same versions as frontend/
    ├── app/
    │   ├── (store)/page.tsx, products/[id]/page.tsx, cart/page.tsx, checkout/page.tsx, orders/[id]/page.tsx
    │   ├── admin/login/page.tsx, admin/(panel)/layout.tsx, products/page.tsx, products/new/page.tsx,
    │   │   products/[id]/page.tsx, orders/page.tsx, orders/[id]/page.tsx, api-keys/page.tsx
    │   └── api/
    │       ├── admin/login/route.ts, admin/logout/route.ts, admin/[...path]/route.ts
    │       └── store/orders/route.ts, store/orders/[id]/pay/route.ts
    ├── lib/{cart.ts, money.ts, types.ts, ui.ts, server/{api.ts, origin.ts, allowlist.ts, session.ts}}
    └── components/{store/*, admin/*}
scripts/check.ps1                   + shop api and shop web gates
scripts/start-dropshop.ps1          start API (8020) + web (3100) for local use
```

---

### Task 1: DropShop API skeleton, database and test fixtures

**Files:**
- Create: `shop/api/pyproject.toml`, `shop/api/alembic.ini`, `shop/api/migrations/env.py`, `shop/api/migrations/script.py.mako`, `shop/api/dropshop/{__init__,main,config,db,security,cli}.py`, `shop/api/tests/{__init__,conftest}.py`, `shop/api/tests/test_health.py`, `shop/api/tests/test_config.py`.
- Modify: `scripts/check.ps1` (add a shop API block after the backend block, same step pattern, working directory `shop/api`, `$py = .\.venv\Scripts\python.exe`, mypy target `dropshop`); `.env.example` (add a commented `# DropShop` block with `DROPSHOP_DB_NAME=dropshop` and `DROPSHOP_CURRENCY=INR`); `.gitignore` if `shop/api/.venv` is not already covered.

**Interfaces:**
- Produces:
  - `Settings` with these fields:
    - `env: Literal["development","test"] = "development"`
    - `postgres_user: str = "dropgenius"`, `postgres_password: SecretStr`, `postgres_port: int = 5432`, `db_name: str = "dropshop"`
    - `currency: str = "INR"`
    - `admin_session_hours: int = 12`
    - `property database_url -> str`, giving `postgresql+psycopg://user:pw@127.0.0.1:port/db_name`, with the password URL-quoted
  - Env names: `DROPSHOP_DB_NAME`, `DROPSHOP_CURRENCY`, `DROPSHOP_ENV`, `DROPSHOP_ADMIN_SESSION_HOURS`. The `POSTGRES_*` keys are read unprefixed, through `validation_alias`. The env file is the repo-root `.env` (`Path(__file__).resolve().parents[3] / ".env"`).
  - `get_settings()` is cached.
  - `create_app(settings: Settings | None = None) -> FastAPI`, with `app.state.session_factory` and `app.state.settings`.
  - `dropshop.db.make_engine(url)` (with `pool_pre_ping=True, hide_parameters=True`) and `make_session_factory(engine)`.
  - Test fixtures in `conftest.py` (same approach as `backend/tests/db_fixtures.py`):
    - `test_database_url`: creates `dropshop_test` and runs downgrade base + upgrade head; skips locally or fails with `REQUIRE_SERVICES=1` when Postgres is down;
    - `db_session` (rollback per test);
    - `client` (TestClient whose `get_db` is overridden to `db_session`).
  - CLI: `python -m dropshop.cli create-db` creates the `dropshop` database when it is missing (maintenance DB `postgres`) and prints `Database dropshop ready`.

- [ ] **Step 1:** Create `shop/api/pyproject.toml`:
  - dependencies: fastapi, uvicorn[standard], pydantic-settings, psycopg[binary], sqlalchemy, alembic, argon2-cffi, email-validator;
  - dev: pytest, ruff, mypy;
  - copy ruff and mypy settings from `backend/pyproject.toml`;
  - pytest marker `integration`.

  Then create the venv and install with the backend's pinned versions:

  Run (from `shop/api`): `py -3.11 -m venv .venv; .\.venv\Scripts\python.exe -m pip install -c ..\..\backend\requirements-lock.txt -e ".[dev]"`
  Expected: installs with no version newer than the lock.
- [ ] **Step 2: Write failing tests.**
  - `test_config.py`:
    - `test_database_url_is_built_from_postgres_settings`: `Settings(_env_file=None, postgres_password="p@ss", db_name="dropshop")`, then `database_url == "postgresql+psycopg://dropgenius:p%40ss@127.0.0.1:5432/dropshop"`;
    - `test_currency_must_be_three_capitals` (`"inr"` → ValidationError).
  - `test_health.py`:
    - `test_health` (`GET /health` → 200 `{"status":"ok"}`);
    - `test_ready_reports_database` (integration: `GET /ready` → 200 `{"status":"ready","checks":{"postgres":"ok"}}`).
- [ ] **Step 3:** Run `.\.venv\Scripts\python.exe -m pytest -q`. Expected: FAIL (module `dropshop` has no `config`).
- [ ] **Step 4:** Implement `config.py`, `db.py`, `security.py` (copied), `main.py` (with `/health` and `/ready`; ready runs `SELECT 1` and answers 503 `{"status":"not_ready","checks":{"postgres":"unavailable"}}` on error), `cli.py` (`create-db`), Alembic `env.py` (URL from `get_settings().database_url` unless set in config), and `conftest.py`.
- [ ] **Step 5:** Run `.\.venv\Scripts\python.exe -m pytest -q`, then `ruff check .`, `ruff format --check .`, `mypy dropshop`. Expected: all pass.
- [ ] **Step 6:** Run `.\.venv\Scripts\python.exe -m dropshop.cli create-db`. Expected: `Database dropshop ready`.
- [ ] **Step 7: Commit** `feat(dropshop): API skeleton, settings, database and test fixtures`.

### Task 2: Admin accounts and login

**Files:**
- Create: `migrations/versions/0001_admins.py`, `dropshop/models.py` (Admin, AdminSession), `dropshop/services/auth.py`, `dropshop/deps.py`, `dropshop/api/admin_auth.py`, `tests/test_admin_auth.py`.
- Modify: `dropshop/cli.py` (`create-admin`), `dropshop/main.py` (router).

**Interfaces:**
- Produces:
  - Tables:
    - `admins(id uuid pk, email citext-like unique lower-cased, password_hash, created_at, updated_at)`;
    - `admin_sessions(id, admin_id fk cascade, token_hash unique, expires_at, revoked_at null, created_at)`.
  - `services.auth.login(db, email, password, *, settings) -> tuple[str, datetime]`, which raises `InvalidCredentials`.
  - `logout(db, token)`.
  - `resolve_admin(db, token) -> Admin | None`.
  - `deps.current_admin` → `Admin`, else 401 `{"detail":"Not authenticated"}` with `WWW-Authenticate: Bearer`.
  - Routes:
    - `POST /api/v1/admin/login` takes `{email, password}` and returns 200 `{"token","expires_at"}`, or 401 `"Wrong email or password"`;
    - `POST /api/v1/admin/logout` returns 204;
    - `GET /api/v1/admin/me` returns `{"email"}`.
  - Login rate limit: at most 10 attempts per email per 15 minutes, in memory (a small `dict[str, deque[float]]` guarded by a lock in `services/auth.py`); then 429 `"Too many attempts. Wait 15 minutes."`.
  - CLI: `python -m dropshop.cli create-admin --email X` asks for the password twice with `getpass` (minimum 12 characters), and prints `Admin X created`. An existing email prints `Admin X already exists` and exits with 1.

- [ ] **Step 1: Write failing tests** in `test_admin_auth.py` (integration):
  - `test_login_me_logout` (login → `me` gives the email → logout → `me` gives 401);
  - `test_wrong_password_and_unknown_email_look_the_same` (both give 401 with the same detail);
  - `test_session_expires` (move `expires_at` into the past → 401);
  - `test_login_rate_limited_after_10` (11th attempt → 429);
  - `test_only_hash_is_stored` (the token string is not in `admin_sessions.token_hash`; `hash_token(token)` is).
- [ ] **Step 2:** Run `pytest tests/test_admin_auth.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement the migration, models, service, deps, routes and CLI command.
- [ ] **Step 4:** Run `pytest -q` and the lint, format and mypy gates. Expected: pass.
- [ ] **Step 5: Commit** `feat(dropshop): admin accounts, login sessions and create-admin`.

### Task 3: Products and admin CRUD

**Files:**
- Create: `migrations/versions/0002_products.py`, `dropshop/services/products.py`, `dropshop/api/admin_products.py`, `tests/test_admin_products.py`.
- Modify: `dropshop/models.py` (Product), `dropshop/schemas.py`, `dropshop/main.py`.

**Interfaces:**
- Produces:
  - Table `products`:
    - `id uuid pk`
    - `sku varchar(64) UNIQUE NOT NULL`
    - `name varchar(200)`
    - `description text NOT NULL default ''`
    - `price numeric(12,2) CHECK (price > 0)`
    - `stock int CHECK (stock >= 0)`
    - `status varchar(16) CHECK (status IN ('draft','published')) default 'draft'`
    - `image_url varchar(1000) null`
    - `source varchar(16) CHECK (source IN ('admin','integration')) default 'admin'`
    - `created_at`, `updated_at`
    - an index on `(status, created_at)`.
  - `schemas.ProductIn`:
    - `sku`: `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`
    - `name`: 1–200 after strip
    - `description`: ≤ 5000
    - `price`: Decimal > 0, ≤ 9999999999.99, at most 2 places
    - `stock`: 0–1_000_000
    - `status`: `Literal["draft","published"] = "draft"`
    - `image_url`: http(s) only, ≤ 1000, or null
    - `extra="forbid"`
  - `ProductOut` = all columns, with `price` as a string with 2 decimals and `currency` from settings.
  - `services.products`:
    - `create_product(db, data: ProductIn, *, source: str) -> Product`, which raises `DuplicateSku(existing_id: uuid.UUID)`;
    - `update_product(db, product, data: ProductIn) -> Product`, also raises `DuplicateSku`;
    - `list_products(db, *, status: str | None, q: str | None, limit: int, offset: int) -> list[Product]` (newest first; `q` matches name or sku with ILIKE, wildcards escaped);
    - `get_product(db, id) -> Product | None`;
    - `delete_product(db, product)`.
  - Admin routes (all need `current_admin`):
    - `GET /api/v1/admin/products?status=&q=&limit=50&offset=0`;
    - `POST` → 201;
    - `GET /{id}`;
    - `PUT /{id}` (full replace);
    - `DELETE /{id}` → 204;
    - 404 `"Product not found"`;
    - a duplicate SKU gives 409 `{"detail":{"code":"duplicate_sku","message":"A product with this SKU already exists","product_id":"<id>"}}`.

- [ ] **Step 1: Write failing tests** in `test_admin_products.py`:
  - `test_crud_round_trip`: create `{"sku":"FAN-001","name":"Neck fan","price":"999.00","stock":5}` → 201 with `status` `"draft"`, `price` `"999.00"` and `currency` `"INR"`; then get, update the price to `"899.50"`, list, delete → 204 → get gives 404.
  - `test_duplicate_sku_409_with_existing_id`.
  - `test_validation`: price `"0"`, `"1.234"` or `"-1"` → 422; sku `"bad sku!"` → 422; image `"javascript:alert(1)"` → 422; an unknown field → 422.
  - `test_requires_admin`: no token → 401.
  - `test_search_escapes_wildcards`: `q="%"` matches only names containing `%`.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement the migration, model, schemas, service and routes. Catch the unique violation on `sku` (`IntegrityError` with constraint name `uq_products_sku`) and look up the existing id.
- [ ] **Step 4:** Run all the gates. Expected: pass.
- [ ] **Step 5: Commit** `feat(dropshop): products with admin CRUD`.

### Task 4: API keys and the integration API (what DropGenius will call)

**Files:**
- Create: `migrations/versions/0003_api_keys.py`, `dropshop/services/api_keys.py`, `dropshop/api/admin_api_keys.py`, `dropshop/api/integration.py`, `tests/test_integration_api.py`.
- Modify: `models.py` (ApiKey), `schemas.py`, `deps.py`, `main.py`.

**Interfaces:**
- Produces:
  - Table `api_keys`:
    - `id`
    - `name varchar(100)`
    - `prefix varchar(12)`
    - `key_hash unique`
    - `scope CHECK IN ('read','read_write')`
    - `created_at`, `last_used_at null`, `revoked_at null`.
  - `services.api_keys.create_key(db, name, scope) -> tuple[ApiKey, str]` returns the full key once, as `dsk_` + `token_urlsafe(32)`.
  - `resolve_key(db, raw) -> ApiKey | None` returns only non-revoked keys and updates `last_used_at`.
  - `revoke(db, key)`.
  - `deps.integration_key(required: Literal["read","read_write"])` is a dependency factory:
    - no key or an unknown key → 401 `"Invalid API key"`;
    - a `read` key on a write route → 403 `"This API key is read-only"`.
  - Admin routes:
    - `GET /api/v1/admin/api-keys` returns a list of `{id, name, prefix, scope, created_at, last_used_at, revoked_at}`;
    - `POST` with `{name, scope}` → 201 `{..., "key": "dsk_…"}` (the only time the key is shown);
    - `DELETE /{id}` → 204 (revoke).
  - Integration routes (header `Authorization: Bearer dsk_…`):
    - `GET /api/v1/integration/me` → `{"name","scope","currency"}`;
    - `GET /api/v1/integration/products?sku=&limit=50&offset=0` (any status) and `GET /api/v1/integration/products/{id}`, with a `read` key;
    - `POST /api/v1/integration/products` with `ProductIn`, stored with `source='integration'`, and `PUT /api/v1/integration/products/{id}`, with a `read_write` key;
    - the same 409 `duplicate_sku` body as Task 3.
  - Integration calls cannot delete.

- [ ] **Step 1: Write failing tests** in `test_integration_api.py`:
  - `test_key_shown_once_and_hashed`: the create response has `key` starting with `dsk_`; the list has no `key`; the database holds only the hash.
  - `test_read_key_can_read_not_write`: GET 200; POST 403.
  - `test_revoked_key_refused`: 401.
  - `test_create_duplicate_sku_returns_existing_id`: the second POST with the same sku gives 409 with the first product's id, and the product count stays 1.
  - `test_integration_create_defaults_to_draft_and_marks_source`: `status` is `"draft"` and `source` is `"integration"`.
  - `test_me_reports_scope_and_currency`.
  - `test_admin_token_is_not_an_api_key` (an admin session token on integration routes → 401) and `test_api_key_is_not_an_admin_token` (a `dsk_` key on admin routes → 401).
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run all the gates. Expected: pass.
- [ ] **Step 5: Commit** `feat(dropshop): API keys and integration products API`.

### Task 5: Storefront catalog, orders and test-mode payment

**Files:**
- Create: `migrations/versions/0004_orders.py`, `dropshop/services/orders.py`, `dropshop/api/store.py`, `tests/test_store.py`, `tests/test_concurrency.py`.
- Modify: `models.py` (Order, OrderItem), `schemas.py`, `main.py`.

**Interfaces:**
- Produces:
  - Table `orders`:
    - `id uuid`
    - `token_hash`
    - `status CHECK IN ('pending','paid','shipped','cancelled')`
    - `customer_name varchar(120)`, `email varchar(254)`
    - `address_line varchar(300)`, `city varchar(100)`, `postal_code varchar(20)`, `country varchar(2)`
    - `currency char(3)`, `total numeric(12,2)`
    - `paid_at`, `shipped_at`, `cancelled_at` (null)
    - `created_at`, `updated_at`
    - an index on `(status, created_at)`.
  - Table `order_items`:
    - `id`, `order_id fk cascade`
    - `product_id fk products ON DELETE SET NULL null`
    - `sku`, `name`, `unit_price numeric(12,2)`
    - `quantity int CHECK 1..10`, `line_total numeric(12,2)`.
  - `schemas.OrderIn`:
    - `items`: 1–20 entries of `{product_id: UUID, quantity: 1..10}`; duplicates are merged and must still be ≤ 10;
    - `customer`: `{name 1–120, email EmailStr, address_line 1–300, city 1–100, postal_code ^[A-Za-z0-9 -]{3,10}$, country ^[A-Z]{2}$}`;
    - `extra="forbid"`.
  - `services.orders`:
    - `place_order(db, data: OrderIn, *, currency: str) -> tuple[Order, str]`. It raises `OutOfStock(name: str, available: int)` and `NotAvailable(name: str | None)`. The algorithm is in Global Constraints (Stock).
    - `pay(db, order) -> Order`: pending → paid with `paid_at`; already paid → unchanged (idempotent); cancelled or shipped → `InvalidTransition`.
    - `get_by_token(db, order_id, token) -> Order | None` compares hashes.
  - Public routes (no login):
    - `GET /api/v1/store/products?limit=24&offset=0` and `GET /api/v1/store/products/{id}` show **published only** (a draft gives 404), with fields `{id, name, description, price, currency, stock, image_url}`;
    - `POST /api/v1/store/orders` → 201 `{"order": OrderOut, "token": "<raw>"}`;
    - `GET /api/v1/store/orders/{id}` with header `X-Order-Token` → `OrderOut`, else 404 `"Order not found"`;
    - `POST /api/v1/store/orders/{id}/pay` with the same header → `OrderOut`; 409 `"This order can no longer be paid"`.
  - 409 bodies for ordering:
    - `{"detail":{"code":"out_of_stock","message":"Only 2 left of Neck fan"}}`;
    - `{"detail":{"code":"not_available","message":"Neck fan is no longer available"}}` (name null → `"A product in your cart is no longer available"`).
  - `OrderOut` = `{id, status, currency, total, items:[{sku,name,unit_price,quantity,line_total}], customer_name, email, address_line, city, postal_code, country, created_at, paid_at, shipped_at, cancelled_at}`.
  - Order creation rate limit: 10 per minute per client address (in memory) → 429.

- [ ] **Step 1: Write failing tests** in `test_store.py`:
  - `test_catalog_shows_published_only`.
  - `test_place_order_snapshots_prices_and_decrements_stock`: product price `"999.00"`, stock 5; order quantity 2 → `total` `"1998.00"`, the item's `unit_price` `"999.00"`, stock 3; a later price change does not alter the order.
  - `test_client_cannot_send_prices`: an item with `"price"` → 422.
  - `test_out_of_stock_409_and_nothing_reserved`: stock 1, quantity 2 → 409 `out_of_stock`, "Only 1 left of …"; stock still 1; no order row.
  - `test_order_refuses_unpublished_or_missing_product` (draft → `not_available` naming the product; random uuid → `not_available` with the generic message).
  - `test_order_needs_its_token`: a wrong or missing token gives 404 on GET and on pay.
  - `test_pay_test_mode`: pending → paid with `paid_at` set; paying again → 200, still paid.
  - `test_no_payment_fields_exist`: `OrderOut` and `OrderIn` have no field containing `card`, `cvv`, `iban` or `account`.

  In `test_concurrency.py` (two real connections from the engine, not the rollback session; clean up the rows it creates):
  - `test_concurrent_orders_never_oversell`: stock 1; two threads place an order for 1 at once → exactly one 201 result and one OutOfStock; final stock 0.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run all the gates. Expected: pass.
- [ ] **Step 5: Commit** `feat(dropshop): storefront catalog, orders and test-mode payment`.

### Task 6: Admin orders (view, ship, cancel with restock)

**Files:**
- Create: `dropshop/api/admin_orders.py`, `tests/test_admin_orders.py`.
- Modify: `services/orders.py`, `main.py`.

**Interfaces:**
- Consumes: `Order`, `OrderItem` and `pay` from Task 5.
- Produces:
  - `services.orders.ship(db, order)`: paid → shipped.
  - `cancel(db, order)`: pending or paid → cancelled, restocking each item whose `product_id` is not null (lock those products first).
  - Both raise `InvalidTransition`.
  - `list_orders(db, *, status, limit, offset)`, newest first.
  - Routes (admin):
    - `GET /api/v1/admin/orders?status=&limit=50&offset=0`;
    - `GET /api/v1/admin/orders/{id}`;
    - `POST /api/v1/admin/orders/{id}/ship`;
    - `POST /api/v1/admin/orders/{id}/cancel`;
    - 409 `"Cannot ship an order that is not paid"` / `"Cannot cancel a shipped or cancelled order"`.

- [ ] **Step 1: Write failing tests** in `test_admin_orders.py`:
  - `test_ship_only_paid`;
  - `test_cancel_restocks` (stock 5, order 2 → 3, cancel → 5);
  - `test_cannot_cancel_shipped`;
  - `test_delete_product_keeps_order_history` (place an order, delete the product → the admin order still shows sku, name and price; cancelling it still works and skips restocking the missing product);
  - `test_requires_admin`.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run all the gates. Expected: pass.
- [ ] **Step 5: Commit** `feat(dropshop): admin orders with ship and cancel`.

### Task 7: Shop website: storefront, cart, checkout, pay

**Files:**
- Create `shop/web`:
  - project files: `package.json` with the versions copied from `frontend/package.json`, name `dropshop-web`, scripts `dev`/`start` on `-H 127.0.0.1 -p 3100`; `tsconfig.json`, `eslint.config.mjs`, `postcss.config.mjs`, `vitest.config.ts`, `vitest.setup.ts`, `next.config.ts` (same security headers as `frontend/next.config.ts`), `app/globals.css`, `app/layout.tsx`;
  - `lib/money.ts`, `lib/cart.ts`, `lib/types.ts`, `lib/ui.ts` (copy `frontend/lib/ui.ts`), `lib/server/api.ts`, `lib/server/origin.ts`;
  - store pages under `app/(store)/`;
  - `app/api/store/orders/route.ts`, `app/api/store/orders/[id]/pay/route.ts`;
  - `components/store/{AddToCart,CartView,CheckoutForm,PayButton}.tsx`;
  - tests next to each.

**Interfaces:**
- Consumes: the Task 5 routes.
- Produces:
  - `lib/server/api.ts`: `callShop(path, {method, token?, orderToken?, body?}) -> Promise<{status:number; data:unknown}>`. It uses `DROPSHOP_API_URL` (default `http://127.0.0.1:8020`), a 10 s timeout, and status 0 when unreachable.
  - `lib/cart.ts` (pure functions, plus `localStorage` key `dropshop_cart` wrapped in try/catch):
    - `type CartLine = {productId: string; quantity: number}`;
    - `addToCart(lines, productId, qty)`, which merges and clamps to 1..10;
    - `setQuantity`;
    - `removeLine`;
    - `loadCart(): CartLine[]` (bad JSON gives `[]`);
    - `saveCart(lines)`.
  - `lib/money.ts`: `formatPrice(amount: string, currency: string): string` uses `Intl.NumberFormat("en-IN", {style:"currency", currency})` on the string value; never add with floats; the cart total is computed by the server at checkout.
  - The cart page shows the lines with their current prices, fetched from the store API on the server, and an "estimated" subtotal computed with integer paise (`Math.round(Number(price)*100)`). The order total shown after checkout comes from the server.
  - `POST /api/store/orders` (Next route): Origin check (`origin.ts`, same rule as `frontend/lib/server/origin.ts`); body ≤ 16 KiB; forwards to the API. On 201 it sets the httpOnly cookie `ds_order_<orderId>` (`SameSite=Strict`, path `/`, secure only over https, 30 days) holding the token, and returns `{orderId}` (never the token). 409 and 422 are passed through as `{detail}` messages.
  - `POST /api/store/orders/[id]/pay`: Origin check; reads that cookie; forwards with `X-Order-Token`.
  - Pages:
    - `/` is a product grid;
    - `/products/[id]` has Add to cart (quantity 1..min(10, stock); "Sold out" when stock is 0);
    - `/cart`;
    - `/checkout` has the CheckoutForm (fields as `OrderIn.customer`; country default `IN`) and submits the cart lines;
    - `/orders/[id]` reads the cookie on the server, fetches the order and shows the lines, total and status. A pending order shows **PayButton**, labelled "Pay (test mode)", with the note "Test mode — no money moves". Without the cookie it shows "Order not found".
  - The cart clears after a successful checkout.

- [ ] **Step 1: Write failing tests:**
  - `lib/cart.test.ts`: merge (`add A 2` then `add A 3` → `A 5`); clamp (`add A 20` → 10); `remove`; `loadCart` with bad JSON → `[]`.
  - `lib/money.test.ts`: `formatPrice("1998.00","INR")` contains `1,998.00`.
  - `lib/server/origin.test.ts`: a missing or foreign Origin is refused.
  - `app/api/store/orders/route.test.ts`:
    - a cross-site Origin gives 403;
    - on 201 the cookie `ds_order_<id>` is set httpOnly and the JSON body has no token;
    - an API 409 message is passed through.
  - `components/store/CheckoutForm.test.tsx`:
    - an empty required field shows an error and sends no request;
    - a double click sends one request;
    - a 409 `out_of_stock` message is shown in `role="alert"`.
  - `components/store/PayButton.test.tsx`: "Pay (test mode)" posts once, then shows "Paid".
- [ ] **Step 2:** Run (in `shop/web`; after `npm install` once): `$env:NODE_OPTIONS="--use-system-ca"; npx vitest run`. Expected: FAIL.
- [ ] **Step 3:** Implement the files listed above.
- [ ] **Step 4:** Run `npm run lint`, `npm run typecheck`, `npx vitest run` and `npx next build`. Expected: all pass.
- [ ] **Step 5:** Add a shop web block to `scripts/check.ps1` (lint, typecheck, test; it needs `npm ci` in `shop\web` once).
- [ ] **Step 6: Commit** `feat(dropshop-web): storefront, cart, checkout and test-mode payment`.

### Task 8: Shop website: admin area

**Files:**
- Create:
  - `app/admin/login/page.tsx`, `app/admin/(panel)/layout.tsx` (needs a session; nav: Products · Orders · API keys · Log out), `app/admin/(panel)/products/page.tsx`, `products/new/page.tsx`, `products/[id]/page.tsx`, `orders/page.tsx`, `orders/[id]/page.tsx`, `api-keys/page.tsx`;
  - `app/api/admin/login/route.ts`, `logout/route.ts`, `[...path]/route.ts`;
  - `lib/server/session.ts`, `lib/server/allowlist.ts`;
  - `components/admin/{LoginForm,ProductForm,ProductTable,OrderActions,ApiKeys}.tsx`;
  - tests.

**Interfaces:**
- Consumes: the routes from Tasks 2, 3, 4 and 6.
- Produces:
  - Cookie `ds_admin` (httpOnly, `SameSite=Strict`, path `/`, secure only over https, expiring at the session's `expires_at`).
  - `requireAdmin()` redirects to `/admin/login`.
  - Proxy `/api/admin/[...path]`:
    - an Origin check;
    - body ≤ 16 KiB;
    - query parameters `limit`/`offset` (`^\d{1,4}$`), `status` (`^(draft|published|pending|paid|shipped|cancelled)$`) and `q` (≤ 100 characters);
    - allowlist:
      - GET `products`, `products/{uuid}`, `orders`, `orders/{uuid}`, `api-keys`;
      - POST `products`, `orders/{uuid}/ship`, `orders/{uuid}/cancel`, `api-keys`;
      - PUT `products/{uuid}`;
      - DELETE `products/{uuid}`, `api-keys/{uuid}`;
    - anything else → 404;
    - a backend 401 clears the cookie.
  - ProductForm:
    - fields SKU, Name, Description, Price, Stock, Status (Draft/Published), Image URL;
    - client checks match `ProductIn` (price `^\d{1,10}(\.\d{1,2})?$` and > 0);
    - shows a 409 `duplicate_sku` message with a link to the existing product.
  - Delete uses a confirm dialog ("Delete <name>? Past orders keep their copy.").
  - The orders page has a status filter. The detail page shows the lines and the address, with **Mark shipped** (paid only) and **Cancel order** (pending or paid, with a confirm that says stock goes back).
  - The API keys page:
    - a create form (name, scope Read / Read and write);
    - shows the new key **once** in a box with Copy and the warning "Copy it now. It won't be shown again.";
    - a list with prefix, scope, last used and **Revoke** (with a confirm).

- [ ] **Step 1: Write failing tests:**
  - `lib/server/allowlist.test.ts`: the allowed table above; refused cases are `DELETE orders/{id}`, `GET admins`, `POST products/{id}`, and path traversal (`products/../api-keys`).
  - `app/api/admin/proxy.test.ts`:
    - no cookie → 401 without calling the API;
    - a foreign Origin on POST → 403;
    - the query filter drops `status=everything`;
    - a backend 401 clears `ds_admin`.
  - `components/admin/ProductForm.test.tsx`:
    - `price "1.234"` → error, no request;
    - a 409 duplicate shows "A product with this SKU already exists" with a link to `/admin/products/<id>`.
  - `components/admin/ApiKeys.test.tsx`: after create, the key is shown once; after a reload of the list it is gone.
  - `components/admin/OrderActions.test.tsx`: shows Ship only for paid, Cancel for pending or paid; a confirm comes before cancel.
- [ ] **Step 2:** Run `npx vitest run`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the lint, typecheck, test and build gates. Expected: pass.
- [ ] **Step 5: Commit** `feat(dropshop-web): admin area for products, orders and API keys`.

### Task 9: Run scripts, docs and live check

**Files:**
- Create: `scripts/start-dropshop.ps1`, `docs/phase-reports/phase-7a.md`.
- Modify: `README.md` (new section "DropShop: your own shop (Phase 7a)"; later sections renumbered), `docs/architecture.md` (a "What Phase 7a added" section and decisions 57–60), `docs/threat-model.md` (T34–T36), `memory.md`, `memory2.md`, `.superpowers/sdd/.../progress.md`.

**Interfaces:**
- `start-dropshop.ps1`:
  1. runs `create-db` and `alembic upgrade head`;
  2. starts the API with `uvicorn dropshop.main:app --host 127.0.0.1 --port 8020` and the web with `next start -H 127.0.0.1 -p 3100` (after `next build`);
  3. prints both URLs.

  It stops nothing it didn't start.
- Decisions:
  - 57: DropShop is a separate app and database, behind an adapter later.
  - 58: test-mode payment, with no payment data at all.
  - 59: prices and stock only from the database, with a locked decrement.
  - 60: separate admin sessions and scoped, hashed API keys.
- Threats:
  - T34: overselling or price tampering;
  - T35: order enumeration (token per order, 404);
  - T36: a stolen or overpowered integration key (hashed, scoped, revocable, no delete).

- [ ] **Step 1:** Write `start-dropshop.ps1` and run it. Expected: `DropShop API http://127.0.0.1:8020` and `DropShop http://127.0.0.1:3100` are printed, and `/health` is 200.
- [ ] **Step 2: Live check**, a script in the scratchpad driving the real apps:
  1. create an admin (random password, never printed);
  2. log in at `/api/admin/login`;
  3. create a product (published, stock 3);
  4. the storefront `/` lists it;
  5. place an order for 2 through `/api/store/orders` → pay (test mode) → the order page shows "paid"; stock is 1;
  6. ordering 2 more → "Only 1 left of …";
  7. admin: ship the paid order; cancel a pending one → stock is restored;
  8. create a read key and a read-and-write key → the integration `me`/list/create work; the read key's POST gives 403; a duplicate SKU gives 409 with the id; the revoked key gives 401;
  9. 0 server errors in the logs.

  Expected: every line passes.
- [ ] **Step 3:** Write the docs: the README section, written for a beginner. It covers what DropShop is, start and stop, create the first admin, add products, place a test order, and create an API key for DropGenius (used in 7b). It also includes the architecture decisions, the threat model entries, the phase report, and the memory updates.
- [ ] **Step 4:** Run the full `scripts/check.ps1`. Expected: `All checks passed.`
- [ ] **Step 5: Commit** `docs: Phase 7a — DropShop`.
