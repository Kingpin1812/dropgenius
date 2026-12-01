# memory2.md — Session log for 2026-11-25

> This is a log of today's session. `memory.md` is still the main project memory (phases, rules, environment fixes).
> Read `memory.md` first, then this file, to pick up where this session stopped.

---

## 000. UPDATE 2026-11-30 (resume)
- Docker was down after a reboot; I started it.
- The Phase 8 agent had stopped when the session ended, with uncommitted partial work in its worktree (plan + telemetry start). It was resumed with the same rules.
- **Phase 7c Task 3 DONE (committed):**
  - AI drafting agent + `/marketing/generate`;
  - **a real hole was fixed:** injected "facts" could unlock a forbidden claim. The rules now ignore instruction-like fact sentences as evidence.
  - Tests: rules 36, marketing API + generation 31.
- **Phase 7c Task 4 DONE (committed):**
  - Dashboard "Marketing drafts" panel: generate, cards with Must fix / Check, edit = new version, history, admin approve or reject.
  - 225 dashboard tests; lint, types and build clean.
- **Phase 7c Task 5:** docs committed `ae14eab`. They cover README §14, decisions 66–68, T39–T40 and `docs/phase-reports/phase-7c.md`.
  - **Live check passed** with real llama3.2:
    - 4 channels in 117 s, 0 findings;
    - the deceptive typed ad was blocked (guarantee, urgency, price) and approving it gave 409;
    - the clean ad was approved;
    - the hostile description produced harmless copy;
    - 0 server errors and 0 servers left running.
  - **The first full check failed** because the shared Postgres restarted mid-run: a backend process exited with code 2 and 302 tests errored with "recovery mode". At that moment both suites (mine and the Phase 8 agent's) were running in the 4 GB Docker VM. **Rule: never run two full backend suites on the shared Postgres at once.** I told the Phase 8 agent.
  - The rerun was started once the Phase 8 run had ended.
- **Fresh opus final review of 7c:** started in the background (range `28d4e6e..ae14eab`).
- **Phase 9 plan drafted** in the scratchpad (`2026-11-30-phase-9-evaluation.md`), 7 tasks:
  1. datasets;
  2. evaluators and runner (live/replay);
  3. baselines, CLI and the release gate in CI;
  4. Langfuse scores and an optional judge;
  5. `eval_runs` table (migration 0011) and the API;
  6. dashboard Evaluations page;
  7. live check and docs.
  It will be committed on `phase-9-evaluation` once 7c is merged.
- **Phase 8 agent:** 2 tasks committed (OTel core, Prometheus `/metrics`); providers, spans and the Observer are in progress.
- **7c gates passed** (backend 609, shop 74, dashboard 225, shop web 56, build clean), so Task 5 is done (`8a60b56`).
- **7c final review: "with fixes"** (0 critical, 8 important). **Fix pass done (uncommitted while the full check runs):**
  - **Rules v2:**
    - the same cleanup (normalisation) for draft and facts;
    - only the operator's key facts can allow a claim; supplier text never can;
    - whole-word and negation-aware exemptions;
    - more price formats (/-, INR, rupees, ₨, $ with a currency check);
    - CamelCase and lower-case hashtags; more claim phrases; `%` numbers.
  - **Approval re-checks** against today's price and rules (409 and refreshed findings).
  - **Saves:** the product row is locked while a version is saved.
  - **Generate:** the DB transaction ends before the model calls, and the channels already written are kept when the model stops midway.
  - **Dashboard:** AI drafting gets a 10-minute proxy timeout; a 504 refreshes the panel; key facts are shown on the card and in the review dialog; history shows each version's text and findings; review errors appear inside the dialog.
  - Docs: README §14, decisions 66/67, T39/T40 and the phase report (with a final review section) are corrected.
- **Phase 8 DONE by the parallel agent:** branch `phase-8-observability`, 8 commits up to `bd16b88`, 526 tests passed.
  - Its live check passed: Jaeger shows 29 spans from the request down to the provider; it also covered Langfuse, Prometheus alerts, Observer incidents, Grafana, and a secret scan with 0 hits.
  - It uses decisions 70–79 and T45–T48.
  - **Its fresh opus review is running.**
  - Expected merge conflicts: `api/v1/__init__.py`, `main.py`, `config.py`, README, `.env.example`, architecture and threat-model docs.
- **Phase 9:** worktree `C:\Users\ASUS\Desktop\dropgenius-phase9`, branch `phase-9-evaluation` (from 7c `8a60b56`). The plan is committed (`987c686`, `04b69ab`; decisions 80–82, T49–T50).
  - Task 1's test file is written there (uncommitted); its implementation is not started.
  - The main backend venv imports the worktree's code when run from `dropgenius-phase9\backend`.
  - After 7c and 8 merge to main, merge main into `phase-9-evaluation`.
- **Next:** check result → commit the fix pass → merge 7c → Phase 8 review fixes → merge 8 → Phase 9.

## 00. CHECKPOINT 2026-11-27 (today's process; saved on the owner's request; READ THIS FIRST)

### Done today
1. **Phase 7b (DropGenius → DropShop listings): finished and MERGED to `main` (`6a68245`).**
   - Tasks 3–5 were built:
     - the `publish_listing` workflow;
     - the dashboard listing panel;
     - docs (README §13, decisions 62–65, T37–T38) and the report `docs/phase-reports/phase-7b.md`.
   - **Live check passed:** dry run → 0 products in DropShop; live → 1 hidden draft with the same id; wrong version 409; publish again 409; no key in the logs.
   - **Fresh review, then one fix pass (`d43749a` "fix(listings): final review fixes"):**
     - a duplicate SKU links only our identical draft;
     - a timeout after sending is checked: linked / "Can't reach" / "Unknown…";
     - 3xx and non-JSON answers are clean rejections;
     - the approval shows description, image, currency and a price-vs-calculated warning.
   - Final checks: backend **542**, shop API 74, dashboard **210**, shop web 56.
   - `memory.md` is updated (Phase 7b ✅, its deferred minors, 7c next, Phase 8 in parallel).
2. **Phase 8 (observability) is being built IN PARALLEL by a separate agent** (owner asked "create another agent parallel do other phase"):
   - worktree `C:\Users\ASUS\Desktop\dropgenius-phase8`, branch `phase-8-observability` (from main `daa4576`);
   - its own DBs `dropgenius_p8`/`_p8_test`; ports 8011, Grafana 3001, Prometheus 9090, OTel 4317/4318;
   - no migrations; it never touches main or the memory files.
   - **When it reports:** fresh review of its branch, then merge after 7c (watch `main.py`, `pyproject`/lock, `docker-compose.yml`, README), then `git worktree remove`.
   - At save time it had made no commits yet and was still working.
3. **Phase 7c (marketing drafts)** on branch **`phase-7c-marketing`** (plan `docs/superpowers/plans/2026-11-27-phase-7c-marketing-drafts.md`, `ba1fb70`; ledger `.superpowers/sdd/2026-11-27-phase-7c-marketing-drafts/progress.md`):
   - **Task 1 done (`beebdf9`):** content rules `app/guardrails/marketing.py` (`marketing-rules-v1`), 35 tests.
   - **Task 2 done (`18fa465`):**
     - `marketing_drafts` (migration **0010**, **applied to the dev DB `dropgenius`**);
     - manual versions, history and admin review API (`app/api/v1/marketing.py`, `services/marketing.py`, `schemas/marketing.py`); 18 tests.
   - **Task 3 IN PROGRESS (stopped by the owner mid-step; code written, NOT committed, tests not yet confirmed green):**
     - new: `backend/app/agents/marketing_copy.py` (the drafting agent) and `backend/tests/integration/test_marketing_generate.py` (13 tests, **RED was seen**: all 13 failed before the code);
     - modified: `app/api/v1/marketing.py` (`generation_lock` + `POST /products/{id}/marketing/generate`), `app/schemas/marketing.py` (`GenerateIn`, `GenerateOut`), `app/api/v1/ai.py` (`_raise_http` renamed to `raise_llm_http`, shared).
     - A broken import in `marketing.py` was fixed just before the stop. The import list now includes `GenerateIn` and `GenerateOut`.
     - **To resume:**
       1. `ruff check --fix`, `ruff format`, `mypy app`.
       2. Run `REQUIRE_SERVICES=1 pytest tests/integration/test_marketing_generate.py tests/integration/test_marketing_api.py tests/unit/test_ai*.py` (the AI route rename must still pass).
       3. Fix if needed, commit, then `task-done 3`.

### Still to do (in order)
1. **Phase 7c:**
   - finish Task 3 (above);
   - Task 4: the dashboard "Marketing drafts" panel (generate, cards with findings, edit = new version, history, admin approve/reject; "Drafts only: nothing is posted anywhere"; allowlist additions);
   - Task 5: docs (README section, decisions 66–68, T39–T40, `phase-7c.md`) + live check (real Ollama if running);
   - then the fresh review → fix pass → `--no-ff` merge → memory.md.
2. **Phase 8:** wait for the parallel agent's report → fresh review → fix → merge.
3. **Phases 9** (evaluation), **10** (cache/pgvector), **11** (analytics, backups, security, deployment).
4. **Apple-style UI redesign.**

### Environment notes from today
- Docker must be started after a reboot (`Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"`, then `docker compose --profile core --profile research up -d`).
- The full backend suite takes about 4.5–7.5 minutes (slower while the Phase 8 agent also runs tests). Run it in the background, not with a 590 s timeout.
- The automatic agent worktree tool fails on this Windows path (case `c:\` vs `C:/`). Use `git worktree add` manually.

## 0. (previous) CHECKPOINT (2026-11-26)

### Done
- **Phase 6** (workflows + approvals): merged to `main` (`15e1f24`).
  - All final-review fixes were made: ready_for_listing, locks, orphan runs, live payload, migration 0008.
- **Phase 7a** (DropShop, our own shop): merged to `main` (`8bc76c3`).
  - Shop API `shop/api` (port 8020, DB `dropshop` at migration 0005) and shop website `shop/web` (port 3100, `/admin`).
  - Start and stop with `scripts\start-dropshop.ps1` / `stop-dropshop.ps1`. README §12; report `docs/phase-reports/phase-7a.md`.
  - Review fixes:
    - integration keys always create drafts and can change only their own drafts;
    - product `version` (a stale save gives 409);
    - SKU race → 409;
    - per-shopper order limit;
    - unpaid orders expire after 30 minutes;
    - the safe stop script;
    - 422 responses don't echo input.
  - Tests: shop API 74, shop web 56; DropGenius backend 469, dashboard 189; live check passed.
- **Phase 7b** (DropGenius → DropShop listings), on branch **`phase-7b-store-listings`**:
  - plan `docs/superpowers/plans/2026-11-26-phase-7b-store-listings.md` (`63179cb`);
  - ledger `.superpowers/sdd/2026-11-26-phase-7b-store-listings/progress.md`.
  - **Task 1 done (`486a4e4`):**
    - `app/stores/` (base, dropshop adapter, fake); settings `DROPSHOP_API_URL/WEB_URL/API_KEY`; `GET /api/v1/store/status`.
    - The adapter never sends `status`.
  - **Task 2 done (`9a248f1`):**
    - `listings` table (migration **0009**, applied to the dev DB `dropgenius`);
    - `GET/PUT /api/v1/products/{id}/listing` (with a suggestion), 17 tests;
    - the shared `product` fixture moved to `tests/integration/conftest.py`.

### UPDATE 2026-11-27: Task 3 DONE and committed
- The full suite (525) had 1 failure: `test_locked_while_pending_or_published[pending_approval]`, caused by the new release-stuck rule. The test now creates a real waiting run, and a new test covers the release.
- Full suite time: 279 s (the earlier cut-off was a one-off).
- **Task 4 DONE:**
  - The dashboard "Listing in DropShop" panel: store status, form, preview, save, request approval, statuses.
  - Approvals shows `publish_listing`; the workflow box filters `kind=product_pipeline`. Dashboard tests: 209.
- **Task 5 DONE (`735d3eb`):**
  - Docs: README §13, decisions 62–65, T37–T38, `docs/phase-reports/phase-7b.md`.
  - **Live check passed:**
    - dry run → DropShop has 0;
    - live → 1 draft in DropShop with the same id, hidden from shoppers;
    - wrong version 409; publish again 409; 0 key lines in the logs.
  - Full `check.ps1`: backend 526, shop API 74, dashboard 209, shop web 56, all green.
- **2026-11-27: PHASE 7b MERGED to main (`6a68245`).**
  - Fix pass: a duplicate SKU links only our identical draft; an uncertain send is "Unknown"; non-JSON/3xx answers are rejections; the approval shows description, image, currency and the price-vs-calculated warning.
  - Backend 542, dashboard 210.
- **PHASE 7c in progress** on branch `phase-7c-marketing` (ledger `.superpowers/sdd/2026-11-27-phase-7c-marketing-drafts/`):
  - **Task 1 done (`beebdf9`):** `app/guardrails/marketing.py`, 35 tests.
  - **Task 2 done:** `marketing_drafts` (migration **0010**, applied to the dev DB); manual versions, history and admin review API; 18 tests.
  - **Next:** Task 3 (AI drafting agent + `/marketing/generate`), Task 4 (dashboard panel), Task 5 (docs + live check).
- **PARALLEL AGENT (owner request 2026-11-27, "create another agent parallel do other phase"): Phase 8 is being built by a separate agent.**
  - Worktree: `C:\Users\ASUS\Desktop\dropgenius-phase8`, branch `phase-8-observability` (from main `daa4576`).
  - **Its rules:**
    - no migrations; its own DBs `dropgenius_p8` / `dropgenius_p8_test` (its own copy of `.env`, DB name changed);
    - ports 8011/3010, Grafana 3001, Prometheus 9090, OTel 4317/4318;
    - it never touches main, other branches or the memory files; architecture decisions from 70, threats from T45.
  - **When it reports:** review its branch (fresh reviewer), then merge after 7b/7c. Watch for merge conflicts in `backend/app/main.py`, `pyproject.toml`/lock, `docker-compose.yml`, README.
  - **Afterwards:** remove the worktree (`git worktree remove`).
  - (The automatic tool worktree failed on Windows path case; a leftover empty worktree in `.claude/worktrees` was removed.)
- **Phase 7c Task 1 staged** in `scratchpad/t7c1/`: `tests/unit/test_marketing_rules.py` and `app/guardrails/marketing.py`.
  - On the 7c branch: copy the tests in, see them fail, then copy the code.
- **Phase 7c Task 2 staged** in `scratchpad/t7c2/`:
  - `tests/integration/test_marketing_api.py`;
  - migration `0010_marketing_drafts.py`; `app/models/marketing.py`; `app/schemas/marketing.py`; `app/services/marketing.py`; `app/api/v1/marketing.py`.
  - Wiring needed on the branch: export `MarketingDraft` (+ `MARKETING_CHANNELS`) from `app/models/__init__.py`, and include the router in `app/api/v1/__init__.py`.
- **Phase 7c plan written** (untracked; commit it on a `phase-7c-marketing` branch after the 7b merge): `docs/superpowers/plans/2026-11-27-phase-7c-marketing-drafts.md`, 5 tasks:
  1. content rules `marketing-rules-v1`;
  2. versioned `marketing_drafts` (0010) + admin review;
  3. AI drafting agent (Ollama, structured, guardrails, tracing) + the generate endpoint;
  4. the dashboard Marketing panel;
  5. docs + live check.
  - Nothing is ever posted.
- **ALL 5 TASKS OF 7b DONE. Now:** the fresh final review is running in the background. Then one fix pass, the `--no-ff` merge to main, a memory.md update, then Phase 7c.

### (history) Task 3 code written
- Written:
  - `app/workflows/listing.py`;
  - the runner builds its graph by `run.kind` (store param; `FAILED_OUTCOMES`);
  - `workflows.py`: `continue_run` (public, passes the store from the `get_store` dependency) and the `kind` filter;
  - `writes_mode` in `app/stores/__init__.py`;
  - `POST /products/{id}/listing/publish` and `release_if_stuck` in `api/v1/listings.py` and `services/listings.py`.
- `test_listing_workflow.py`: **17/17 pass**; ruff and mypy clean.
- **The full suite showed 1 failure (`F` at ~27%) and now runs longer than 590 s** (it was about 200 s). Investigating before commit.

### Earlier note: Phase 7b Task 3 (publish workflow); stopped here
- **Written, NOT committed:** `backend/tests/integration/test_listing_workflow.py` (17 tests). It was run and **all 17 fail (RED seen)**.
- **Still to write (the GREEN step):**
  1. **`backend/app/workflows/listing.py`:**
     - `build_listing_payload(db, product_id, *, settings)`: product, listing fields, `ready_approval_id`, `store:"dropshop"`, `writes: "live"|"dry_run"`.
     - The graph `request_approval → await_approval → execute`. Execute:
       - pending → wait;
       - rejected → listing back to `draft`, outcome `rejected_by_admin`;
       - stale or a hash mismatch → `mark_stale`, listing `draft`, outcome `stale`;
       - product `ready_for_listing_at` None → outcome `not_ready`, error "The product is no longer ready for listing", listing `draft`;
       - `claim_execution` once;
       - dry run → listing `dry_run`, approval outcome "Dry run: DropShop was not called";
       - live → `store.create_draft` → listing `published` (store_name, store_product_id, published_at), outcome `listed` or `already_in_store`, approval outcome "Created in DropShop as a draft";
       - `StoreError` (or store None → "DropShop is not connected") → listing `failed` with the error, outcome `store_error`, audit `listing.publish_failed` (never the key).
  2. **`runner.run_pipeline`:**
     - read `run.kind` first and build the matching graph (product_pipeline → `build_pipeline`, publish_listing → the listing graph); add a `store` param;
     - publish state is `{run_id, product_id, actor_id}`;
     - `_apply`: outcomes `store_error` and `not_ready` also mean failed.
  3. **`api/v1/workflows.py`:** `_continue` passes `request.app.state.store`; `GET /workflows` gets an optional `kind` filter.
  4. **`api/v1/listings.py`:** `POST /products/{id}/listing/publish` (Writer).
     - Lock the product; `recover_orphaned_runs`.
     - 409s:
       - "Approve the product first (it is not ready for listing)";
       - "Save the listing first";
       - "A workflow is already active for this product" (any kind);
       - "This listing is already in the shop".
     - Create a `WorkflowRun(kind="publish_listing")`, set the listing to `pending_approval`, commit, start it in the background → 202.
     - Also: a `pending_approval` listing with no active run goes back to `draft` (orphan release).
- Then: ruff + mypy + all backend tests, commit, `task-done 3`.

### Pending after that
- **7b Task 4:** dashboard listing panel.
  - Store status line, form plus preview, save, "Request approval to publish", status line.
  - ApprovalsList renders `publish_listing`; WorkflowPanel asks for `kind=product_pipeline`; proxy allowlist plus a `kind` query filter.
- **7b Task 5:** docs (README section, decisions 62–65, T37–T38, `phase-7b.md`).
  - Live check: both apps running; the key is passed by process env only, never written to `.env`.
- **7b wrap-up:** fresh final review → one fix pass → `--no-ff` merge → memory.md.
- **Then:**
  - Phase **7c** (marketing drafts + content guardrails, nothing posted);
  - Phases **8** (OpenTelemetry/Prometheus/Grafana/Observer), **9** (evaluation), **10** (cache/pgvector), **11** (analytics, backups, security, deployment);
  - then the **Apple-style UI** redesign.
- **Owner actions later (not needed yet):** to really send listings, create a DropShop API key (Admin → API keys → "Read and write"), set `DROPSHOP_API_KEY` in `.env`, and set `EXTERNAL_WRITES_ENABLED=true` and `DRY_RUN=false`.

## 1. Where things stand

- **Branch:** `phase-6-workflows`. Not merged to `main` yet.
- **Phases 0–5:** done and merged to `main`. Phase 5 merge: `01921ab`.
- **Phase 6 (Workflows and approvals):** 4 of 7 tasks done. The backend is finished; the dashboard is not.
- **Dev database:** at migration `0007` (`alembic upgrade head` already run).
- **Working tree:** clean. Last commit: `b29d557`.
- **App run check:** **paused by the owner** part-way. No results were printed, no servers are left running, and ports 8010 and 3000 are free.

## 2. What was done today

### Phase 5 (finished earlier today)

- Pricing calculator `pricing-v1`, risk rules `risk-rules-v1`, versioned pricing settings, saved validation snapshots, and an admin override.
- After a fresh review and one fix pass, Phase 5 was merged to `main` (`01921ab`; memory update `992a9cc`).

### Phase 6, Tasks 1–4 (backend)

| Task | What | Commit |
|---|---|---|
| 1 | Migration `0007`: the `workflow_runs` and `approvals` tables; `app/workflows/approvals.py` (payload hash, request, decide, execute-once claim, mark stale) | `3a6a026` |
| 2 | `app/workflows/pipeline.py`: LangGraph steps load product → gather leads → wait for a preferred offer → validate → request approval → wait for approval → execute. 11 tests. | `d46f211` |
| 3+4 | `app/workflows/runner.py` (Postgres checkpoints, so runs survive a restart) and `app/api/v1/workflows.py` (`/workflows` and `/approvals` APIs). 15 tests, including a real restart and every way of trying to bypass the approval. | `b40a77c` |

What the approval gate guarantees (each is covered by a test):
- An admin must approve, and must quote the exact `payload_hash` of what they saw. A wrong hash is refused (409).
- An operator cannot approve (403). Deciding twice is refused (409).
- A fake "resume" cannot skip the approval.
- If the details change after approval, the run stops as **stale** and asks again.
- The approved action runs only once.

### Backend debugging session

- Used systematic debugging on the slow backend startup.
- **Result:** no backend bug. Startup takes 10–11 s and the first request warms up in 2–3 s. The 3-minute start seen once could not be reproduced. The likely cause is Docker or antivirus warm-up after a reboot.

### Memory fixes

- A previous save had broken two lines in `memory.md`: `\t` and `\r` in Windows paths turned into a tab and a line break. Fixed in `215132e` and `b29d557`.
- **Lesson:** write paths in memory files with forward slashes (`scratchpad/t56/`).

## 3. What is left (in order)

1. **Phase 6, Tasks 5–6 (dashboard).** The files are staged in the scratchpad (see section 4):
   - Run `wire.py tests` and confirm the new tests fail.
   - Run `wire.py code` and confirm the tests pass.
   - Run lint, typecheck and build, then commit and mark the task done in the ledger.
2. **Phase 6, Task 7:**
   - Docs: a README section "Workflows and approvals", architecture decisions 52–56, threat model T32/T33, and `docs/phase-reports/phase-6.md`.
   - Re-run the live app check (`run-app.ps1`): login, pages, start a workflow, restart the backend while it waits, a wrong hash is refused, approve, and stale after a price change.
3. **Final steps for Phase 6:** a fresh code review, one fix pass, a `--no-ff` merge to `main`, then update `memory.md` and report to the owner.
4. **Phases 7–11.** The owner asked to continue through all of them.
5. **After all phases:** the Apple-style UI redesign using the design skills in `.claude/skills/`.

## 4. Staged files (not in the repo yet)

Folder: `C:/Users/ASUS/AppData/Local/Temp/claude/6dfa9070bdae3ed1/500e7c67-98a0-4184-afd5-1be2a93bc62e/scratchpad/`

- `t56/components/workflows/workflows.test.tsx`: tests for WorkflowPanel (4) and ApprovalsList (3).
- `t56/components/workflows/WorkflowPanel.tsx`: the workflow box on the product page (start, continue, status, link to Approvals).
- `t56/components/workflows/ApprovalsList.tsx`: the Approvals page list and the approve/reject dialog (needs a reason; sends the payload hash).
- `t56/wire.py`:
  - `tests` mode copies the tests and adds allowlist and proxy tests.
  - `code` mode copies the components and wires the allowlist, the proxy query filters (`product_id`, `status`), the types, the "Approvals" menu link, the `/approvals` page, and the panel on the product page.
- `run-app.ps1`: the live app check (backend on port 8010, dashboard on port 3000).

The scratchpad can be wiped by a reboot. If these files are gone, rebuild them from Tasks 5–6 of `docs/superpowers/plans/2026-11-25-phase-6-workflows.md`.

## 5. Things to remember

- **LangGraph:**
  - A step that calls `interrupt()` loses its return value, so create the approval in one step and wait in a separate step.
  - `Command(resume=None)` crashes in langgraph 1.2.20, so always resume with `"continue"`.
- **Tests:**
  - Use the `dropgenius_test` database, never the dev `dropgenius` database.
  - Never run integration tests while a background test run is going.
  - Don't edit frontend files while `scripts/check.ps1` is running.
- **Ports:** use 8010 for DropGenius test servers, because port 8000 belongs to the owner's `supoclip-backend` Docker project. Don't stop that project.
- **After a reboot:** start Docker Desktop, then run `docker compose --profile core --profile research up -d`.
- **Secrets:**
  - Never print API keys or `.env` values.
  - Never turn on `LANGSMITH_TRACING`.
  - Test scripts make random passwords and never print them.

## 5b. OWNER INSTRUCTION (2026-11-26)

- The owner said: **"complete all pending phase … in memory2.md file do in one shot"**. Work through every remaining phase continuously (7a → 7b → 7c → 8 → 9 → 10 → 11, then the Apple-style UI) without stopping to ask between tasks, and **log progress in this file** after each task/phase.
- Still stop for: destructive or irreversible actions, security-sensitive actions, anything that costs money, and keys or accounts the owner must create (list them at the end of each phase).
- Process per phase: plan (writing-plans) → inline TDD on a phase branch → fresh final review → one fix pass → `--no-ff` merge to main → memory.md + memory2.md update.

## 6. Resume log

- **Resumed (2026-11-25), owner said "resume the task":** the staged files were still there. Docker was not running (after a reboot), so Docker Desktop was started. Working on Phase 6 Tasks 5–6.
- **Phase 6 Tasks 5–6 done (`49c42fe`):**
  - Added the Workflow panel on the product page and a new **Approvals** page (menu link "Approvals").
  - The new tests failed first, then passed. Existing product page tests needed their fake backend to answer the new `workflows` request.
  - Full check passed: backend 448, dashboard 187, plus lint, type check and build. Ledger updated.
- **Bug found by the live app check, fixed (`d7b3444`):**
  - **Symptom:** the first "Start workflow" on a fresh database hung forever. This was also why the earlier paused run stopped after 13 requests.
  - **Cause:** LangGraph's one-time table setup ran inside that request. Its `CREATE INDEX CONCURRENTLY` waits for every open transaction holding a snapshot, including the request's own session. Postgres (`pg_blocking_pids`) confirmed it.
  - **Fix:** the setup now runs at backend startup. A request never creates tables; if the setup didn't happen, the request answers 503 ("restart the backend").
  - **Tests:** 5 new regression tests. Full check: backend 453, dashboard 187.
  - The dev DB was checked: no broken index was left behind.
- **Live app check re-run, passed every step:**
  - login and all pages, including **Approvals**;
  - the workflow waits for approval and is still waiting after a backend restart;
  - a wrong version is refused (409);
  - approving marks the product ready for listing;
  - changing the price while it waits gives **stale**;
  - 0 errors in the logs.
- **Task 7 docs done:** README §11 "Workflows and approvals", architecture decisions 52–56, threat model T32/T33, safety.md, the phase report `docs/phase-reports/phase-6.md`, and the `memory.md` update.
- **Now:** fresh code review of the whole Phase 6 branch, one fix pass, merge to `main`.
  - First review attempt stopped early on a network error (no results). Restarted it.
  - **Review result: NOT ready to merge.** The fix pass is in progress on `phase-6-workflows`. Findings:
    - **C1:** approval changes nothing on the product. Validation already sets status "approved"; reject doesn't undo it; operator re-validation resets it.
      - Fix: a separate `products.ready_for_listing_at` + `ready_approval_id`, written only by execute_approved and cleared by any new validation or override.
    - **C2:** two admins deciding at once both succeed. Fix: lock the approval row (and the run row) in decide.
    - **I3:** a decision while the run is still `running` gets stuck. Fix: the runner re-checks the approval under the run lock after the interrupt and resumes itself.
    - **I4:** an orphaned `running` run (crash or restart) blocks the product forever. Fix: `executor_id` (boot id) like research runs; orphans become failed.
    - **I5:** "Continue" is not single-flight. Fix: a conditional UPDATE waiting_input → running in the request.
    - **I6:** stale check misses settings / supplier verification / quote age / product status. Fix: build the payload from live data.
    - **I7:** a pending approval is left when the run fails, and approving it does nothing. Fix: mark it stale when the run ends; decide refuses unless it is the run's current approval.
    - **I8:** missing tests for all of the above.
    - **Minors to fix:**
      - the restart test hangs on a fresh DB (set up checkpoints in a session fixture);
      - `mark_stale` should be conditional;
      - the reject outcome is not recorded;
      - WorkflowPanel stops polling while waiting;
      - ApprovalsList key/reload.
    - **Minors to defer:** the startup setup can wait on other open sessions (no lock_timeout: it would leave an invalid index); the RetryPolicy never fires because SearXNG catches its own errors.
  - **Fix pass done (`36320f8`):**
    - every finding above has a test that failed first (16 new backend tests, 3 new dashboard tests);
    - migration **0008** was applied to the dev DB;
    - full check: backend **469**, dashboard **189**, all green;
    - docs updated (README §11 safety rules, decision 54, T33, phase report "Final review").
  - **2026-11-26:**
    - The owner stopped the first post-fix live check part-way.
    - On "resume": Docker was down after a restart, so I started it, then re-ran the live check in the background. It now also checks "reject then approve" and ready_for_listing.
  - **Next:** live check passes → commit docs → `--no-ff` merge to main → Phase 6 ✅ in memory.md → branch `phase-7a-dropshop` + commit the 7a plan.
- **Phase 7a plan written** (not committed yet; untracked on the phase-6 branch): `docs/superpowers/plans/2026-11-25-phase-7a-dropshop.md`, 9 tasks. Commit it on a new `phase-7a-dropshop` branch after the Phase 6 merge.
- **OWNER DECISION (2026-11-25): build our own shop instead of a paid WooCommerce store.**
  - The owner said: "create own ecommerce website … admin page … CRUD … DropGenius works", with "cart and order with pretend payment", and "just dive in".
  - My calls (stated to the owner):
    - **DropShop** is a separate app: a FastAPI API on port 8020 with its own DB `dropshop` (same Postgres container), plus a Next.js storefront and `/admin` on port 3100.
    - Pretend payment is a "Pay (test mode)" button. No card fields ever.
    - DropGenius connects via a store adapter and a DropShop API key. Products are created as **draft**, only after approval.
  - **Split:**
    - **7a** DropShop (admin CRUD, storefront, cart, checkout, orders);
    - **7b** DropGenius ↔ DropShop adapter (read-only first → listing drafts + preview → approval-gated publish);
    - **7c** marketing drafts + content guardrails (no external posting).
  - The WooCommerce adapter stays possible later (same adapter interface).
  - Order of work: finish the Phase 6 review and merge first.
- **Phase 7 prep (while the review runs; no code yet).** PRD Phase 7:
  - Steps: WooCommerce read-only first → listing drafts + preview → approved product writes → marketing drafts + content guardrails → publishing adapters only after permission/approval tests.
  - Exit criterion: "Approved listings can be created; marketing drafts can be reviewed; publishing remains approval-gated."
- **WooCommerce REST API facts (official docs, checked 2026-11-25):**
  - Base path and version: `/wp-json/wc/v3`.
  - Auth over HTTPS: Basic auth, with the consumer key as username and the consumer secret as password. Plain HTTP needs OAuth 1.0a, so require HTTPS.
  - Creating keys: WooCommerce → Settings → Advanced → REST API → Add key. Permission is Read, Write or Read/Write, and the key acts as the chosen WordPress user.
  - Products:
    - `GET /products` (`per_page`, `page`; totals in the `X-WP-Total` and `X-WP-TotalPages` headers), `GET /products/{id}`, `POST /products`, `PUT /products/{id}`.
    - `status` is one of draft/pending/private/publish, and **create defaults to publish**, so always send `draft`.
    - Prices come back as strings with 2 decimals.
  - Errors are `{code, message, data:{status}}` with 400/401/404/500.
  - The docs mention **no idempotency key** and **no rate limits**, so DropGenius must prevent duplicates itself (SKU + stored external ID + approval execute-once).
  - Health check: `GET /wp-json/wc/v3` (no auth, reachability only), plus `GET /products?per_page=1` to check the key works.

## 6b. Phase 7a progress (branch `phase-7a-dropshop`; ledger `.superpowers/sdd/2026-11-25-phase-7a-dropshop/progress.md`)

- **Task 1 done (`1a6f847`):** `shop/api` skeleton:
  - settings come from the POSTGRES_* keys in `.env`; `/health` and `/ready` (5 s connect timeout);
  - `create-db` CLI; the dev DB `dropshop` is created; test DB `dropshop_test`;
  - Alembic; shop API gates added to `scripts/check.ps1`.
- **Env trap solved:** a new venv's pip (23.1) fails on AVG HTTPS. Fix: `backend\.venv\Scripts\python.exe -m pip --python "<ABSOLUTE path>\shop\api\.venv\Scripts\python.exe" install --upgrade pip`, then install with `-c ..\..\backend\requirements-lock.txt -e ".[dev]"`.
- **Task 2 done (`156878b`):** admin accounts + login.
  - Migration 0001 is applied to the dev `dropshop` DB.
  - `/api/v1/admin/login`, `/logout` and `/me`; rate limit 10 per 15 min; `create-admin` CLI. 13 tests.
- **Task 3 done (`41e754e`):** products + admin CRUD.
  - Migration 0002 is applied to the dev DB. Duplicate SKU returns 409 with the existing id.
  - Search escapes wildcards. 28 tests.
- **Task 4 done (`9b345c0`):** API keys + integration API.
  - Keys `dsk_…`, only the hash is stored, shown once, scope read / read_write, revoke. Migration 0003 is applied to the dev DB.
  - `/api/v1/integration/{me,products}`: no delete; a duplicate SKU returns 409 with the existing id. 39 tests.
- **Task 5 done (`ff2cd7b`):** storefront + orders + test-mode payment.
  - Migration 0004 is applied to the dev DB.
  - Stock is locked and decremented; prices come only from the DB.
  - A token per order (404 without it); "Pay (test mode)"; 10 orders a minute per address.
  - 56 tests, including the two-shoppers-last-unit race.
- **Task 6 done (`db52c93`):** admin orders.
  - List and filter; ship (paid only); cancel (pending or paid, restock).
  - Deleting a product keeps order history. 63 tests. **The DropShop API is complete.**
- **Task 7 done (`85ec6aa`):** shop website `shop/web` (port 3100).
  - Product grid and page, cart (`useCart` on localStorage), checkout.
  - The order page reads the httpOnly `ds_order_<id>` cookie; "Pay (test mode)". 21 tests.
  - Deps copied from `frontend/` (package.json + lock), installed with `npm ci`.
- **Task 8 done:** shop admin area.
  - `/admin/login`; `/admin/products` (add, edit, delete); `/admin/orders` (ship, cancel); `/admin/api-keys` (create, shown once; revoke).
  - Allow-listed `/api/admin/*` proxy. Shop web tests: 54.
- **Task 9 in progress:**
  - Done: `scripts/start-dropshop.ps1` and `stop-dropshop.ps1`; README §12 "DropShop" (later sections renumbered to 16); decisions 57–60; T34–T36.
  - Live check: `scratchpad/run-dropshop.ps1`.
  - **Found by the first live run:**
    - (1) the venv's `python.exe` and `node` start the real server as a CHILD process, so stopping the recorded id left the server running. `stop-dropshop.ps1` now uses `taskkill /PID <id> /T /F`.
    - (2) running the start script through a pipeline hangs, because the servers inherit and hold the pipe. The check now runs it via `Start-Process` + `WaitForExit`.
- **Task 9 done (all 9 tasks of 7a complete):**
  - The live check passed every step:
    - admin login and pages; product → storefront;
    - order and pay (test mode); another browser gets 404; stock 3 → 1; "Only 1 left" 409;
    - ship and cancel with restock;
    - read key 403 on write; read-write key creates a draft; duplicate SKU gives the same id; revoked key 401; cross-site 403;
    - 0 servers left, 0 errors.
  - Full `check.ps1`: backend 469, shop API 63, dashboard 189, shop web 54, **all green**.
  - Also fixed: `check.ps1` had `shop\api` turned into a bell character (Python `\a`), and an older `memory.md` line had the same damage.
  - **Lesson:** never write Windows paths inside Python string literals in helper scripts. Use `chr(92)` or forward slashes.
- **Now:** fresh final review of `main..phase-7a-dropshop` is running (background). Then one fix pass and a `--no-ff` merge.
- **PHASE 7a MERGED to main (`8bc76c3`), 2026-11-26.**
  - The review fix pass (`c35469c`) fixed all 6 important findings plus the 422 echo.
  - Shop API 74, shop web 56; the live check passed.
  - The dev DB `dropshop` is at 0005.
- **Now:** Phase 7b on branch `phase-7b-store-listings` (plan committed there; ledger `.superpowers/sdd/2026-11-26-phase-7b-store-listings/progress.md`).
  - **7b Task 1 done:**
    - store adapter, `/store/status`, settings `DROPSHOP_API_URL/WEB_URL/API_KEY`;
    - the adapter never sends `status` (DropShop refuses it).
  - **7b Task 2 done:**
    - listing drafts: migration 0009, applied to the dev DB `dropgenius`;
    - `GET/PUT /products/{id}/listing` with a suggestion;
    - 17 tests; the shared `product` fixture now lives in `tests/integration/conftest.py`.
  - **Next:** Task 3: the `publish_listing` workflow (approval gate → dry run or a DropShop draft).
- **Phase 7b Task 1 staged** (not in the repo yet), in `scratchpad/t7b1/`:
  - `tests/unit/test_store_adapter.py` (13 tests, MockTransport);
  - `app/stores/{base,dropshop,fake}.py`.
  - On the 7b branch: copy the tests in, see them fail, then copy the code.
- **Phase 7b Task 2 staged** in `scratchpad/t7b2/`:
  - `tests/integration/test_listings_api.py` (about 17 tests);
  - migration `0009_listings.py`; `app/models/listing.py`; `app/schemas/listings.py`; `app/services/listings.py`; `app/api/v1/listings.py`.
  - Wiring still needed on the branch: export `Listing` from `app/models/__init__.py`, include the router in `app/api/v1/__init__.py`, and the settings from Task 1 (`dropshop_web_url`).
- **Phase 7b plan written** (untracked, to commit on branch `phase-7b-store-listings`): `docs/superpowers/plans/2026-11-26-phase-7b-store-listings.md`, 5 tasks:
  1. store adapter + settings `DROPSHOP_API_URL/WEB_URL/API_KEY` + `/store/status`;
  2. `listings` table (0009) + draft API;
  3. `publish_listing` workflow kind (Phase 6 approval gate; dry run unless `EXTERNAL_WRITES_ENABLED=true` and `DRY_RUN=false`; idempotent by SKU; only for `ready_for_listing_at` products);
  4. dashboard listing panel + preview;
  5. docs + live check.

## 7. How to resume

Say **"resume"**. Claude will read `memory.md` and this file, check the staged files still exist, and start Phase 6 Tasks 5–6.
