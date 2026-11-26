# Phase 6 Report — LangGraph workflows and approvals

Date: 2026-11-25 · Branch: `phase-6-workflows` · Plan: `docs/superpowers/plans/2026-11-25-phase-6-workflows.md` · Spec: `PRD.md` §15 Phase 6; `CLAUDE.md` §6–7

## What was implemented

- **One supervised workflow per product** (LangGraph `StateGraph`, typed state). Its steps:
  1. load the product;
  2. gather supplier leads (bounded retries);
  3. wait for a preferred offer (at most 3 waits);
  4. validate costs and margin (Phase 5 calculator);
  5. stop if rejected; otherwise **request an admin approval** and wait;
  6. run the approved action: mark the product **ready for listing**.
- **Checkpoints in PostgreSQL** (`PostgresSaver`). A workflow that is waiting survives a backend restart and continues where it stopped, without repeating earlier steps.
- **Human approval is a real workflow state.** Each approval is stored with the exact action payload and its SHA-256 hash:
  - only an admin can decide, and must give a reason;
  - the decision must quote the hash it was shown;
  - before running, the payload is rebuilt from the database; any change makes the approval **stale**;
  - the action runs **once**.
- **API:**
  - `POST /workflows/product-pipeline`, `GET /workflows`, `GET /workflows/{id}`, `POST /workflows/{id}/resume`;
  - `GET /approvals`, `GET /approvals/{id}`, `POST /approvals/{id}/decision` (admin only).
- **Dashboard:**
  - a **Workflow** box on each product page (start, step, continue, result);
  - a new **Approvals** page, where an admin sees exactly what will happen and approves or rejects it with a reason.

**PRD Phase 6 exit criterion: "End-to-end research workflow is resumable and cannot bypass required approvals."** ✅ Met.
- **Resumable:** a test on real PostgreSQL and the live check both restarted the backend while a workflow waited; it then finished normally.
- **Cannot bypass approval:** each of these is tested:
  - a wrong hash is refused;
  - an operator gets 403;
  - deciding twice is refused;
  - a "continue" cannot skip the approval;
  - a change after approval makes it stale;
  - a second run of an approved action does nothing.

**Timeouts and limits:**
- leads use the research connectors' HTTP timeouts and up to 3 attempts;
- each run is limited to 25 graph steps and 3 offer waits;
- database connections time out after 5 s.

## Live verification (2026-11-25, this laptop)

The real backend (port 8010) was run with the built dashboard (port 3000):

| Check | Result |
|---|---|
| Login and the Research, Products, Suppliers, Pricing and **Approvals** pages | ✅ all 200 |
| Start the workflow at 999.00 | ✅ stops at "Waiting for an admin to approve" |
| **Restart the backend** while it waits | ✅ still waiting afterwards |
| What the approval shows | ✅ landed **370.00**, contribution **251.31**, break-even **674.77**, "approved", supplier verified (same as the Phase 5 hand calculation) |
| Approve with a wrong version | ✅ refused (**409**) |
| Approve the real version | ✅ product **approved** ("ready for listing"), executed once |
| Price changed while waiting, then the old version approved | ✅ run stops: "Details changed after approval; approve again"; approval **stale**, nothing executed |
| Server warnings/errors in the logs | ✅ 0 |

## Found and fixed during the work

- **The first "Start workflow" on a fresh database hung forever** (found by the live check).
  - **Cause:** LangGraph's one-time table setup ran inside that request. Its `CREATE INDEX CONCURRENTLY` waits for every open transaction holding a database snapshot, and the request's own session holds one after reading the user. So the request waited for itself. Postgres's `pg_blocking_pids` showed the index build blocked by the request's own session.
  - **Why the tests missed it:** the API tests use an in-memory checkpointer, and the test database had already been set up.
  - **Fix:** the setup now runs when the backend starts. A request never changes the database layout; if the setup did not happen (the database was down at startup), workflow requests answer **503** with what to do. Five regression tests rebuild the exact hang on a fresh test database.
  - This also explains the earlier paused run, which had stopped at the same point.
- **An approval id was lost** because LangGraph drops the return value of a step that pauses. Creating and waiting are now two steps.
- **`Command(resume=None)` crashes in LangGraph 1.2.20** (reproduced on its own). Runs always resume with `"continue"`, and the value is ignored.

## Final review (fresh reviewer, whole branch)

Verdict before fixes: **not ready**: 2 critical, 6 important, 7 minor. The reviewer confirmed the hash binding, the execute-once claim, single-flight start, access control and the checkpoint fix as sound. **Fixed, each with a test that failed first:**

