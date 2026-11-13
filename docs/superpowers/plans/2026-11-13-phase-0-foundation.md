# Phase 0 — Repository & Engineering Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the empty folder into a runnable, tested DropGenius AI backend skeleton: FastAPI app with `/health` and `/ready`, validated configuration, Postgres + Redis via Docker Compose, lint/type/test gates, CI, and starter docs.

**Architecture:** Modular monolith. `backend/app` is a FastAPI package built by an app factory (`create_app`) so tests inject their own settings and dependency checks. Postgres (pgvector image, ready for later phases) and Redis run in Docker; Ollama keeps running natively on the host (already installed) and is not touched in Phase 0. No frontend yet — Next.js arrives with the first UI in Phase 3.

**Tech Stack:** Python 3.11, FastAPI, Uvicorn, pydantic-settings, psycopg 3, redis-py, pytest, ruff, mypy, Docker Compose, GitHub Actions. Windows PowerShell is the primary shell for every documented command.

**Spec:** `PRD.md` §15 Phase 0 (plus `CLAUDE.md` §3, §16, §19 and `FREE_APIS_AND_AGENT_TOOLS.md` §6–7). These live in `mdfile/` until Task 1 moves them to the repo root.

## Global Constraints

- Python floor: `requires-python = ">=3.11"`.
- Never commit `.env`, API keys, tokens, or customer data. `.env.example` holds placeholders only.
- Secrets in config are `pydantic.SecretStr`; their values never appear in `repr`, logs, or API responses.
- Write integrations default to safe: `DRY_RUN=true`, `EXTERNAL_WRITES_ENABLED=false`.
- Unit tests never need a real API key, a running database, or network access.
- Skipped tests are reported as skipped, never as passed.
- Docker services bind to `127.0.0.1` only — Postgres and Redis must not be exposed publicly.
- Postgres image: `pgvector/pgvector:pg16`. Redis image: `redis:7-alpine`.
- Do not add dependencies beyond those listed in Task 1; each later phase justifies its own.
- Every README command is a Windows PowerShell command run from a stated directory.

## Review Focus

1. **Postgres/Redis not running when `/ready` is called** → returns 503 within ~2 s with per-dependency status, never a 500 and never a hang. (Task 3: `test_ready_times_out_slow_check`, `test_ready_reports_exception_as_error`.)
2. **A failing dependency check whose exception message contains the DSN/password** → the response shows only the exception class name, not the message. (Task 3: `test_ready_does_not_leak_exception_message`.)
3. **No `.env` file at all on a fresh clone** → app still starts in development with safe defaults. (Task 1: `test_defaults_load_without_env_file`.)
4. **Client sends a junk or 10 KB `X-Request-ID` header** → it is replaced with a generated UUID, not echoed. (Task 2: `test_invalid_request_id_is_replaced`.)
5. **`APP_ENV=production` with the placeholder `change-me` database password** → startup fails with a clear error instead of running insecurely. (Task 1: `test_production_rejects_placeholder_db_password`.)

## File Map

```text
.gitignore                         Task 1  ignore .env, venvs, caches
.env.example                       Task 1  placeholders only (FREE_APIS §6 + app flags)
PRD.md, CLAUDE.md,
FREE_APIS_AND_AGENT_TOOLS.md       Task 1  moved from mdfile/ (CLAUDE (1).md → CLAUDE.md)
backend/pyproject.toml             Task 1  deps, pytest/ruff/mypy config
backend/requirements-lock.txt      Task 1  pip freeze snapshot
backend/app/__init__.py            Task 1
backend/app/core/__init__.py       Task 1
backend/app/core/config.py         Task 1  Settings + get_settings
backend/tests/conftest.py          Task 2  test settings + client fixtures
backend/tests/unit/test_config.py  Task 1
backend/app/main.py                Task 2  create_app factory + module-level app
backend/app/core/request_id.py     Task 2  X-Request-ID middleware
backend/app/api/__init__.py        Task 2
backend/app/api/health.py          Task 2  /health, /ready routes
backend/tests/unit/test_health.py  Task 2
backend/app/services/__init__.py   Task 3
backend/app/services/readiness.py  Task 3  dependency checks
backend/tests/unit/test_ready.py   Task 3
backend/tests/integration/test_ready_live.py  Task 3
docker-compose.yml                 Task 3  postgres + redis (profile: core)
scripts/check.ps1                  Task 4  lint + types + tests locally
.github/workflows/ci.yml           Task 4
README.md                          Task 5
docs/architecture.md               Task 5
docs/threat-model.md               Task 5
docs/phase-reports/phase-0.md      Task 5
```

