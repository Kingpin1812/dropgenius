# DropGenius AI — Architecture

Source of truth for requirements: `PRD.md` (§13 architecture, §15 roadmap) and `CLAUDE.md` (§4).
This page records what **exists now** versus what each later phase adds, and the decisions made so far.

## System overview

```text
Next.js Admin Dashboard ..................................... Phase 3 (first UI)
        |
FastAPI API Layer ........................................... Phase 0: app factory, /health, /ready, request IDs
(Auth / RBAC / Validation / Rate Limits) .................... Phase 1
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
        |      +-- PostgreSQL (pgvector image) .............. Phase 0: running in Docker; tables in Phase 1
        |      +-- Redis .................................... Phase 0: running in Docker; caching in Phase 10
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
