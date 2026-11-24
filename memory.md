# memory.md — DropGenius AI project memory

> **Read this first in every new session.** It records where the project stands, what's pending,
> how the work is done, and the machine-specific traps already solved.
> Update it at the end of every phase, and whenever a task finishes or a decision is made.
> The specs are in `PRD.md`, `CLAUDE.md` and `FREE_APIS_AND_AGENT_TOOLS.md`. Each phase's details are in `docs/phase-reports/`.

_Last updated: 2026-11-24 (Phase 4: all 10 tasks done; final review next)_

---

## 1. Where the project stands

The PRD has **12 phases (0–11)**. **4 are done (0, 1, 2, 3)**: Phase 3 = 3a research backend + 3b dashboard (merged 2026-11-23). Phase 4 is next; phases 5–11 are pending.

| Phase | What it builds | Status |
|---|---|---|
| 0 | Repo foundation: FastAPI skeleton, `/health` + `/ready`, Docker Postgres/Redis, ruff/mypy/pytest, CI, docs | ✅ **Done**, merged to `main` |
| 1 | Database (SQLAlchemy + Alembic), login/logout (opaque session tokens), RBAC admin/operator/viewer, audit log, products + suppliers API, create-admin CLI | ✅ **Done**, merged to `main` (`cdf0585`) |
| 2 | LLM provider (Ollama, vLLM-compatible), structured output + validation, guardrails, tool registry, Langfuse tracing, first AI feature `POST /api/v1/ai/extract-product` | ✅ **Done**, merged to `main` (`5d7c3a8`) |
| 3 | Product research agent (Google Trends RSS, SearXNG, YouTube…) + first Next.js dashboard | ✅ **Done**: 3a (`b0e05c3`) + 3b dashboard merged to `main` |
| 4 | Supplier discovery agent (manual/CSV first, CJ/Alibaba only with real access) | 🟡 **in progress**: 9 of 10 tasks done (branch `phase-4-supplier-discovery`) |
| 5 | Product validation: deterministic Decimal cost/margin calculator | ⏳ |
| 6 | LangGraph workflows + human-approval interrupts + checkpoints | ⏳ |
| 7 | Store (WooCommerce, read-only first) + marketing drafts, approval-gated | ⏳ |
| 8 | OpenTelemetry + Prometheus + Grafana + Observer agent | ⏳ |
| 9 | Evaluation agent: datasets, Langfuse scores, CI regression gates | ⏳ |
| 10 | Redis caching, pgvector, durable checkpoints, vLLM profile if a GPU ever exists | ⏳ |
| 11 | Sales analytics, backups, security hardening, deployment | ⏳ |

**Tests at the last full run (merged `main`, 2026-11-23):** backend 280 passed, dashboard 89 passed (`scripts\check.ps1` runs both), 0 failed. They need Docker up; the live Ollama test needs Ollama running and is SKIPPED otherwise.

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

### ▶ IN PROGRESS: Phase 4, supplier discovery (branch `phase-4-supplier-discovery`)

- **Plan:** `docs/superpowers/plans/2026-11-23-phase-4-supplier-discovery.md`.
- **Ledger** (commits and every Ruling): `.superpowers/sdd/2026-11-23-phase-4-supplier-discovery/progress.md`.
- **Done and committed (2026-11-23), Tasks 1–9 of 10:**
  1. Migration 0004 `supplier_offers`: Numeric money, one currency per offer, CHECKs, one preferred offer per product.
  2. Manual offer API. Suppliers are found or created by case-insensitive name, new ones start unverified, and every write is audited.
  3. `supplier-compare-v1`: landed cost = price + shipping only when both are known; ranked only within a currency, with no FX; missing fields listed; confidence bands.
  4. CSV import with preview, all-or-nothing:
     - errors give the spreadsheet row and a fixed message, never the cell value;
     - at most 200 rows;
     - one `offer.imported` audit event.
  5. `POST /offers/{id}/prefer`. A product row lock prevents a deadlock, proven by a 2-thread test. Plus admin-only `POST /suppliers/{id}/verification` with a reason (5–500 characters), audited with old/new/reason.
  6. `GET /products/{id}/supplier-leads`: SearXNG results, never stored, with the real status passed on.
  7. Dashboard product page with a comparison table grouped by currency, "Unknown" for missing values. Proxy allowlist extended; 240 KiB body cap for imports only.
  8. Add-offer form (blanks sent as null), CSV import with preview, a "Mark preferred" confirm, and a leads panel. Template at `frontend/public/supplier-offers-template.csv`.
  9. `/suppliers` page. Only admins see "Change verification" (dialog with status plus a required reason).
- **Tests at the last runs:** backend 355 passed, dashboard 123 passed. Lint, types and build are clean.
- **Dev DB is upgraded to 0004** (`alembic upgrade head` done).
- **Task 10 done (2026-11-24):** live check 19/19 pass (`scratchpad\e2e-suppliers.ps1`); docs written (README §9, architecture 41–46, threat model T27–T29, `docs/phase-reports/phase-4.md`). **Next: fresh opus final review → fix pass → merge.**
- (Older notes on Task 10 follow.)
  - The live-check script is `scratchpad\e2e-suppliers.ps1`. The scratchpad may be wiped; if so, re-create it.
  - What it does:
    - creates an e2e admin, plus an operator via `POST /users`;
    - starts the backend on 8010 and `next start` on 3000;
    - through the dashboard: a manual offer with unknowns; a CSV preview, then a bad-row 422, then an import of 3 rows (INR, INR, USD);
    - checks the comparison (landed 120.00 / 125.50, USD alone, an unknown-shipping offer not ranked);
    - marks an offer preferred;
    - an operator verifying gets 403; an admin verifying with a reason works, and the audit row is checked with psql;
    - leads status;
    - the product and suppliers pages render.
  - First run: 4/4 setup steps passed, then the script hit a **PowerShell 5.1 quirk**: `@(Invoke-RestMethod …)` does not unroll a JSON list; use `… | ForEach-Object { $_ }`. The script was fixed. The **re-run was stopped by the owner**, so it needs to run again.
  - Then the docs:
    - README: new section "Suppliers (Phase 4)", with later sections renumbered;
    - `docs/architecture.md` decisions 41–45: offer model, no FX, compare v1, CSV all-or-nothing, admin-only verification;
    - `docs/threat-model.md`: T27 CSV injection/oversize, T28 verification spoofing, T29 fabricated supplier data;
    - `docs/phase-reports/phase-4.md`, including the optional keys CJdropshipping and Alibaba (neither needed).
  - Then commit, run `task-done 10`, a fresh opus final review, one fix pass, a `--no-ff` merge to main, update memory, and report to the owner with the "Rulings I made" and "Deferred minors" lists.
- **Lesson:** never run integration tests while a background full-suite run is going. Both rebuild the same `dropgenius_test` DB.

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