- **Approval changed nothing you could see on the product (critical).** The calculation already set the status to "approved", so rejecting did nothing. Now only an executed approval sets **Ready for listing** (`ready_for_listing_at`, migration 0008); rejecting leaves it unset; a later calculation or override clears it.
- **Two admins deciding at once both succeeded (critical, reproduced).** The approval and its run are now locked; the second gets "This approval was already decided".
- **A decision in the moment between "approval requested" and "run waiting" left the run stuck.** The runner re-checks under the same lock and continues by itself.
- **A crash or restart while working blocked the product forever.** Runs record the server's boot id; orphaned runs are failed with "Interrupted: the server restarted. Start the workflow again."
- **A double Continue resumed twice.** Continue is now an atomic switch; the second gets 409.
- **The stale check missed changed settings, a supplier downgrade, an aged quote, or an admin override.** These are now part of the approved version.
- **A run that failed left its approval in the admin list, where approving it did nothing.** Ending a run closes its approvals; deciding on one that no longer belongs to a waiting run is refused.
- **Minors fixed:** an executed approval is never marked stale; rejections record "Rejected by an admin"; the restart test no longer hangs on a fresh database; the workflow box keeps refreshing while it waits; the approvals list reloads after a refused decision.

**Deferred minors** (listed in `memory.md`):
- The first-ever startup can wait if another session holds an open transaction. A timeout would leave a half-built index, so it is documented instead.
- The leads step's retry policy never fires, because the SearXNG connector already handles its own errors.

## Tests

| Suite | Result |
|---|---|
| Backend (`pytest`, Docker running) | **469 passed**, including approvals 7, pipeline 11, workflow API 31 (16 from the final review), checkpoints 5 |
| Dashboard (`vitest`) | **189 passed**. Lint, type check and build are clean |

## Files

- **Created:**
  - Backend: `app/models/workflow.py`, `migrations/versions/0007_workflows_approvals.py`, `0008_ready_for_listing.py`, `app/workflows/{__init__,approvals,pipeline,runner}.py`, `app/schemas/workflows.py`, `app/api/v1/workflows.py`.
  - Backend tests: `tests/integration/{test_approvals,test_pipeline,test_workflows_api,test_checkpoints}.py`.
  - Dashboard: `frontend/components/workflows/{WorkflowPanel,ApprovalsList,workflows.test}.tsx`, `frontend/app/(app)/approvals/page.tsx`.
- **Edited:**
  - `pyproject.toml` and `requirements-lock.txt` (LangGraph packages added; nothing else changed).
  - `app/main.py` (checkpoint setup at startup), `app/api/deps.py`, the router registration, `tests/unit/test_tracing.py`.
  - The dashboard gateway allowlist and its query filters, types, the nav, the product page, and the product page tests (their fake backend now answers the workflows request).
  - `README.md` (new §11; later sections renumbered), `docs/architecture.md` (decisions 52–56), `docs/threat-model.md` (T32, T33), `docs/safety.md`, `memory.md`.
- **Deleted:** none.

## How to use it

README §11.
1. **Once after pulling:** in `backend`, run `.\.venv\Scripts\python.exe -m alembic upgrade head` (migrations 0007 and 0008). The development database is already done.
2. Start Docker **before** the backend, so that the backend can prepare the workflow tables when it starts.
3. On a product with a preferred offer, open **Workflow**, type a price, and press **Start workflow**.
4. As an admin, open **Approvals**, check the figures, and press **Approve** or **Reject** with a reason.

## Keys and accounts

**None needed.**

## Known limitations

- The only approved action is "mark ready for listing" in your own database. Publishing to a store comes in Phase 7, behind the same approval gate.
- After adding a preferred offer, press **Continue**; the workflow does not notice the offer by itself.
- Workflows run inside the backend process. Use one server process (the default).
- If PostgreSQL is down when the backend starts, workflows stay unavailable until the backend is restarted.
- The first start on a brand-new database waits for any other open database transactions (for example an idle `psql` session) while it builds its indexes.

## Security and cost

- Nothing is published, bought or sent. No AI step can approve, and the AI cannot reach the decision endpoint.
- Every request, decision, stale mark and execution is audited: who, what, when and why.
- No paid services or keys.

## Next phase (not started)

**Phase 7: Store and marketing.** A WooCommerce adapter (dry run first) and marketing drafts. Every publish waits at this approval gate.
