# memory.md — DropGenius AI project memory

> **Read this first in every new session.** It records where the project stands, what's pending,
> how the work is done, and the machine-specific traps already solved.
> Update it at the end of every phase, and whenever a task finishes or a decision is made.
> The specs are in `PRD.md`, `CLAUDE.md` and `FREE_APIS_AND_AGENT_TOOLS.md`. Each phase's details are in `docs/phase-reports/`.

_Last updated: 2026-12-03 (all phases 0–11 done; Phase 12 (dashboard) and 12b (DropShop website) Apple-style redesigns merged to `main`)_

> **Latest session log: `memory3.md`, top section (2026-12-03).** It covers Phase 12, the dashboard redesign, and the open items. Read it right after this file.

---

## 1. Where the project stands

The PRD has **12 phases (0–11)**, and **all are done** and merged. Phase 7 was split into 7a/7b/7c (owner decision: our own shop, **DropShop**, instead of a paid WooCommerce store; see `memory2.md`). The owner's extra **Phase 12** (Apple-style dashboard redesign) is also merged (2026-12-03).

| Phase | What it builds | Status |
|---|---|---|
| 0 | Repo foundation: FastAPI skeleton, `/health` + `/ready`, Docker Postgres/Redis, ruff/mypy/pytest, CI, docs | ✅ **Done**, merged to `main` |
| 1 | Database (SQLAlchemy + Alembic), login/logout (opaque session tokens), RBAC admin/operator/viewer, audit log, products + suppliers API, create-admin CLI | ✅ **Done**, merged to `main` (`cdf0585`) |
| 2 | LLM provider (Ollama, vLLM-compatible), structured output + validation, guardrails, tool registry, Langfuse tracing, first AI feature `POST /api/v1/ai/extract-product` | ✅ **Done**, merged to `main` (`5d7c3a8`) |
| 3 | Product research agent (Google Trends RSS, SearXNG, YouTube…) + first Next.js dashboard | ✅ **Done**: 3a (`b0e05c3`) + 3b dashboard merged to `main` |
| 4 | Supplier discovery agent (manual/CSV first, CJ/Alibaba only with real access) | ✅ **Done**, merged to `main` (`984e989`) |
| 5 | Product validation: deterministic Decimal cost/margin calculator | ✅ **Done**, merged to `main` |
| 6 | LangGraph workflows + human-approval interrupts + checkpoints | ✅ **Done**, merged to `main` (`15e1f24`) |
| 7 | Store + marketing drafts, approval-gated. Owner's call: **7a** DropShop (own shop: admin CRUD, storefront, cart, test-mode orders), **7b** DropGenius ↔ DropShop adapter (read-only → drafts → approved writes), **7c** marketing drafts + guardrails | ✅ **Done**: 7a (`8bc76c3`), 7b (`6a68245`), 7c (`0fbbc0c`) |
| 8 | OpenTelemetry + Prometheus + Grafana + Observer agent | ✅ **Done**, merged to `main` (`d39c37e`) |
| 9 | Evaluation agent: datasets, Langfuse scores, CI regression gates | ✅ **Done**, merged to `main` (`0475cee`). Report `docs/phase-reports/phase-9.md`; README §15 |
| 10 | Redis caching, pgvector, durable checkpoints, vLLM profile if a GPU ever exists | ✅ **Done**, merged to `main`. Research cache (Redis, research answers only), `/cache` status and clear, retention with `python -m app.cli prune [--apply]`, `scripts/bench.py`; no pgvector or vLLM (decisions 85–86). Report `docs/phase-reports/phase-10.md`; README §16 |
| 11 | Sales analytics, backups, security hardening, deployment | ✅ **Done.** 11a (`57f55fe`, report `phase-11a.md`, README §17) and **11b merged** (`0d65fed`, report `docs/phase-reports/phase-11b.md`, README §17b). 11b added backup/restore-check, security scan, production settings checks, auth matrix tests, `docs/deployment.md` + Caddy template + runbooks, `scripts/e2e-check.ps1` (18/18 PASS) and `bench.py --target shop`. **Nothing deployed.** Backend must stay ONE process (no `--workers`). |
| 12 | Owner extra: Apple-style redesign of the dashboard (tokens, dark mode, sidebar/phone tabs, accessibility) | ✅ **Done**, merged to `main` (`18bc1e1`). Report `docs/phase-reports/phase-12.md`; README §17c. Dashboard tests 284 |
| 12b | Owner extra: the same look for DropShop's website (`shop/web`: storefront + shop admin) | ✅ **Done**, merged to `main` (`d5d998d`). Report `docs/phase-reports/phase-12b.md`; README §17c. Shop website tests 92. `shop/web` has its own copies of `globals.css`/`lib/ui.ts`/guard: keep them in step with `frontend/` |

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

