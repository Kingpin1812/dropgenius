# Phase 6 — Supervised Workflows and Approvals Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** One supervised **product pipeline** workflow runs research → supplier → validation → approval for a product. It is resumable after a restart, and it **cannot bypass the human approval**. This meets the PRD Phase 6 exit criterion: "End-to-end research workflow is resumable and cannot bypass required approvals."

**Architecture:**
- **Graph:** a LangGraph `StateGraph` with typed state and small nodes:
  `load_product → gather_leads → require_offer → validate → (rejected → end) | request_approval → execute_approved → end`.
- **Checkpoints:** saved by `PostgresSaver` in the main database, in tables the library owns (created by its own `setup()`).
- **The workflow cannot approve itself.** Approval is a real interrupt plus a database row (`approvals`) holding the exact action payload and its SHA-256 hash.
  - Only an admin can decide, and must send back the hash they saw.
  - The execution node re-reads the approval from PostgreSQL, rebuilds the payload from current data, and executes only if the approval is `approved` **and** the hash still matches.
  - It executes at most once (a conditional UPDATE on `executed_at`).
  - A resume value from the caller is never trusted.
- **Business data stays in PostgreSQL** (`workflow_runs`, `approvals`, products, offers, validations). Graph state is only workflow state (FR-08).
- The approved action in this phase is **internal**: "mark product ready for listing". Phase 7 reuses the same gate for real store writes.

**Tech:** `langgraph==1.2.20`, `langgraph-checkpoint==4.3.1`, `langgraph-checkpoint-postgres==3.2.0`, `langchain-core==1.8.0`. These are pinned and at least 2 weeks old. A spike confirmed:
- interrupt/resume works;
- the Postgres checkpoint survives a new connection and a new graph object, and earlier nodes are not re-run;
- `RetryPolicy` works.

**Spec:** `PRD.md` FR-08, §15 Phase 6; `CLAUDE.md` §6 (LangGraph rules), §7 (approval requirements 1–7); `FREE_APIS_AND_AGENT_TOOLS.md` §5.

## Global Constraints

- **Typed state** (`TypedDict`). No AI node in this workflow; every step is deterministic or a connector call.
- **Limits:**
  - `recursion_limit=25`;
  - the "waiting for an offer" loop resumes at most 3 times, then fails with "No preferred offer after 3 tries";
  - the leads node uses `RetryPolicy(max_attempts=3)`, retrying on connection/timeout errors only.
- **One active pipeline per product** (409). Run IDs are the LangGraph `thread_id`, stored on `workflow_runs`.
- **Approval (CLAUDE.md §7):**
  - The payload shows the action and its details: product, preferred offer, supplier and verification, selling price, landed cost, contribution and margin, recommendation and reasons, validation ID, and settings ID.
  - It is bound by a canonical JSON SHA-256.
  - The decision records who, when, decision and reason (5–500 characters).
  - Execution revalidates: it rebuilds the payload, and a hash mismatch marks the approval **stale**; the run fails with "Details changed after approval; approve again".
  - The outcome is recorded (`executed_at`, `outcome`).
  - Audited events: `approval.requested`, `approval.decided`, `approval.executed`, `approval.stale`.
- **Roles:** admin/operator start and resume pipelines. **Only admin decides approvals.** Viewers read.

## Review Focus

1. **Bypass attempts:** resume a run waiting for approval without a decision; approve with the wrong hash; change the price or offer after approval and before execution; execute twice. → Task 4 tests.
2. **Restart while waiting for approval:** a new process resumes from the Postgres checkpoint; nothing re-runs; no duplicate approval row. → Task 3 test.
3. **SearXNG down during the leads step:** the run continues with leads `unavailable` (it does not fail). → Task 2 test.
4. **No preferred offer:** the run waits with a clear message, resumes after one is added, and gives up after 3 tries. → Task 2 test.
5. **Rejected validation:** the run ends `completed` with outcome `rejected`, and **no approval is requested**. → Task 2 test.

---

### Task 1: Tables and approval service

- **Migration `0007`:**
  - `workflow_runs`: `id` uuid (= thread_id), `kind`, `product_id`, `status` (CHECK: running / waiting_input / waiting_approval / completed / failed), `waiting_for`, `outcome`, `error`, `selling_price`, `resume_count`, `created_by_id`, timestamps.
  - `approvals`: `id`, `run_id`, `action_type`, `payload` JSONB, `payload_hash` char(64), `status` (pending / approved / rejected / stale), `requested_at`, `decided_by_id`, `decided_at`, `reason`, `executed_at`, `outcome`, timestamps.
  - UNIQUE (`run_id`, `action_type`, `payload_hash`).
- **`app/workflows/approvals.py`:**
  - `payload_hash(payload) -> str` (sorted keys, compact separators, UTF-8, SHA-256).
  - `request_approval(db, run, action_type, payload, actor) -> Approval`: idempotent; returns the existing row if the same hash is already pending.
  - `decide(db, approval, decision, reason, payload_hash, actor) -> Approval`: raises `HashMismatch` (409) if the hash differs, and `AlreadyDecided` (409).
  - `claim_execution(db, approval) -> bool`: `UPDATE … SET executed_at=now() WHERE id=… AND status='approved' AND executed_at IS NULL`. Returns whether this call won.
