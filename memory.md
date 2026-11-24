# memory.md — DropGenius AI project memory

> **Read this first in every new session.** It records where the project stands, what's pending,
> how the work is done, and the machine-specific traps already solved.
> Update it at the end of every phase, and whenever a task finishes or a decision is made.
> The specs are in `PRD.md`, `CLAUDE.md` and `FREE_APIS_AND_AGENT_TOOLS.md`. Each phase's details are in `docs/phase-reports/`.

_Last updated: 2026-11-24 (Phase 5: tasks 1–4 committed; Task 4 full check pending)_

---

## 1. Where the project stands

The PRD has **12 phases (0–11)**. **5 are done (0–4)**: Phase 4 supplier discovery was merged 2026-11-24. Phase 5 is next; phases 6–11 are pending.

| Phase | What it builds | Status |
|---|---|---|
| 0 | Repo foundation: FastAPI skeleton, `/health` + `/ready`, Docker Postgres/Redis, ruff/mypy/pytest, CI, docs | ✅ **Done**, merged to `main` |
| 1 | Database (SQLAlchemy + Alembic), login/logout (opaque session tokens), RBAC admin/operator/viewer, audit log, products + suppliers API, create-admin CLI | ✅ **Done**, merged to `main` (`cdf0585`) |
| 2 | LLM provider (Ollama, vLLM-compatible), structured output + validation, guardrails, tool registry, Langfuse tracing, first AI feature `POST /api/v1/ai/extract-product` | ✅ **Done**, merged to `main` (`5d7c3a8`) |
| 3 | Product research agent (Google Trends RSS, SearXNG, YouTube…) + first Next.js dashboard | ✅ **Done**: 3a (`b0e05c3`) + 3b dashboard merged to `main` |
| 4 | Supplier discovery agent (manual/CSV first, CJ/Alibaba only with real access) | ✅ **Done**, merged to `main` (`984e989`) |
| 5 | Product validation: deterministic Decimal cost/margin calculator | 🟡 **in progress**: 4 of 8 tasks committed |
| 6 | LangGraph workflows + human-approval interrupts + checkpoints | ⏳ |
| 7 | Store (WooCommerce, read-only first) + marketing drafts, approval-gated | ⏳ |
| 8 | OpenTelemetry + Prometheus + Grafana + Observer agent | ⏳ |
| 9 | Evaluation agent: datasets, Langfuse scores, CI regression gates | ⏳ |
| 10 | Redis caching, pgvector, durable checkpoints, vLLM profile if a GPU ever exists | ⏳ |
| 11 | Sales analytics, backups, security hardening, deployment | ⏳ |

**Tests at the last full run (merged `main`, 2026-11-24):** backend 362 passed, dashboard 125 passed (`scripts\check.ps1` runs both), 0 failed. They need Docker up; the live Ollama test needs Ollama running and is SKIPPED otherwise.

---

## 2. Pending tasks (do these next, in order)

### ✅ DONE (2026-11-23): security hardening, merged to `main` (`6878c0d`)

- Requested by the owner: check `docs/safety.md` against the code, audit, and fix.
- Plan: `docs/superpowers/plans/2026-11-21-security-hardening.md`.
- Fixed:
  - S1: the kill switch blocks research.
  - S2/S3: login protection.
    - At most 2 password checks run at once; the slot is taken *before* the DB lookup.
    - 20 attempts per address per window.
    - Unknown emails are never audited, including in the rate-limited event.
  - S4: 256 KiB body cap (413).
  - S5/S6: masking.
    - Covers phones (never touching UUIDs or timestamps), Google keys, quoted secrets, Basic auth, and Unicode emails.
    - The regexes are bounded.
  - S7: GETs never write.
  - S8: YouTube key sent in a header, no redirects.
  - S9: `hide_parameters`.
  - H1: security headers.
  - H2: docs off in production.
  - H3: images pinned by digest.
  - H4: `.gitignore`.
  - H5: CA export skips distrusted and expired roots (188 kept, 94 expired).