### ✅ DONE (2026-11-25): Phase 5, product validation, merged to `main`

- **Report:** `docs/phase-reports/phase-5.md`. Usage: README §10.
- **Run once after pulling:** `alembic upgrade head` (0005, 0006). The dev DB is already at 0006.
- **What it does:**
  - `pricing-v1` calculator, Decimal only, matching hand-worked fixtures: 251.31 / 674.77 / 2.49 with tax included; 390.69 / 571.84 / 2.18 with tax excluded.
  - `risk-rules-v1` recommendations.
  - Versioned settings (`/settings/pricing`; admins edit).
  - Validation snapshots ("Costs and margin" panel).
  - Admin override with a reason; **an admin decision stands** against operator calculations.
- **Checks:** live check 17/17. Fresh review: 0 critical, 3 important (all fixed), 7 minor.
- **Deferred minors (Phase 5 review):**
  - The rules see rounded CM, so a sub-cent loss can be approved at target 0.
  - Display `toFixed` can differ from the reason text by 0.1%.
  - An offer with no currency gives a vague message.
  - A loss before ads is not called out.
  - Supplier names on old results are read live.
  - A failed history load is silent.
  - `_rate` can return -0.0000.

### ✅ DONE (2026-11-26): Phase 6, LangGraph workflows and approvals, merged to `main` (`15e1f24`)

- **PRD exit criterion:** the "end-to-end research workflow is resumable and cannot bypass required approvals".
- **Scope:**
  - Typed state; nodes research → supplier → validation → approval.
  - A Postgres checkpointer with resume.
  - Bounded retries, timeouts and idempotency.
  - Human-approval interrupts bound to a payload hash (CLAUDE.md §7).
- **New dependencies:** `langgraph` plus `langgraph-checkpoint-postgres`, pinned. Free; no keys.
- **Plan:** `docs/superpowers/plans/2026-11-25-phase-6-workflows.md`, 7 tasks:
  1. Tables plus the approval service.
  2. Pipeline graph.
  3. Runner and workflow API (Postgres checkpoints).
  4. Approval gate API.
  5. Workflow panel.
  6. Approvals page.
  7. Docs and live check.
