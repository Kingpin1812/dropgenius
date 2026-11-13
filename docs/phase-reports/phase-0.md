# Phase 0 Report — Repository & Engineering Foundation

Date: 2026-11-13 · Plan: `docs/superpowers/plans/2026-11-13-phase-0-foundation.md` · Spec: `PRD.md` §15 Phase 0

## What was implemented

- A git repository with the three spec documents at the root (`PRD.md`, `CLAUDE.md`, `FREE_APIS_AND_AGENT_TOOLS.md`).
- A FastAPI backend skeleton with an app factory, validated settings, request IDs, `/health`, and `/ready`.
- Postgres 16 (pgvector image) and Redis 7 in Docker Compose, under the `core` profile, reachable from this machine only.
- Quality gates: ruff (lint + format), mypy (strict), pytest. Run them all with `scripts\check.ps1`, plus a GitHub Actions CI workflow.
- Beginner README, architecture notes, and an initial threat model.

**Phase 0 exit criteria (PRD §15):** the app starts locally ✅. The health endpoint works ✅. Tests run ✅. The CI workflow is committed but has not run yet ⚠ (no GitHub remote exists).

## Files

Moved: `mdfile/PRD.md` → `PRD.md`, `mdfile/CLAUDE (1).md` → `CLAUDE.md`, `mdfile/FREE_APIS_AND_AGENT_TOOLS.md` → `FREE_APIS_AND_AGENT_TOOLS.md` (empty `mdfile/` removed).

Created:
`.gitignore`, `.env.example`, `docker-compose.yml`, `README.md`, `scripts/check.ps1`, `.github/workflows/ci.yml`,
`backend/pyproject.toml`, `backend/requirements-lock.txt`,
`backend/app/{__init__,main}.py`, `backend/app/core/{__init__,config,request_id}.py`, `backend/app/api/{__init__,health}.py`, `backend/app/services/{__init__,readiness}.py`,
`backend/tests/conftest.py`, `backend/tests/unit/test_{config,health,ready}.py`, `backend/tests/integration/test_ready_live.py`,
`docs/architecture.md`, `docs/threat-model.md`, `docs/phase-reports/phase-0.md`, `docs/superpowers/plans/2026-11-13-phase-0-foundation.md`.

Deleted: none (besides the emptied `mdfile/` folder, as approved in the plan).

## Architecture decisions

See `docs/architecture.md` → "Decisions so far". The most important ones:
- `/ready` runs the sync psycopg driver in a worker thread, because psycopg's async mode doesn't work on Windows' default event loop.
- Local URLs use `127.0.0.1`. `localhost` resolved to IPv6 first and stalled each connection 3–5 s.
- `/ready` reports only the exception class, never the message, so a DSN password can't leak.

## Commands (PowerShell)

```powershell
# project folder — once
Copy-Item .env.example .env
# backend folder — once
cd backend; python -m venv .venv; .\.venv\Scripts\Activate.ps1; python -m pip install -e ".[dev]"

# project folder — start services
docker compose --profile core up -d
# backend folder — run the server
uvicorn app.main:app --reload
# second window
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready

# project folder — all checks
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
# backend folder — everything including integration
.\.venv\Scripts\python.exe -m pytest -rs
```

## Test results (last run, 2026-11-13)

| Suite | Result |
|---|---|
| `scripts\check.ps1`: ruff lint, ruff format, mypy (9 files), unit tests | All passed; 17 unit tests passed, 1 integration deselected |
| Full `pytest` with Docker services running | **18 passed**, 0 failed, 0 skipped |
| Integration test with services stopped | 1 **skipped** ("docker compose services not running"). This is the intended behaviour, not a pass |
| Manual: `/ready` with services stopped | HTTP 503 in 2.1 s (bounded, no hang) |
| GitHub Actions CI | **Not run**: no remote repository yet |

Sample responses:

```text
GET /health  -> 200 {"status":"ok","version":"0.1.0","env":"development"}
GET /ready   -> 200 {"status":"ready","checks":{"postgres":"ok","redis":"ok"}}
GET /ready   -> 503 {"status":"not_ready","checks":{"postgres":"error: ConnectionError","redis":"ok"}}   (example when one is down)
```

## Environment variables / accounts

No external accounts are needed for Phase 0. Variables in use: `APP_ENV`, `DATABASE_URL`, `REDIS_URL`, `DRY_RUN`,
`AGENTS_ENABLED`, `EXTERNAL_WRITES_ENABLED`, and the `POSTGRES_*` / `REDIS_PORT` Docker values. All other keys in
`.env.example` are placeholders for later phases.

## Known limitations and issues

- No GitHub remote yet, so CI hasn't run. Expect possible small fixes on the first push.
- **pip HTTPS interception on this machine:** pip 24.0 failed with `CERTIFICATE_VERIFY_FAILED`. Upgrading pip with `--use-feature=truststore` (which uses the Windows certificate store) fixed it, and certificate verification stayed on.
- Starlette prints a deprecation warning recommending `httpx2` for its test client. We kept `httpx` and filtered that one warning, because installing `httpx2` was not approved in this session.
- No NVIDIA GPU was detected, so vLLM is not planned locally.
- The git identity is set for this repository only, as `vijayaramakrishnan64`. Change it with `git config user.name "Your Name"`.

## Security and cost notes

- No API keys are used and nothing costs money in Phase 0. Everything runs locally.
- See `docs/threat-model.md`. Phase 0 enforces: local-only ports, `SecretStr`, safe write defaults, rejection of the placeholder password in production, no error-message leakage, and validated request IDs.
- **The server has no authentication yet.** Don't expose it beyond your own machine.

## Suggested next phase

**Phase 1: backend, database, authentication** (PRD §15). It covers versioned API routes, Postgres migrations, users with RBAC (`admin`/`operator`/`viewer`), audit events, core entities, request validation, and rate limiting.
Exit: an authenticated admin can create and retrieve core records. **Not started; waiting for your approval.**

## Final review fixes

A fresh reviewer checked the whole phase. It found no critical issues. These were fixed, each with a test that failed first:

- **Startup validation errors could print secrets** (e.g. `LANGFUSE_SECRET_KEY`) into logs. Fixed with `hide_input_in_errors=True`. Test: `test_validation_error_hides_secret_inputs`.
- **A hung Postgres could pin worker threads** after `/ready` gave up. The server now aborts the query itself (`statement_timeout`). Test: `test_postgres_check_bounds_connect_and_query_time`.
- **CI could go green while skipping the integration test.** CI now sets `REQUIRE_SERVICES=1`, which turns "services unreachable" into a failure. This was verified locally both ways.
- **The lock file was committed but never used.** CI and the README install now use `-c requirements-lock.txt`. A stray BOM was removed so pip can read the file.
- **README:** explains the red PowerShell error on a 503 and shows `curl.exe` as a plain alternative.
