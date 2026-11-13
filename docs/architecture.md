# DropGenius AI — Architecture

Source of truth for requirements: `PRD.md` (§13 architecture, §15 roadmap) and `CLAUDE.md` (§4).
This page records what **exists now** versus what each later phase adds, and the decisions made so far.

## System overview

```text
Next.js Admin Dashboard ..................................... Phase 3 (first UI)
        |
FastAPI API Layer ........................................... Phase 0: app factory, /health, /ready, request IDs
(Auth / RBAC / Validation / Rate Limits) .................... Phase 1 ✅ session tokens, RBAC, validation, login rate limit
        |
LangGraph Workflow Orchestrator ............................. Phase 6
        +-- Product Research Agent .......................... Phase 3
        +-- Supplier Discovery Agent ........................ Phase 4
        +-- Product Validation Agent (deterministic math) ... Phase 5
        +-- Store Management Agent (WooCommerce) ............ Phase 7
        +-- Marketing Agent ................................. Phase 7
        +-- Sales Analytics Agent ........................... Phase 11
        +-- Testing & Evaluation Pipeline ................... Phase 9
        +-- Observer / Alerting Service ..................... Phase 8
        |
        +-- Model Provider Interface ........................ Phase 2
        |      +-- Ollama (local, native on host) ........... Phase 2 (installed, not yet used)
        |      +-- vLLM ..................................... deferred: no NVIDIA GPU on dev machine
        |      +-- Optional cloud provider (Gemini) ......... Phase 2+ optional
        |
        +-- Data Layer
        |      +-- PostgreSQL (pgvector image) .............. Phase 1 ✅ users, sessions, audit, products, suppliers (Alembic)
        |      +-- Redis .................................... Phase 1 ✅ login attempt counters; caching in Phase 10
        |      +-- pgvector ................................. Phase 10, only if justified
        |      +-- LangGraph checkpointer ................... Phase 6
        |
        +-- Observability
               +-- Langfuse (LLM traces / evals) ............ Phase 2 (with the first model call)
               +-- OpenTelemetry ............................ Phase 8
               +-- Prometheus + Grafana ..................... Phase 8
```

## What Phase 0 built

| Piece | File | Purpose |
|---|---|---|
| Settings | `backend/app/core/config.py` | One validated `Settings` object from env / `.env`; secrets are `SecretStr` |
| App factory | `backend/app/main.py` | `create_app(settings)` so tests inject their own config |
| Request IDs | `backend/app/core/request_id.py` | `X-Request-ID` on every response for correlation |
| Health | `backend/app/api/health.py` | `/health` (liveness) and `/ready` (dependency readiness) |
| Readiness checks | `backend/app/services/readiness.py` | Postgres + Redis checks, concurrent, 2 s bound each |
| Local services | `docker-compose.yml` | Postgres 16 + pgvector and Redis 7, `core` profile, localhost-only ports |
| Quality gates | `scripts/check.ps1`, `.github/workflows/ci.yml` | ruff, mypy (strict), pytest |

## Storage responsibilities (CLAUDE.md §11)

| Information | Storage |
|---|---|
| Products, suppliers, orders, approvals | PostgreSQL (system of record) |
| Workflow checkpoints | LangGraph checkpointer / durable store |
| Temporary cache and coordination | Redis (never the only copy of anything) |
| Embeddings and semantic retrieval | pgvector |
| LLM traces and prompt/evaluation metadata | Langfuse |
| Operational telemetry | OpenTelemetry-compatible backend |

## Decisions so far

1. **Modular monolith.** One FastAPI package (`backend/app`). Service boundaries are kept as Python packages, not separate deployments (PRD header, CLAUDE.md §4).
2. **App factory + dependency injection.** `create_app(settings)` and the `get_readiness_checks` dependency let tests run without real services or a `.env`.
3. **Readiness uses the sync psycopg driver in a worker thread.** psycopg's async mode does not work with Windows' default `ProactorEventLoop`. A thread keeps `/ready` non-blocking on every OS.
4. **Readiness never returns exception messages**, only the exception class name, because messages can contain connection strings with passwords.
5. **Local URLs use `127.0.0.1`, not `localhost`.** On the dev machine `localhost` resolves to IPv6 `::1` first. Docker publishes on IPv4 only, so each connection stalled 3–5 s and exceeded the 2 s readiness bound.
6. **Ollama runs natively, not in Docker.** It is already installed on the host and can use the host hardware directly.
7. **Frontend deferred to Phase 3**, when there is the first data worth showing.
8. **Langfuse arrives in Phase 2**, with the first LLM call, rather than at Phase 8. This follows CLAUDE.md §13: observability must not be an afterthought.
9. **Docker Compose profiles** (`core` now; `observability`, `llm` later) so a low-resource laptop only runs what the current phase needs.

## What Phase 1 added

| Piece | Where | Purpose |
|---|---|---|
| Database plumbing | `app/db/`, `migrations/`, `alembic.ini` | SQLAlchemy engine/session; Alembic owns every schema change |
| Models | `app/models/` | `users`, `auth_sessions`, `audit_events`, `products`, `suppliers` (UUID keys, UTC `timestamptz`) |
| Security primitives | `app/core/security.py` | argon2id password hashing, random session tokens, SHA-256 token hashing |
| Login limiter | `app/services/rate_limit.py` | Fixed-window counter in Redis (in-memory for tests) |
| Services | `app/services/{auth,users,catalog,audit}.py` | Business logic. Routes stay thin |
| Dependencies | `app/api/deps.py` | `get_db`, `get_current_user`, `require_roles(...)` |
| Routes | `app/api/v1/` | `/api/v1/auth`, `/users`, `/products`, `/suppliers` |
| Admin bootstrap | `app/cli.py` | `python -m app.cli create-admin` |
| Test DB | `tests/db_fixtures.py` | Creates and migrates `<db>_test`. Each test runs in a transaction that is rolled back |

## Phase 1 decisions

10. **Sync SQLAlchemy with plain `def` routes.** psycopg's async mode refuses Windows' default event loop. FastAPI runs `def` routes in a worker thread pool, so requests still don't block each other. This is simpler to read for a beginner, too.
11. **Opaque session tokens, not JWTs.**
    - The client gets a random 256-bit token, and Postgres stores only its SHA-256.
    - Logout and deactivation take effect immediately.
    - A database leak exposes no usable tokens.
    - No JWT library or signing key to manage.
    - The cost is one indexed lookup per request.
12. **Login rate limit counts before checking the password, and fails closed.** Once an email reaches 5 failures in 15 minutes, even the right password gets 429. If Redis is down, login returns 503 rather than running unprotected (CLAUDE.md §9 "fail closed").
13. **Equal responses for unknown email and wrong password.** Both return the same 401 body, and both run one argon2 verification, using a dummy hash when the user doesn't exist. Response timing therefore doesn't reveal which accounts exist.
14. **Audit in the same transaction.** `record_audit` only adds the event to the caller's transaction. An action and its audit record are committed together or not at all.
15. **Clients cannot set workflow or trust fields.** Request models use `extra="forbid"`. `Product.status` starts as `candidate`, and `Supplier.verification_status` starts as `unverified`. Neither is accepted from API input (FR-03).
16. **Isolated test database.** Tests run against `<POSTGRES_DB>_test`, never the dev DB. Each test's writes are rolled back. The migration round-trip test rebuilds the schema, so nothing persistent may live there.