- **Branch** `phase-6-workflows`. Ledger: `.superpowers/sdd/2026-11-25-phase-6-workflows/progress.md`.
- **Deps** pinned and installed: langgraph 1.2.20, checkpoint 4.3.1, checkpoint-postgres 3.2.0, langchain-core 1.8.0. The lock file is updated.
- The spike confirmed interrupt/resume, a Postgres checkpoint surviving a restart without re-running nodes, and RetryPolicy.
- `langsmith` (pulled in by langchain-core) stays OFF: never set `LANGSMITH_TRACING`.
- **Progress (2026-11-25):** Tasks 1–4 of 7 are done and recorded in the ledger.
  - Task 1: migration 0007 (`workflow_runs` + `approvals`), `app/workflows/approvals.py`.
  - Task 2: `app/workflows/pipeline.py`, 11 tests.
  - Tasks 3+4 (`b40a77c`):
    - `app/workflows/runner.py` (`Checkpoints`: a lazy psycopg pool + PostgresSaver, `setup()` on first use; `run_pipeline`);
    - `app/api/v1/workflows.py`: `/workflows` (start single-flight, get, list, resume input-only) and `/approvals` (list, get, decision: admin only, must quote `payload_hash`, then resume);
    - 15 tests, including a restart from real Postgres and every bypass case.
  - **Dev DB is at 0007** (`alembic upgrade head` done). The dashboard was rebuilt.
  - **Tasks 5–6 (`49c42fe`):** Workflow panel on the product page and an **Approvals** page (nav link). Proxy allows the workflow/approval routes and forwards `product_id`/`status` filters only in their expected shape.
  - **Bug fixed (`d7b3444`), found by the live check:**
    - The first workflow start on a fresh DB hung forever, because `PostgresSaver.setup()`'s `CREATE INDEX CONCURRENTLY` waited for the request's own snapshot.
    - Setup now runs at startup (lifespan). `saver()` only checks the migrations, else 503.
    - 5 regression tests in `tests/integration/test_checkpoints.py`.
    - This overturns the Task 3 ruling "setup on first use".
  - **Task 7:**
    - Docs: README §11 (later sections renumbered), architecture decisions 52–56, threat model T32/T33, safety.md, `docs/phase-reports/phase-6.md`.
    - Live check passed every step: restart while waiting, wrong hash 409, approve → ready for listing, price change → stale, 0 log errors. Script: `scratchpad/run-app.ps1`.
  - **Checks:** backend 453 passed; dashboard 187 passed; lint/types/build clean.
  - **Final review:** not ready at first (2 critical, 6 important). All fixed in `36320f8`, each with a test that failed first; migration **0008** (`products.ready_for_listing_at`/`ready_approval_id`, `workflow_runs.executor_id`) is applied to the dev DB.
    - Checks: backend **469**, dashboard **189**.
    - The live check after the fixes passed every step, including reject-then-approve (200, 409) and ready_for_listing only after execution.
  - **For Phase 7b:** use `products.ready_for_listing_at IS NOT NULL` (never `status == 'approved'`) as "may be listed".
  - **LangGraph gotchas:**
    - A node that calls `interrupt()` loses its return value, so create first and wait in a separate node.
    - `Command(resume=None)` crashes in 1.2.20, so always resume with `"continue"`.
    - Never run `PostgresSaver.setup()` inside a request (it waits for the request's own transaction).
    - A parameterized read leaves a snapshot (`backend_xmin`) until the transaction ends; a plain `SELECT 1` does not.

### ✅ DONE (2026-11-26): Phase 7a, DropShop (our own shop), merged to `main` (`8bc76c3`)

- **Owner decision (2026-11-25):** build our own e-commerce site instead of a paid WooCommerce store. It needs admin CRUD, a storefront, cart and orders with a pretend payment. DropGenius connects to it.
- **Plan:** `docs/superpowers/plans/2026-11-25-phase-7a-dropshop.md`, 9 tasks.
  - DropShop API: FastAPI, port 8020, DB `dropshop`, package `dropshop`, venv `shop/api/.venv`, installed with `-c backend/requirements-lock.txt`.
  - DropShop web: Next.js, port 3100.
  - Test-mode payment only: no card fields.
  - Integration API keys `dsk_…`, scope read or read_write.
- **Branch:** `phase-7a-dropshop` (merged).
- **Result:**
  - Checks: shop API 74 tests, shop web 56; DropGenius unchanged (backend 469, dashboard 189).
  - The live check passed every step; report `docs/phase-reports/phase-7a.md`; README §12.
  - Start and stop: `scripts\start-dropshop.ps1` / `stop-dropshop.ps1`.
  - The dev DB `dropshop` is at migration 0005.
- **Final review fixes:**
  - Integration keys always create drafts and can change only their own drafts.
  - Product `version` (a stale save gives 409).
  - The SKU race returns 409, not 500.
  - The order limit is per shopper (X-Forwarded-For).
  - Unpaid orders expire after 30 minutes.
  - The stop script checks process start times.
  - 422 responses don't echo input.
- **For 7b:**
  - The integration PUT needs `version`.
  - Integration create is always a draft. The store API contract is in `shop/api/dropshop/api/integration.py`.
- **Then:**
  - **7b:** a DropGenius store adapter for DropShop. Read-only first; then listing drafts with a preview; then an approval-gated create as a **draft** in DropShop, only for products with `ready_for_listing_at`.
  - **7c:** marketing drafts and content guardrails.

### ✅ DONE (2026-11-27): Phase 7b, DropGenius listings into DropShop, merged to `main` (`6a68245`)

- `app/stores/` adapter, `/store/status`, `listings` (migration **0009**, applied to the dev DB), workflow kind `publish_listing` behind the Phase 6 approval gate.
- Dry run unless `EXTERNAL_WRITES_ENABLED=true` and `DRY_RUN=false`. Only for products that are ready for listing; creates DropShop **drafts** only.
- A duplicate SKU links only our identical draft; an uncertain send is recorded as "Unknown".
- Checks: backend 542, dashboard 210. The live check passed (dry run → 0 in the shop; live → 1 hidden draft). Report `docs/phase-reports/phase-7b.md`; README §13.
- **Owner action to send for real:** a DropShop key in `.env` (`DROPSHOP_API_KEY`) plus both flags.

### ✅ DONE (2026-12-01): Phase 7c, marketing drafts with content guardrails, merged to `main` (`0fbbc0c`)

- Four channels (product copy, social, email, ad), written by the local model or typed. They are saved as versions (`marketing_drafts`, migration **0010**).
- They are checked by **`marketing-rules-v2`** (`app/guardrails/marketing.py`). **Only the operator's key facts can allow a claim.** Text is normalised against disguises.
- Review is admin-only, needs a reason, and applies to the latest version only. **Approval re-checks today's price and rules.**
- **Nothing is ever posted.**
- Checks: backend 664 (+1 skipped live-Ollama test), dashboard 230, shop 74 + 56. The live check with llama3.2 passed.
- Report: `docs/phase-reports/phase-7c.md`; README §14; decisions 66–68; T39–T40.
- **Rule learned:** never run two full backend test suites on the shared Postgres at once (it restarted mid-run once).

### ▶ NEXT (as of 2026-12-03): everything planned is merged, including Phases 12 and 12b. Nothing is scheduled.

Options to offer the owner (none started):
- the deferred minors of Phases 12 and 12b (`docs/phase-reports/phase-12.md` and `phase-12b.md`, "Final review");
- the owner's optional actions (keys, backups schedule, going live per `docs/deployment.md`).

### ✅ DONE (2026-12-03): Phase 12b, DropShop website gets the same look, merged to `main` (`d5d998d`)

- **Where it is described:** plan `docs/superpowers/plans/2026-12-03-shop-ui.md`, report `docs/phase-reports/phase-12b.md`.
- **What changed:**
  - `shop/web` copies the dashboard's tokens, `lib/ui.ts` and guard;
  - storefront: a sticky `.material` header, and the test-mode footer pinned by a test;
  - shop admin: `components/admin/AdminNav.tsx` (sidebar + phone tabs; "View shop" is never current).
- **Screenshot tool:** `scripts/ui-screenshots.py --target shop` (ports 8020 + 3100). The draft test product with SKU `UICHECK-LONG` is reused across runs.
- **Review fix that also touched the dashboard:** the dark `--card-shadow` must never be `none` (it voids focus rings on card links). Both guards now test this.

### ✅ DONE (2026-12-03): Phase 12, Apple-style UI redesign of the dashboard, merged to `main` (`18bc1e1`)

- **Where it is described:** report `docs/phase-reports/phase-12.md`, README §17c, spec `docs/superpowers/specs/2026-12-03-apple-ui-design.md`, plan `docs/superpowers/plans/2026-12-03-apple-ui.md`.
- **Tokens:** semantic colour tokens with light/dark values in `frontend/app/globals.css`. Dark mode follows the OS. Use `bg-surface`, `text-label-2`, `bg-accent-fill`, never raw Tailwind palette colours: `lib/palette-guard.test.ts` fails on them, and on `bg-fill` + `text-label-2` (below AA).
- **Shared styles:** `frontend/lib/ui.ts` (`FOCUS`, `BUTTON_*`, `CARD`, `INPUT`, `LINK`, `PAGE_TITLE`…).
- **Shell:** the sidebar and phone tabs live in `components/AppNav.tsx`.
- **Screenshot tool:** `scripts/ui-screenshots.py` (Playwright 1.65.3 in `.tools-venv`, Edge channel). It needs free ports 3000 and 8010, and leaves one `ui-shot-…` admin per run.
- **Dashboard tests:** 283.

The original request (kept for history):

- The owner asked for the "best Apple-app-style UI" once **all phases (0–11) are finished**. Not before; the functional phases come first.
- Use the installed design skills in `.claude/skills/`:
  - `apple-design` (main);
  - `emil-design-eng`, `animate`, `choreograph`, `review-animations`, `break-ui`, `mobile-native`.
- Scope:
  - Restyle every dashboard page: typography, spacing, materials and depth, motion with reduced-motion support.
  - Keep behaviour and tests green. Don't weaken the security rules: text-only rendering, no token in JS.
- Plan it like a phase: writing-plans, then TDD for any behaviour change, then a visual check in the browser.

### Deferred minor items (known, accepted for now)

- Phase 7c (marketing):
  - The generation lock works only within one server process, and its map is never pruned.
  - No facts snapshot is stored per version (findings are re-computed at approval instead).
  - The index on `product_id` is redundant.
  - The GET response has no `versions` map.
  - The rules work in English only and miss paraphrased claims; a human still reads every approved version.
- Phase 7b (listings):
  - A lost execution claim is labelled "listed".
  - The status line ignores a read-only key scope.
  - The store currency is not compared with the pricing currency.
  - No row locks in execute and save_draft (the hash keeps it safe).
  - `GET listing` does orphan recovery.
  - The store id is not checked as a UUID.
  - The audits lack approval and run ids.
  - The panel doesn't poll.
  - `resume` passes no store.
  - No https check for non-local DropShop URLs.

- Phase 7a (DropShop):
  - Order total overflow gives a 500 for absurd prices (NUMERIC(12,2) totals).
  - Checkout validation messages are generic (city 120 vs 100; `.local` emails; more than 20 lines).
  - The cart quantity select is wrong when stock is lower than the cart.
  - No paging (cart 100, storefront 48, admin 200).
  - Alerts show behind open dialogs.
  - Some double-click guards use state, not refs.
  - The orders route counts characters, not bytes; the login route has no body limit.
  - One cookie per order.
  - The login limiter is per email only.
  - `order_items` has no timestamps.
  - X-Forwarded-For can be spoofed (fine locally; a trusted proxy comes in Phase 11).

- Phase 6:
  - The first-ever startup's checkpoint setup can wait for another open DB session. A timeout is not used because it would leave an invalid index.
  - The `gather_leads` RetryPolicy never fires, because the SearXNG connector handles its own errors.
  - The approvals list shows only the first 50 pending (no paging).
  - Decision audits record `request_id=None`.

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
| Architecture diagram `docs/architecture.svg` (hand-written SVG) + `docs/architecture.png` | Update the SVG at the end of each phase, then re-export: `"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --headless=new --disable-gpu --hide-scrollbars --window-size=1640,1120 --screenshot="<repo>\docs\architecture.png" "file:///<repo path, spaces as %20>/docs/architecture.svg"` |
| Tailwind 4: `outline-none` is plain `outline-style: none` | Use `outline-hidden` for focus styles: Windows contrast themes drop box-shadow rings and need the transparent outline it keeps (Phase 12 review) |
| `next dev` writes an untracked `frontend/AGENTS.md` (Next's own agent notes) | Leave it uncommitted unless the owner wants it; Next re-creates it if deleted |
| Escapes written through a Python heredoc get mangled again (`\b` lost, `\n` became a real newline, which broke a test file in Phase 12) | Write regexes and `\n` with the Edit or Write tool only |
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