Out of scope for Phase 0 (per PRD "implement only the current phase"): frontend, database models/migrations, auth, LLM provider, Langfuse (first wired in Phase 2 when the first model call exists), OpenTelemetry/Prometheus/Grafana, vLLM (no NVIDIA GPU detected on this machine).

---

### Task 1: Repository, tooling, and validated configuration

**Files:**
- Create: `.gitignore`, `.env.example`, `backend/pyproject.toml`, `backend/requirements-lock.txt`, `backend/app/__init__.py`, `backend/app/core/__init__.py`, `backend/app/core/config.py`
- Move: `mdfile/PRD.md` → `PRD.md`, `mdfile/CLAUDE (1).md` → `CLAUDE.md`, `mdfile/FREE_APIS_AND_AGENT_TOOLS.md` → `FREE_APIS_AND_AGENT_TOOLS.md`, then remove the empty `mdfile/`
- Test: `backend/tests/__init__.py`, `backend/tests/unit/__init__.py`, `backend/tests/unit/test_config.py`

**Interfaces:**
- Produces: `app.core.config.Settings` (pydantic-settings `BaseSettings`) and `app.core.config.get_settings() -> Settings` (`functools.lru_cache`). Construct test settings with `Settings(_env_file=None, app_env="test")`.

Settings fields (env var = upper-cased field name; `extra="ignore"`, `case_sensitive=False`, `env_file` = repo-root `.env` computed as `Path(__file__).resolve().parents[3] / ".env"`):

| Field | Type | Default |
|---|---|---|
| `app_env` | `Literal["development", "test", "production"]` | `"development"` |
| `app_version` | `str` | `"0.1.0"` |
| `app_base_url` | `str` | `"http://localhost:8000"` |
| `database_url` | `SecretStr` | `"postgresql+psycopg://dropgenius:change-me@localhost:5432/dropgenius"` |
| `redis_url` | `str` | `"redis://localhost:6379/0"` |
| `llm_provider` | `Literal["ollama", "vllm", "gemini"]` | `"ollama"` |
| `ollama_base_url` | `str` | `"http://localhost:11434"` |
| `ollama_model` | `str` | `"qwen2.5:7b"` |
| `langfuse_host` | `str` | `"http://localhost:3000"` |
| `langfuse_public_key` | `str` | `""` |
| `langfuse_secret_key` | `SecretStr` | `""` |
| `dry_run` | `bool` | `True` |
| `agents_enabled` | `bool` | `True` (kill switch) |
| `external_writes_enabled` | `bool` | `False` |

A `model_validator(mode="after")` raises `ValueError("DATABASE_URL still uses the placeholder password")` when `app_env == "production"` and `"change-me"` is in `database_url`.

- [ ] **Step 1: Initialise git and move the spec docs**

Run (PowerShell, repo root):
```powershell
git init
Move-Item "mdfile\PRD.md" "PRD.md"
Move-Item "mdfile\CLAUDE (1).md" "CLAUDE.md"
Move-Item "mdfile\FREE_APIS_AND_AGENT_TOOLS.md" "FREE_APIS_AND_AGENT_TOOLS.md"
Remove-Item "mdfile"   # only succeeds if empty
```
Expected: `git status` lists the three docs at root; `mdfile` gone.

- [ ] **Step 2: Write `.gitignore` and `.env.example`**

`.gitignore` must cover: `.env`, `.env.*` except `!.env.example`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `*.pyc`, `node_modules/`, `.coverage`.

`.env.example` = the block in `FREE_APIS_AND_AGENT_TOOLS.md` §6 verbatim, with these changes: add `DRY_RUN=true`, `AGENTS_ENABLED=true`, `EXTERNAL_WRITES_ENABLED=false` under `# App`; add a `# Docker Compose` group with `POSTGRES_USER=dropgenius`, `POSTGRES_PASSWORD=change-me`, `POSTGRES_DB=dropgenius`, `POSTGRES_PORT=5432`, `REDIS_PORT=6379`; set `DATABASE_URL=postgresql+psycopg://dropgenius:change-me@localhost:5432/dropgenius` so it matches compose.