- `docs/safety.md` was rewritten against the code (✅ built / 🔜 planned, safe incident steps), and the threat model was updated.
- A fresh opus review ran with one fix pass. **278 tests passed.**
- Deferred to Phase 11:
  - Per-address limit behind a proxy (shared address; X-Forwarded-For).
  - 500 responses lack security headers.
  - `Cache-Control` keyed on `/api/` (breaks under a `root_path`).
  - Redis password.
  - pip-audit.
- **Owner action:** install the latest Python 3.11.x (3.11.9 lacks stdlib security fixes), then rebuild `backend/.venv`.

### ✅ DONE (2026-11-23): Phase 3b, the dashboard, merged to `main`

- Report: `docs/phase-reports/phase-3b.md`.
- **Run it:** README §8. Two windows: backend, then `cd frontend; npm run dev`. Open http://127.0.0.1:3000.
- Live check 24/24, plus a backend-down check. A fresh review found 0 critical, 3 important (2 fixed, 1 deferred to Phase 11) and 9 minor.
- **Deferred minors from the Phase 3b review:**
  - A 409 on shortlist leaves the page stale.
  - No `?expired=1` note on a server-side redirect.
  - ConfirmDialog doesn't restore focus.
  - No test for a 5k-character title.
  - Retry gives no feedback.
  - The Origin check trusts Host (needs `DASHBOARD_ORIGIN` at deployment).
  - The proxy buffers chunked bodies before the cap.
  - The concurrency tests could hang.
  - No `X-Request-ID` is forwarded from the dashboard.
  - Per-IP login limit behind the dashboard: forward a trusted client address in Phase 11.

### ✅ DONE (2026-11-24): Phase 4, supplier discovery, merged to `main` (`984e989`)

- **Report:** `docs/phase-reports/phase-4.md`. Usage: README §9.
- **Run once after pulling:** `alembic upgrade head` (migration 0004). The dev DB is already at 0004.
- **Live check 19/19** (`scratchpad\e2e-suppliers.ps1`).
- **Fresh review:** 0 critical, 5 important (all fixed with RED→GREEN tests), 12 minor.
  - Found a flaky test: same `now()` in one test transaction. Fixed.
  - `check.ps1` now prints failing test names (`-rfs`).
- **Tests:** backend 362, dashboard 125.
- **Deferred minors (Phase 4 review):**
  - CSV row numbers are wrong after a multi-line cell.
  - A non-UTF-8 (Excel cp1252) CSV garbles accents.
  - CSV currency is case-sensitive, and any 3 letters are accepted.
  - JPY-style currencies are rounded on display.
  - An empty CSV gives no feedback.
  - The import audit lacks offer IDs.
  - The add-offer form ignores a typed name when an existing supplier is also picked; supplier lists load only 100.
  - The leads route imports the private `_guarded`.
  - VerificationDialog allows the same status again and doesn't restore focus.
  - Supplier-name matching: Python vs Postgres `lower()`, inner spaces.
  - **Left as a ruling:** a name-only supplier match is still reused with its status.
- **Optional keys** (not needed): CJdropshipping API key, Alibaba Open Platform app (needs approval).

### ▶ IN PROGRESS: Phase 5, product validation (branch `phase-5-product-validation`)

- **Progress (2026-11-24):** Tasks 1–4 of 8 are committed.
  - Task 1: `pricing-v1`. Matches the hand-worked fixtures to the cent (break-even 674.77 when the price includes tax, 571.84 when it excludes it).
  - Task 2: `risk-rules-v1`.
  - Task 3: migration 0005 and GET/PUT `/pricing/assumptions` (PUT is admin-only; versioned; never updated in place).
  - Task 4 (`3df7483`): `POST/GET /products/{id}/validations`.
    - Uses the preferred offer and the latest settings, and stores a frozen text snapshot.
    - The product status follows the recommendation, and the validation is audited.
    - An offer in another currency is not calculated.
    - Its tests pass: 21 in `test_validation_api.py`, including the API giving 251.31 / 674.77.
