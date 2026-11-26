# memory2.md — Session log for 2026-11-25

> This is a log of today's session. `memory.md` is still the main project memory (phases, rules, environment fixes).
> Read `memory.md` first, then this file, to pick up where this session stopped.

---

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

## 7. How to resume

Say **"resume"**. Claude will read `memory.md` and this file, check the staged files still exist, and start Phase 6 Tasks 5–6.