- **Tests (TDD):**
  - the hash is stable across key order;
  - a request is idempotent;
  - a decision with a wrong hash gives 409;
  - deciding twice gives 409;
  - `claim_execution` is true once and false the second time;
  - the 0007 migration round-trips.
- **Commit:** `feat(workflows): workflow runs and approvals (migration 0007)`

### Task 2: The product pipeline graph

- **`app/workflows/pipeline.py`:** `build_pipeline(checkpointer) -> CompiledStateGraph`.
  - Nodes get services through `config["configurable"]`: `session_scope`, `connectors`, `settings`, `actor_id`, `now`.
  - The state holds `run_id`, `product_id`, `selling_price`, `lead_status`, `lead_count`, `validation_id`, `recommendation`, `approval_id`, `outcome`, `offer_waits`.
  - **`require_offer`:** when the product has no preferred offer, `interrupt({"waiting_for": "preferred_offer", "message": …})`, then loop back, at most 3 times.
  - **`request_approval`:** creates the approval and calls `interrupt({"waiting_for": "approval", "approval_id": …})`.
  - **`execute_approved`:**
    - re-reads the approval;
    - **ignores the resume value**;
    - not approved → outcome "not approved", end;
    - approved → rebuild the payload and compare hashes (mismatch → mark stale and fail);
    - `claim_execution` → mark the product status `approved` and audit `product.ready_for_listing`.
- **Tests** use `InMemorySaver` and the rollback DB session:
  - happy path stops at `request_approval` with a pending approval;
  - rejected validation ends without an approval;
  - no offer → interrupt, then resume after an offer is added;
  - 3 tries then fail;
  - SearXNG unavailable → continues;
  - a flaky connector is retried.
- **Commit:** `feat(workflows): product pipeline graph`

### Task 3: Runner and workflow API

- **`app/workflows/runner.py`:**
  - one `PostgresSaver` on a psycopg `ConnectionPool` built from `DATABASE_URL`;
  - `setup()` at app start;
  - `start_run`, `resume_run(run_id)`, `sync_status(run)`. The status comes from the graph's interrupt payload and stored state.
  - Runs execute in `BackgroundTasks`, like research.
- **Routes** `/api/v1/workflows`:
  - `POST /product-pipeline {product_id, selling_price}` → 202 (admin/operator; 409 if one is active for the product);
  - `GET /{id}`, `GET ?product_id=`;
  - `POST /{id}/resume` (admin/operator; only when `waiting_input`).
- **Tests:**
  - start → waiting_approval;
  - single-flight 409;
  - resume when not waiting for input → 409;
  - **restart test:** a second runner on a new pool continues the same run with no node re-run and no duplicate approval;
  - viewer gets 403.
- **Commit:** `feat(workflows): runner with Postgres checkpoints and workflow API`

### Task 4: Approvals API (the gate)

- **Routes:**
  - `GET /api/v1/approvals?status=pending`, `GET /approvals/{id}` (all roles);
  - `POST /approvals/{id}/decision {decision: approve|reject, reason, payload_hash}` (**admin only**). It records the decision, then resumes the run.
- **Bypass tests:**
  - resuming via `/workflows/{id}/resume` while waiting for approval → 409;
  - forcing a graph resume without a decision → outcome "not approved";
  - wrong hash → 409, and the run stays waiting;
  - the price is changed (new validation) after approval → approval stale, run failed, product status unchanged;
  - executing twice → one execution;
  - operator decision → 403.
- **Commit:** `feat(workflows): approval gate with payload hash`

### Task 5: Dashboard — workflow panel on the product page

- Allowlist: the workflow and approval routes.
- **Panel:**
  - start the pipeline with a selling price;
  - status and current step;
  - "waiting for a preferred offer" with a **Continue** button (resume);
  - "waiting for approval" with a link to Approvals;
  - polling every 3 s while running (reusing `usePolling`).
- TDD component tests. **Commit:** `feat(frontend): product pipeline panel`

### Task 6: Dashboard — Approvals page

- **`/approvals`:**
  - a list of pending approvals;
  - each shows every payload field, the source IDs, and the hash's short form;
  - **Approve / Reject** for admins only, with a required reason. It sends the hash it displayed.
  - Others read only.
- TDD component tests. **Commit:** `feat(frontend): approvals page`

### Task 7: Docs, live check, report

- **Docs:**
  - README section "Workflows and approvals";
  - architecture decisions 52–56;
  - threat model T32 (approval bypass), T33 (replay / double execution);
  - phase report;
  - `memory.md`.
- **Live check:**
  1. Start the pipeline.
  2. It waits for approval.
  3. Restart the backend; the run is still waiting.
  4. A wrong hash is refused.
  5. An admin approves, and the product status becomes approved.
  6. A second run with the price changed after approval goes stale.