- **⚠ Task 4's completion check was stopped by the owner twice** (2026-11-24; the second time right after Docker was started). Its ledger line is still missing. The full suite takes about 3 minutes, so run it in the background or warn the owner first. Resume:
  1. Run `powershell -ExecutionPolicy Bypass -File scripts\check.ps1`.
  2. If it's green, run `task-done … 4 f8d38992` (BASE f8d3899), using the executing-plans skill's `task-done` script.
- **Ledger** (commits and Rulings): `.superpowers/sdd/2026-11-24-phase-5-product-validation/progress.md`.
- **Next:**
  - Task 5: admin override, `POST /products/{id}/decision` with a reason.
  - Task 6: pricing settings page (percent to rate via string maths; the proxy gets PUT for that one path).
  - Task 7: validation panel.
  - Task 8: docs and live check.
- **Dev DB needs `alembic upgrade head` (0005)** before the live check.
- **Shell tip:** bash heredocs break when the text contains apostrophes. Write the script with the Write tool and run it as a file.

(Original plan notes:)

- **Plan written:** `docs/superpowers/plans/2026-11-24-phase-5-product-validation.md` (already on main), 8 tasks:
  1. `pricing-v1` calculator with hand-worked fixtures.
  2. `risk-rules-v1`.
  3. Versioned `pricing_assumptions` plus the `product_validations` tables (migration 0005).
  4. Validate against the preferred offer, storing a snapshot.
  5. Admin override with a reason.
  6. Pricing settings page.
  7. Validation panel.
  8. Docs and live check.
- **Start:** branch `phase-5-product-validation` off main, then executing-plans (Native).
- **Task 1 rule:** hand-calculate the fixture numbers first, and verify them by hand before trusting the code.
- No keys needed.

### ⏳ AFTER ALL PHASES (owner request, 2026-11-23): Apple-style UI redesign

- The owner asked for the "best Apple-app-style UI" once **all phases (0–11) are finished**. Not before; the functional phases come first.
- Use the installed design skills in `.claude/skills/`:
  - `apple-design` (main);
  - `emil-design-eng`, `animate`, `choreograph`, `review-animations`, `break-ui`, `mobile-native`.
- Scope:
  - Restyle every dashboard page: typography, spacing, materials and depth, motion with reduced-motion support.
  - Keep behaviour and tests green. Don't weaken the security rules: text-only rendering, no token in JS.
- Plan it like a phase: writing-plans, then TDD for any behaviour change, then a visual check in the browser.

### Deferred minor items (known, accepted for now)

