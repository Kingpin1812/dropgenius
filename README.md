# DropGenius AI

An AI-assisted dropshipping operations platform. Specialised agents will research
products, compare suppliers, calculate margins with plain (non-AI) code, draft
store listings and marketing, and **always wait for your approval** before
anything spends money or publishes.

> **Current status: Phase 0 — foundation only.** There are no AI agents yet.
> What works today: the backend server starts, reports its health, and checks
> that its database (Postgres) and cache (Redis) are reachable.
> See `PRD.md` for the full roadmap and `docs/phase-reports/phase-0.md` for what was built.

---

## 1. What you need installed

Open **PowerShell** and check each one:

| Tool | Check command | Why |
|---|---|---|
| Python 3.11+ | `python --version` | Runs the backend |
| Docker Desktop | `docker --version` | Runs Postgres and Redis for you |
| Git | `git --version` | Version history |
| Ollama | `ollama --version` | Local AI models (used from Phase 2) |

Docker Desktop must be **running** (whale icon in the system tray) before you start the services.

## 2. First-time setup (do once)

All commands below are for **PowerShell**. Each block says which folder to run it in.

**a) Create your local settings file** — in the project folder (`ai drop shipping agent`):

```powershell
Copy-Item .env.example .env
```

`.env` holds your local settings and, later, your API keys. Git ignores it, so it
never gets uploaded. `.env.example` is the template with placeholders only.

**b) Create the Python environment and install packages** — in the `backend` folder:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -c requirements-lock.txt -e ".[dev]"
```

> If `Activate.ps1` is blocked with a "running scripts is disabled" error, run this once and try again:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
>
> If pip fails with `CERTIFICATE_VERIFY_FAILED` (antivirus or a proxy inspecting HTTPS), upgrade pip using the
> Windows certificate store, then retry the install:
> `python -m pip install --use-feature=truststore --upgrade pip`

## 3. Every day: start and stop

**Start the database and cache** — in the project folder:

```powershell
docker compose --profile core up -d
docker compose ps        # wait until both show "healthy"
```

**Start the backend server** — in the `backend` folder, with the venv active (`.\.venv\Scripts\Activate.ps1`):

```powershell
uvicorn app.main:app --reload
```

Leave that window open. Open a **second** PowerShell window to talk to it:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready
```

Expected:

```text
status version env
------ ------- ---
ok     0.1.0   development

status checks
------ ------
ready  @{postgres=ok; redis=ok}
```

You can also open http://127.0.0.1:8000/docs in a browser for interactive API docs.

> Use `127.0.0.1`, not `localhost`. On Windows, `localhost` may try IPv6 first and
> wait several seconds before falling back.

**Stop everything:** press `Ctrl+C` in the server window, then in the project folder:

```powershell
docker compose --profile core stop
```

Your data is kept in Docker volumes and is still there next time you start.

## 4. What `/health` and `/ready` mean

- **`/health`**: "Is the server process alive?" It always answers `ok` if the server is running. It does not touch the database.
- **`/ready`**: "Can the server do real work?" It checks Postgres and Redis (2-second limit each).
  - All good → HTTP **200**, `"status": "ready"`.
  - Anything down → HTTP **503**, `"status": "not_ready"`, and each check says `ok`, `timeout`, or `error: <type>`.
    Error details are deliberately short so passwords in connection strings never leak.

> **When something is down, PowerShell shows red error text.** That's expected, not a broken command.
> `Invoke-RestMethod` treats any 503 as an error and prints the JSON inside a red `WebException`.
> To see the status code and body plainly, use:
> `curl.exe -s -i http://127.0.0.1:8000/ready`

Every response also carries an `X-Request-ID` header. Later phases use it to follow
one request through logs and traces.

## 5. Running the checks

**All quality checks** (lint, formatting, type check, unit tests) — in the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```

It ends with `All checks passed.` or names the step that failed.

**Integration tests** (need the Docker services running) — in the `backend` folder:

```powershell
.\.venv\Scripts\python.exe -m pytest -m integration -rs
```

If the services are not running this test is **skipped** (shown as `SKIPPED`), not passed.

**Everything at once** — in the `backend` folder: `.\.venv\Scripts\python.exe -m pytest -rs`

## 6. Configuration

All settings live in `.env` (copied from `.env.example`). The important ones right now:

| Variable | Default | Meaning |
|---|---|---|
| `APP_ENV` | `development` | `development`, `test`, or `production` |
| `DATABASE_URL` | local Docker Postgres | Must not keep the `change-me` password in `production` (the app refuses to start) |
| `REDIS_URL` | local Docker Redis | Cache / coordination |
| `DRY_RUN` | `true` | Integrations only *simulate* writes |
| `EXTERNAL_WRITES_ENABLED` | `false` | Master switch for real external changes |
| `AGENTS_ENABLED` | `true` | Kill switch for agent execution |

API keys for YouTube, WooCommerce, Telegram, etc. stay empty until the phase that uses them.

## 7. Project layout

```text
backend/            FastAPI app (app/) and tests (tests/unit, tests/integration)
docs/               architecture, threat model, phase reports, plans
scripts/check.ps1   run all quality checks
docker-compose.yml  local Postgres (pgvector) + Redis
.env.example        configuration template (placeholders only)
PRD.md, CLAUDE.md, FREE_APIS_AND_AGENT_TOOLS.md   product spec and engineering rules
```

## 8. Known limitations

- No agents, database tables, login, or dashboard yet. These arrive in Phases 1–3.
- No NVIDIA GPU was detected on the development machine, so vLLM is not planned locally; Ollama will be used.
- The GitHub Actions CI workflow is committed but has not run yet: it runs on the first push to GitHub.
- The default database password `change-me` is for local development only.