- [ ] **Step 3: Write `backend/pyproject.toml` and create the venv**

Runtime deps: `fastapi`, `uvicorn[standard]`, `pydantic-settings`, `psycopg[binary]`, `redis`. Dev extra (`[project.optional-dependencies] dev`): `pytest`, `pytest-asyncio`, `httpx`, `ruff`, `mypy`. Use `>=` lower bounds at the current release; the lock file pins exact versions.

Tool config in the same file:
- `[tool.pytest.ini_options]`: `testpaths = ["tests"]`, `asyncio_mode = "auto"`, `markers = ["integration: needs docker compose services running"]`.
- `[tool.ruff]`: `line-length = 100`, `target-version = "py311"`; `[tool.ruff.lint] select = ["E", "F", "I", "B", "UP", "S"]`, with `S101` ignored under `tests/**`.
- `[tool.mypy]`: `python_version = "3.11"`, `strict = true`, `plugins = ["pydantic.mypy"]`.

Run (PowerShell, in `backend\`):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pip freeze --exclude-editable > requirements-lock.txt
```
Expected: install succeeds; `requirements-lock.txt` lists fastapi, pydantic-settings, etc.

- [ ] **Step 4: Write the failing config tests** in `backend/tests/unit/test_config.py`

```python
import pytest
from pydantic import ValidationError
from app.core.config import Settings

def test_defaults_load_without_env_file(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    s = Settings(_env_file=None)
    assert s.app_env == "development"
    assert s.llm_provider == "ollama"

def test_write_safety_defaults():
    s = Settings(_env_file=None)
    assert s.dry_run is True
    assert s.external_writes_enabled is False

def test_env_var_overrides(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DRY_RUN", "false")
    s = Settings(_env_file=None)
    assert s.app_env == "test" and s.dry_run is False

def test_invalid_app_env_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="staging")

def test_secrets_hidden_in_repr():
    s = Settings(_env_file=None, langfuse_secret_key="sk-real-secret")
    assert "sk-real-secret" not in repr(s)
    assert "change-me" not in repr(s)

def test_production_rejects_placeholder_db_password():
    with pytest.raises(ValidationError, match="placeholder password"):
        Settings(_env_file=None, app_env="production")
```

- [ ] **Step 5: Run to verify failure**

Run: `python -m pytest tests/unit/test_config.py -v` (in `backend\`)
Expected: FAIL — `ModuleNotFoundError: No module named 'app.core.config'`.

- [ ] **Step 6: Implement `Settings` and `get_settings()` in `backend/app/core/config.py`** per the table above.

- [ ] **Step 7: Run to verify pass**

Run: `python -m pytest tests/unit/test_config.py -v`
Expected: 6 passed.

- [ ] **Step 8: Commit**

```powershell
git add .gitignore .env.example PRD.md CLAUDE.md FREE_APIS_AND_AGENT_TOOLS.md docs/superpowers backend
git status   # confirm no .env and no .venv staged
git commit -m "chore: initialise repo, tooling, and validated settings"
```

---

### Task 2: FastAPI app factory, `/health`, request IDs

**Files:**
- Create: `backend/app/main.py`, `backend/app/core/request_id.py`, `backend/app/api/__init__.py`, `backend/app/api/health.py`, `backend/tests/conftest.py`
- Test: `backend/tests/unit/test_health.py`

**Interfaces:**
- Consumes: `Settings`, `get_settings` (Task 1).
- Produces:
  - `app.main.create_app(settings: Settings | None = None) -> FastAPI` — stores settings on `app.state.settings`, adds `RequestIDMiddleware`, includes the health router. `app.main.app = create_app()` for uvicorn.
  - `app.core.request_id.RequestIDMiddleware` (Starlette `BaseHTTPMiddleware`). Header `X-Request-ID`. Accept the incoming value only if it matches `^[A-Za-z0-9._-]{1,64}$`; otherwise generate `uuid4().hex`. Echo it on the response and store it on `request.state.request_id`.
  - `app.api.health.router` (`APIRouter`) with `GET /health` → `200 {"status": "ok", "version": settings.app_version, "env": settings.app_env}`. Task 3 adds `/ready` to this router.
  - `tests/conftest.py` fixtures: `test_settings() -> Settings` (`Settings(_env_file=None, app_env="test")`) and `client(test_settings) -> TestClient` built from `create_app(test_settings)`.

- [ ] **Step 1: Write the failing tests** in `backend/tests/unit/test_health.py`

```python
def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "version": "0.1.0", "env": "test"}

def test_request_id_generated(client):
    r = client.get("/health")
    assert len(r.headers["X-Request-ID"]) == 32

def test_valid_request_id_echoed(client):
    r = client.get("/health", headers={"X-Request-ID": "abc-123.x_y"})
    assert r.headers["X-Request-ID"] == "abc-123.x_y"

def test_invalid_request_id_is_replaced(client):
    for bad in ["x" * 10_000, "has space", "inject\r\nX-Evil: 1"[:20], ""]:
        r = client.get("/health", headers={"X-Request-ID": bad})
        assert r.headers["X-Request-ID"] != bad
        assert len(r.headers["X-Request-ID"]) == 32
```

(httpx rejects literal CR/LF in header values; if it raises on the third case, drop it and keep a case with `;` instead.)

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/unit/test_health.py -v`
Expected: FAIL / error — `app.main` not found.

- [ ] **Step 3: Implement** `request_id.py`, `api/health.py`, `main.py`, and `tests/conftest.py` per Interfaces.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/unit -v`
Expected: all unit tests pass (Task 1 + 4 new).

- [ ] **Step 5: Smoke-run the server**

Run (in `backend\`, venv active): `uvicorn app.main:app --reload`, then in a second PowerShell window `Invoke-RestMethod http://localhost:8000/health`
Expected: `status ok`, `env development`. Stop with Ctrl+C.

- [ ] **Step 6: Commit**

```powershell
git add backend
git commit -m "feat: add FastAPI app factory, /health, and request IDs"
```

---

### Task 3: Docker Compose + `/ready` dependency checks

**Files:**
- Create: `docker-compose.yml`, `backend/app/services/__init__.py`, `backend/app/services/readiness.py`
- Modify: `backend/app/api/health.py` (add `/ready`)
- Test: `backend/tests/unit/test_ready.py`, `backend/tests/integration/__init__.py`, `backend/tests/integration/test_ready_live.py`

**Interfaces:**
- Consumes: `Settings` (Task 1), `health.router`, `client`/`test_settings` fixtures (Task 2).
- Produces (in `app.services.readiness`):
  - `DependencyCheck = Callable[[], Awaitable[None]]` — raises on failure.
  - `to_libpq_url(url: str) -> str` — strips the SQLAlchemy driver suffix: `"postgresql+psycopg://…"` → `"postgresql://…"`; other URLs unchanged.
  - `make_postgres_check(database_url: str, timeout_s: float = 2.0) -> DependencyCheck` — runs `psycopg.connect(to_libpq_url(url), connect_timeout=...)` + `SELECT 1` inside `asyncio.to_thread`. **Do not use psycopg's async connection:** it refuses Windows' default `ProactorEventLoop`.
  - `make_redis_check(redis_url: str, timeout_s: float = 2.0) -> DependencyCheck` — `redis.asyncio.from_url(..., socket_connect_timeout=timeout_s)` then `ping()`, closing the client afterwards.
  - `async def run_checks(checks: dict[str, DependencyCheck], timeout_s: float = 2.0) -> dict[str, str]` — runs all checks concurrently, each wrapped in `asyncio.wait_for`; value is `"ok"`, `"timeout"`, or `f"error: {type(exc).__name__}"` (class name only — never `str(exc)`, which can contain the DSN).
  - `get_readiness_checks(request: Request) -> dict[str, DependencyCheck]` — FastAPI dependency building `{"postgres": ..., "redis": ...}` from `request.app.state.settings`; tests override it via `app.dependency_overrides`.
- `GET /ready` → `200 {"status": "ready", "checks": {...}}` when every value is `"ok"`, else `503 {"status": "not_ready", "checks": {...}}`.

- [ ] **Step 1: Write the failing unit tests** in `backend/tests/unit/test_ready.py`

Helper fakes in the test file: `async def ok(): pass`, `async def boom(): raise ConnectionError("postgresql://dropgenius:SECRETPW@db")`, `async def slow(): await asyncio.sleep(10)`. A fixture `client_with(checks)` sets `client.app.dependency_overrides[get_readiness_checks] = lambda: checks`.

```python
def test_to_libpq_url_strips_driver():
    assert to_libpq_url("postgresql+psycopg://u:p@h:5432/d") == "postgresql://u:p@h:5432/d"
    assert to_libpq_url("postgresql://u:p@h/d") == "postgresql://u:p@h/d"

def test_ready_all_ok(client_with):
    r = client_with({"postgres": ok, "redis": ok}).get("/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ready", "checks": {"postgres": "ok", "redis": "ok"}}

def test_ready_reports_exception_as_error(client_with):
    r = client_with({"postgres": boom, "redis": ok}).get("/ready")
    assert r.status_code == 503
    assert r.json()["checks"] == {"postgres": "error: ConnectionError", "redis": "ok"}

def test_ready_does_not_leak_exception_message(client_with):
    r = client_with({"postgres": boom}).get("/ready")
    assert "SECRETPW" not in r.text

async def test_ready_times_out_slow_check():
    start = time.monotonic()
    result = await run_checks({"redis": slow}, timeout_s=0.1)
    assert result == {"redis": "timeout"}
    assert time.monotonic() - start < 1.0
```

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/unit/test_ready.py -v`
Expected: FAIL — `app.services.readiness` not found.

- [ ] **Step 3: Implement `readiness.py` and the `/ready` route** per Interfaces.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/unit -v`
Expected: all unit tests pass.

- [ ] **Step 5: Write `docker-compose.yml`**

Two services, both under `profiles: ["core"]`, both with `restart: unless-stopped`, named volumes, and healthchecks:
- `postgres`: image `pgvector/pgvector:pg16`; env from `${POSTGRES_USER}`, `${POSTGRES_PASSWORD}`, `${POSTGRES_DB}`; ports `"127.0.0.1:${POSTGRES_PORT:-5432}:5432"`; healthcheck `pg_isready -U ${POSTGRES_USER}`.
- `redis`: image `redis:7-alpine`; ports `"127.0.0.1:${REDIS_PORT:-6379}:6379"`; healthcheck `redis-cli ping`.

Add a top-of-file comment that later phases add `observability` (Langfuse, Prometheus, Grafana) and `llm` profiles.

- [ ] **Step 6: Write the integration test** in `backend/tests/integration/test_ready_live.py`

Marked `pytestmark = pytest.mark.integration`. It builds settings from the real repo `.env` via `Settings()`; if a quick TCP connect to localhost Postgres/Redis ports fails, `pytest.skip("docker compose services not running")`. Assertions: `await run_checks({...real checks...}) == {"postgres": "ok", "redis": "ok"}`.

- [ ] **Step 7: Verify against real services**

Run (repo root):
```powershell
Copy-Item .env.example .env
docker compose --profile core up -d
docker compose ps        # both services "healthy"
cd backend; python -m pytest -m integration -v
```
Expected: integration test PASSES. Then `docker compose --profile core stop` and re-run: expected SKIPPED with the reason shown. Also `Invoke-WebRequest http://localhost:8000/ready -SkipHttpErrorCheck` with services stopped → 503 (Windows PowerShell 5.1 lacks `-SkipHttpErrorCheck`; use `try { Invoke-WebRequest ... } catch { $_.Exception.Response.StatusCode }`).

- [ ] **Step 8: Commit**

```powershell
git add docker-compose.yml backend
git commit -m "feat: add docker compose services and /ready dependency checks"
```

---

### Task 4: Quality gates — lint, types, CI

**Files:**
- Create: `scripts/check.ps1`, `.github/workflows/ci.yml`
- Modify: any `backend/app` or `backend/tests` file ruff/mypy flags

**Interfaces:**
- Consumes: tool config in `backend/pyproject.toml` (Task 1).
- Produces: `scripts/check.ps1` — run from the repo root; `Set-Location backend`, then runs `ruff check .`, `ruff format --check .`, `mypy app`, `pytest -m "not integration"` in order, stopping with exit code 1 on the first failure (`if ($LASTEXITCODE -ne 0) { exit 1 }` after each).

- [ ] **Step 1: Run the gates and confirm what fails**

Run (repo root, venv active): `powershell -ExecutionPolicy Bypass -File scripts\check.ps1`
Expected on first run: possibly ruff/mypy findings; tests pass.

- [ ] **Step 2: Fix findings** until the script exits 0. Do not silence rules globally; per-line `# noqa`/`# type: ignore[code]` only with a reason comment.

- [ ] **Step 3: Write `.github/workflows/ci.yml`**

Trigger on `push` and `pull_request`. One job on `ubuntu-latest`: checkout, `actions/setup-python` with `python-version: "3.11"`, `pip install -e ".[dev]"` in `backend`, then the same four commands as `check.ps1`. A second job `integration` uses `services:` for `pgvector/pgvector:pg16` and `redis:7-alpine` with health options, writes env vars matching `.env.example`, and runs `pytest -m integration`.

- [ ] **Step 4: Verify locally**

Run: `powershell -ExecutionPolicy Bypass -File scripts\check.ps1`
Expected: exit code 0; pytest shows unit tests passed and integration deselected. (CI itself runs once the repo is pushed to GitHub — there is no remote yet; report that as not yet verified.)

- [ ] **Step 5: Commit**

```powershell
git add scripts .github backend
git commit -m "ci: add lint, type-check, and test gates"
```

---

### Task 5: Beginner docs, architecture, threat model, phase report

**Files:**
- Create: `README.md`, `docs/architecture.md`, `docs/threat-model.md`, `docs/phase-reports/phase-0.md`

**Interfaces:**
- Consumes: everything above. Every command written must be one actually run in Tasks 1–4.

- [ ] **Step 1: Write `README.md`.** In plain language for a beginner (CLAUDE.md §3.3): what DropGenius is (2–3 lines), prerequisites with how to check each (`python --version`, `docker --version`, `ollama --version`), first-time setup, daily start/stop, running checks, and what `/health` vs `/ready` mean. Each command block says which folder it runs in. Include the PowerShell execution-policy note: if `Activate.ps1` is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. Include a "Current status: Phase 0 — no agents yet" section and a "Known limitations" section (no GPU → vLLM not planned locally; CI unverified until pushed).

- [ ] **Step 2: Write `docs/architecture.md`.** PRD §13 diagram, annotated with what exists now vs. which phase adds each box; the storage table from CLAUDE.md §11; the decisions made in this plan (app factory, readiness via `to_thread`, Ollama native not in Docker, frontend deferred to Phase 3, Langfuse arriving in Phase 2).

- [ ] **Step 3: Write `docs/threat-model.md`.** Assets (business data, API credentials, approval integrity, ad/supplier money); trust boundaries (browser ↔ API, API ↔ LLM, API ↔ external providers, retrieved web content); top threats from PRD §9 and §19 each mapped to its mitigation and the phase that delivers it; what Phase 0 already enforces (localhost-only ports, SecretStr, safe write defaults, production placeholder check, no error-message leakage on `/ready`).

- [ ] **Step 4: Write `docs/phase-reports/phase-0.md`** in the CLAUDE.md §19 "After implementation" format: implemented items, files created/moved, decisions, exact commands, test results with real pass/skip counts from the last runs, env vars, limitations, security/cost notes, and the suggested next phase (Phase 1 — backend, database, authentication). Do not start Phase 1.

- [ ] **Step 5: Final verification**

Run from repo root: `powershell -ExecutionPolicy Bypass -File scripts\check.ps1`; `docker compose --profile core up -d`; `cd backend; python -m pytest -v`; `git status`
Expected: check script exit 0; full pytest run shows all tests passed, including integration; `git status` shows only the new docs and no `.env`.

- [ ] **Step 6: Commit**

```powershell
git add README.md docs
git commit -m "docs: add README, architecture, threat model, and Phase 0 report"
```

---

## Phase 0 exit criteria (PRD §15) → where met

| Exit criterion | Proven by |
|---|---|
| Application starts locally | Task 2 Step 5 smoke run |
| Health endpoint works | `test_health_ok`, `/ready` tests, Task 3 Step 7 |
| Tests and CI run | `scripts/check.ps1` exit 0 (Task 4); CI workflow committed, runs on first push |
| Project structure and coding standards | Tasks 1, 4 |
| Environment settings and `.env.example` | Task 1 |
| Docker Compose for local dependencies | Task 3 |
| Initial architecture and threat model | Task 5 |