- Phase 0:
  - Readiness failures aren't logged server-side.
  - `RequestIDMiddleware` is a `BaseHTTPMiddleware`, so 500s lack `X-Request-ID`. Move to pure ASGI and `re.fullmatch` before structured logging.
  - `check.ps1` leaves the shell inside `backend\`.
  - `$ErrorActionPreference=Stop` can throw on native stderr.
  - Changing `POSTGRES_PASSWORD` after the volume exists does nothing.
- Phase 1:
  - Email lower-casing isn't enforced by a DB CHECK.
  - The `IntegrityError`→409 race path is untested.
  - `authenticate()` commits inside the service without saying so in its docstring.
  - Per-email login lockout can be abused to lock out a known admin (a per-IP limiter now exists; it only slows this down).
  - Passwords with non-ASCII characters are unverified through PS 5.1.
- Phase 2:
  - Small models (llama3.2 3B) often leave `name` null even when it's obvious; consider a larger model when hardware allows.
  - Trace tags aren't set (optional per Langfuse best practices).
  - `trace_url` retries the Langfuse project lookup on every request while Langfuse is down (up to about 5 s plus retries). Cache failures.
  - The masking key-name check misses flattened attribute keys, `cookie`/`private_key`, and span events. There's no test for emails in the generation span input.
  - An `OLLAMA_BASE_URL` ending in `/v1` gets `/v1` appended, which causes a 404 and a misleading "ollama pull" hint.
  - The test that enables tracing instruments OpenAI for the rest of the test process (an order dependency).
  - `.env.example` should note that `TLS_USE_SYSTEM_TRUST_STORE` exists because of Windows/antivirus.
  - The extract-product minimum length (20) is checked before cleaning, so zero-width-only text reaches the model.
  - **Known limit (documented):** the quote check proves a quote exists, not that it supports the feature. Injection detection is heuristic.
- Phase 3a (from the final review):
  - Interactive AI and research share one model slot without waiting.
  - `RESEARCH_LLM_TIMEOUT_SECONDS` isn't cross-checked against the run timeout.
  - SearXNG reports `success` even when its engines failed (should read `unresponsive_engines`).
  - Trend candidates over `max_candidates` are dropped silently.
  - YouTube id check accepts Unicode; future dates get full freshness; naive trend dates are parsed as local time.
  - The YouTube key travels as a query parameter (should be the `X-Goog-Api-Key` header).
  - The 0.9 fuzzy dedupe merges "iphone 15 pro" and "iphone 16 pro".
  - A stale but alive run shows `running` forever, and recovery writes on viewer GETs.
  - API tests share one session.
  - Connector calls aren't separate Langfuse tool spans.

---

## 3. How the work is done (the process)

- **Skills used:** superpowers (brainstorming → writing-plans → executing-plans → requesting-code-review → finishing-a-development-branch), test-driven-development, and the Langfuse skill ("docs first": check the installed SDK and current docs, never from memory).
- **Per phase:**
  1. Write a plan in `docs/superpowers/plans/YYYY-MM-DD-<phase>.md`.
  2. The owner approves it.
  3. Build on a branch `phase-N-...`, task by task. Each test is written first and seen to fail (RED), then passes (GREEN).
  4. One commit per task. Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
  5. A fresh-reviewer final review, then one fix pass.
  6. Merge to `main` locally.
- **Ledger:** `.superpowers/sdd/<plan>/progress.md` (git-ignored). It records "Task N: complete" lines and every `Ruling:` (a decision made on the owner's behalf). After any interruption, trust the ledger and `git log` over memory.
- **Execution style:** the owner chose "native" (inline) execution, meaning Claude builds every task itself and then a fresh reviewer checks the whole branch.
- **The owner is a beginner:** explain in plain language, give exact Windows PowerShell commands and say which folder to run them in, and ask before anything destructive or costly (CLAUDE.md §3.3).
- **Git:** the identity is repo-local (`vijayaramakrishnan64`). There's no GitHub remote yet, so CI has never run.

---

## 4. Machine and environment facts (already solved — don't rediscover)

| Fact | Consequence / fix |
|---|---|
| Windows 11, PowerShell **5.1**, Python 3.11.9, Node 24, Docker Desktop, Ollama 0.40 | Write commands for PS 5.1 (no `&&`, no `-SkipHttpErrorCheck`) |
| **7.6 GB RAM, i3-1215U, no GPU** | Model `llama3.2:latest` (3B) only, one call at a time, 120 s timeout. vLLM not possible locally. Self-hosted Langfuse is impossible (needs about 16 GB) |
| **AVG Antivirus "Web/Mail Shield" intercepts HTTPS** (issuer "AVG Web/Mail Shield Root") | **pip:** `python -m pip install --use-feature=truststore ...` (pip has since been upgraded and uses it). **App:** `truststore` with `TLS_USE_SYSTEM_TRUST_STORE=true` (default). **Node/npx:** `$env:NODE_OPTIONS="--use-system-ca"` |
| `localhost` resolves to IPv6 first; Docker and uvicorn listen on IPv4 | Always use **`127.0.0.1`** (`localhost` stalls 3–5 s) |
| Docker Desktop can be stopped | When tests show 40+ SKIPPED, start Docker Desktop, then `docker compose --profile core up -d` |
| Llama 3.2 speed | About 35–50 s per extraction. The full test suite takes about 60 s because it includes a 42 s live test |
| PS 5.1 quirks | `(Invoke-RestMethod ...) \| Format-Table` needs the parentheses. Strings from `Get-Content` carry hidden properties: cast with `[string]`. Use `Get-Credential` for passwords, never type them inline (they'd be saved to PSReadLine history) |
| `openai` 3.x runs on **`httpx2`** | Test fakes use `httpx2.MockTransport` |
| `langfuse.openai` patches OpenAI **in place** (process-wide) | Tracing on/off is an explicit flag (`make_provider(settings, tracing_enabled=...)`), not a client class |
| FastAPI 0.162 creates `fastapi.endpoint` OTel spans | `traced_workflow` starts from an empty OTel context, so each AI workflow is a Langfuse trace root |
| Langfuse keeps one client per public key per process | Tests use unique fake public keys. `tests/conftest.py` blanks the Langfuse keys so tests never export |
| Langfuse project | Cloud, **HIPAA region** `https://hipaa.cloud.langfuse.com`, keys in `.env` (never in chat or git). Fetch traces with `npx langfuse-cli api observations list --trace-id <id> --fields core,basic,io,metadata,model,usage,trace_context,metrics` (keys loaded from `.env` into that process only) |
| Test database | `dropgenius_test`, created and **rebuilt every test run** (Alembic downgrade/upgrade). Never keep data there. The dev DB is `dropgenius` (migrated to `0001`). The owner hasn't yet created an admin in the dev DB |
| PS 5.1 sends and reads JSON as ISO-8859-1 unless a charset is given | Always `-ContentType "application/json; charset=utf-8"`; the server adds `charset=utf-8` to replies |
| Docker Desktop **and** Ollama may be stopped after a reboot | Start Docker Desktop; `ollama serve` (hidden window). Poll `/health` when starting uvicorn (a cold start can take more than 8 s) |
| **AVG also intercepts HTTPS inside Docker containers** | `scripts/export-ca-bundle.ps1` exports the Windows-trusted roots (282, incl. AVG) to `infra/certs/ca-bundle.pem` (git-ignored). SearXNG mounts it with `SSL_CERT_FILE=/certs/ca-bundle.pem`. **Run the script before `docker compose --profile research up -d`**, and re-run it if certificates change |
| SearXNG needs `SEARXNG_SECRET` | Generated into local `.env` (never committed). Compose fails loudly if it's unset. `.env.example` has a placeholder and instructions |
| mypy failures can be hidden by `\| tail` in a command chain | Run `python -m mypy app` **unpiped** before committing (a Task 2 commit slipped through this way and was fixed in `e124540`) |
| `defusedxml` has no type stubs | mypy override in `pyproject.toml` (`ignore_missing_imports` for `defusedxml.*`) |
| ruff flags `random` in tests (S311) | Allowed for `tests/**` (seeded test data only) |
| **Port 8000 is used by the owner's other project `supoclip-backend` (Docker)** | Run DropGenius on `--port 8010` while it runs. Don't stop the owner's containers. The README should mention choosing another port |
| Serena MCP (code-navigation tools) not connecting | Probably needs `uv`/`uvx` (not installed). The owner was told how to install it and reconnect with `/mcp`; until then, use lean targeted reads |
| Architecture diagram `docs/architecture.svg` (hand-written SVG) + `docs/architecture.png` | Update the SVG at the end of each phase, then re-export: `"C:Program Files (x86)MicrosoftdgeApplicationmsedge.exe" --headless=new --disable-gpu --hide-scrollbars --window-size=1640,1120 --screenshot="<repo>docsrchitecture.png" "file:///<repo path, spaces as %20>/docs/architecture.svg"` |
| Starlette prefers `httpx2` for TestClient | The deprecation warning is filtered in `pyproject.toml`; switching TestClient to httpx2 is possible later |

