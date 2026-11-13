# Phase 1 Report — Backend, Database, Authentication

Date: 2026-11-13 · Branch: `phase-1-backend-db-auth` · Plan: `docs/superpowers/plans/2026-11-13-phase-1-backend-db-auth.md` · Spec: `PRD.md` §15 Phase 1, FR-01

## What was implemented

- **Database:** SQLAlchemy 2.0 (sync) with Alembic migrations. The first migration, `0001_core`, creates `users`, `auth_sessions`, `audit_events`, `products` and `suppliers`, with UUID keys, UTC timestamps, check constraints and foreign-key rules.
- **Authentication (FR-01):**
  - Login and logout with opaque bearer tokens. Only their SHA-256 is stored.
  - Logins expire after 8 hours, and logout revokes immediately.
  - Passwords are hashed with argon2id.
  - There's no public sign-up: the first admin comes from `python -m app.cli create-admin`.
- **RBAC:** roles are `admin`, `operator` and `viewer`, enforced on the backend by `require_roles(...)`.
- **Login protection:**
  - Unknown email and wrong password give the same response, and both run one argon2 check.
  - 5 failures per email in 15 minutes → 429.
  - If Redis is down, login fails closed with 503.
- **Audit log:** records login success, failure and rate-limit hits, logout, user creation, product creation and supplier creation, with request IDs. No passwords or tokens are stored in it.
- **Core records API:** `/api/v1/products` and `/api/v1/suppliers`. Admins and operators create; all roles read; there's list, get and 404 handling. Status and verification fields can't be set by clients.
- **User admin API:** `/api/v1/users`, admin only, returning 409 on a duplicate email (matched case-insensitively).
- **Validation:** `extra="forbid"` on every request body, length limits, http(s)-only URLs, 2-letter country codes, and pagination bounded at 1–100.
- **Test infrastructure:** an isolated `<db>_test` database, rebuilt each run, with a per-test rollback session. `scripts\check.ps1` now runs the whole suite.

**PRD Phase 1 exit criterion, "an authenticated admin can create and retrieve core records":** ✅ Met. It's proven by `test_admin_creates_and_retrieves_product` / `_supplier`, and by a manual end-to-end run against a live server.

## Files

**Created:**
- `backend/alembic.ini`, `backend/migrations/{env.py,script.py.mako,versions/0001_core.py}`
- `backend/app/db/{base,session}.py`
- `backend/app/models/{user,auth_session,audit_event,product,supplier}.py`
- `backend/app/core/security.py`
- `backend/app/services/{rate_limit,audit,auth,users,catalog}.py`
- `backend/app/schemas/{auth,users,catalog}.py`
- `backend/app/api/deps.py`, `backend/app/api/v1/{__init__,auth,users,products,suppliers}.py`
- `backend/app/cli.py`
- `backend/tests/db_fixtures.py`
- 7 new test files
- `docs/phase-reports/phase-1.md`

**Modified:** `backend/app/main.py`, `backend/app/core/config.py`, `backend/pyproject.toml`, `backend/requirements-lock.txt`, `backend/tests/conftest.py`, `.env.example`, `scripts/check.ps1`, `README.md`, `docs/architecture.md`, `docs/threat-model.md`.

**Deleted:** none.

**New dependencies (each justified in the plan):** `sqlalchemy`, `alembic`, `argon2-cffi`, `email-validator`.

## Decisions

See `docs/architecture.md` → "Phase 1 decisions" (items 10–16): sync SQLAlchemy, opaque tokens instead of JWT, a fail-closed rate limit, equal login failures, audit in the same transaction, no client-settable trust fields, and an isolated test database.

## Commands (PowerShell)

```powershell
# backend folder — once after pulling Phase 1
.\.venv\Scripts\python.exe -m pip install -c requirements-lock.txt -e ".[dev]"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.cli create-admin --email you@example.com
# then: README section 5 for login / products / suppliers / users / logout
# project folder — all checks
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```

## Test results (last run, Docker services up)

| Suite | Result |
|---|---|
| `scripts\check.ps1`: ruff lint, ruff format, mypy strict (35 files), pytest | **70 passed**, 0 failed, 0 skipped. `All checks passed.` |
| Manual end-to-end (live server on the test DB, account created via the CLI) | ✅ login → `/me` (admin) → create product (`candidate`) → list → create supplier (`IN`, `unverified`) → create operator user → logout 204 → old token 401 |
| `create-admin` CLI | Exit code 0 on create, 1 on a duplicate. The interactive password prompt was not exercised (no terminal available); the prompt was answered by a script |
| GitHub Actions CI | Not run, because there's no remote yet |

## Found and fixed during this phase

- **Tests depended on a clean test database.** Leftover rows from a manual session made 3 tests fail. The test fixture now rebuilds the test schema at the start of every run. This was proven by inserting a leftover row: the test fails without the fix and passes with it.
- **Windows PowerShell 5.1 quirks, both documented in the README:**
  - Piping a JSON list needs parentheses, `(Invoke-RestMethod ...) | Format-Table`.
  - Text read from a file with `Get-Content` carries hidden properties that break `ConvertTo-Json`.

## Environment variables

New, with defaults that work as-is: `SESSION_TTL_HOURS=8`, `LOGIN_MAX_ATTEMPTS=5`, `LOGIN_WINDOW_SECONDS=900`, `RATE_LIMIT_BACKEND=redis`.
No external accounts are needed.

## Known limitations

- No password reset or change, and no deactivating, editing or deleting users or records yet.
- Only login is rate-limited.
- There's no CORS or HTTPS yet: local use only.
- Fixed in the final review: 422 validation errors no longer echo submitted input (passwords included).

## Security and cost notes

- No paid services. Everything runs locally.
- See `docs/threat-model.md`, items T15–T18 and "Enforced in Phase 1".

## Suggested next phase

**Phase 2 — LLM provider and guardrail foundation** (PRD §15). It covers:
- A provider interface, with Ollama locally.
- Structured outputs validated by Pydantic.
- A tool registry with permissions.
- Prompt-injection handling.
- Timeouts and token limits.
- **Langfuse tracing** from the first model call.

**Not started; waiting for your approval.**

## Final review fixes

A fresh reviewer checked the whole branch. It found nothing critical: no way to get data without a valid session, no way to probe which accounts exist, and no way to escalate privileges. The migration matches the models.

These were fixed, each with a test that failed first:
- **The README put real passwords in PowerShell's history file.** Windows PowerShell 5.1 saves every typed command in plain text. Login and user creation now use `Get-Credential`, which opens a password box. This was verified live with an equivalent credential object, since the box itself can't be opened here.
- **422 errors echoed submitted input, passwords included.** A custom handler now returns only `type`, `loc` and `msg`. Test: `test_validation_errors_do_not_echo_input`.
- **Every blocked login wrote an audit row,** so the table could grow without limit. Only the first blocked attempt in each window is audited now. Test: `test_rate_limited_attempts_audited_once_per_window`. The lockout trade-off is documented in threat model T17.