---

## 5. Key decisions so far (why things are the way they are)

- **Modular monolith** (FastAPI). Sync SQLAlchemy and plain `def` routes, because psycopg async breaks on Windows' Proactor loop.
- **Opaque session tokens** (SHA-256 stored), 8 h expiry, real logout. Not JWT.
- **Login protection:**
  - Unknown email and wrong password look identical, and both run argon2.
  - 5 failures per email per 15 min → 429.
  - Redis down → 503 (fail closed).
  - Only the first blocked attempt per window is audited.
- **Responses never echo secrets:** 422 errors show no input, `/ready` shows exception class names only, and `hide_input_in_errors` is set on settings.
- **Clients can't set trust or workflow fields:** `extra="forbid"`; product status starts at `candidate`, supplier at `unverified`.
- **AI output:**
  - JSON-schema-constrained, Pydantic-validated, 1 repair retry, then 502.
  - Untrusted text sits in a random-boundary data block in the *user* message.
  - Injection signals become warnings.
  - Features must quote the source verbatim, and quotes that are themselves instructions are dropped (llama3.2 was seen obeying an injected line and citing it).
- **Kill switch** `AGENTS_ENABLED`. Write tools need `EXTERNAL_WRITES_ENABLED=true` **and** `DRY_RUN=false` (Phase 2 has no write tools).
- **Langfuse Cloud** (owner's choice; laptop too small to self-host). Masking on export: emails → `[EMAIL]`, keys/bearer → redacted, sensitive JSON keys → `[REDACTED]`, token counts kept. The root input is a summary, not the pasted text. `user_id` is a UUID.
- **Phase 3a decisions so far:**
  - Connectors return explicit statuses (`success`/`partial`/`unavailable`/`not_configured`/`error`) and never fake data.
  - Warnings are fixed text, never exception strings, so keys can't leak.
  - Evidence keeps its URL (http/https only), `retrieved_at` and `published_at`.
  - Score v1 = trend momentum (0–40, log of traffic) + evidence breadth (0–30, distinct domains excluding trends.google.com) + freshness (0–20) + source diversity (0–10). "Competition" is reported as not measured.
  - Names are normalised with symbol marks (™ ® ©) dropped before NFKC, and near-duplicates (ratio ≥ 0.9) are merged.
- **Live trace audit passed** (2026-11-13, trace `738449c66581844211029633fad676fb`): root span → generation nesting, model and usage present, 0 emails, 0 secret keys, 0 bearer tokens.
- **Review fixes (2026-11-14):**
  - Malformed model replies now give a 503, never a 500.
  - Sentences containing instruction-like text are removed from the evidence pool, and the name and category must be stated in the text.
  - JSON replies declare `charset=utf-8`, and README commands send it (otherwise PowerShell 5.1 breaks `é`, `°`, `™`).

---

## 6. Useful commands (PowerShell)

```powershell
# project folder
docker compose --profile core up -d                       # start Postgres + Redis
powershell -ExecutionPolicy Bypass -File scripts\check.ps1 # lint + types + all tests
# backend folder
.\.venv\Scripts\Activate.ps1
python -m alembic upgrade head                            # apply migrations (dev DB)
python -m app.cli create-admin --email you@example.com    # first admin (asks password twice)
uvicorn app.main:app --reload                             # run server -> http://127.0.0.1:8000/docs
python -m pytest -rs                                      # all tests (SKIPPED = services down)
python -m pytest -m llm_live -rs                          # only the slow live Ollama test
```
