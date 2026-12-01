# Phase 10 — Cache, memory and performance: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Results from outside research sources are cached in Redis, with an explicit time limit (TTL) and a way to clear them. Cache behaviour shows up in metrics. Stored data has written retention rules, applied by a prune command that previews by default. Concurrency and latency are measured. The cache never stands in for authoritative business records.

**Architecture:** `app/cache/` holds a small `Cache` protocol (Redis, plus an in-memory version for tests) and wrapper classes (`CachedSearch`, `CachedTrends`) around the research connectors.
- **What is cached:** only connector results with status `success`, as JSON.
- **Retrieval times:** a cached result keeps each item's original `retrieved_at` and carries a fixed "from cache" warning. It is never presented as fresh.
- **Failures:** if Redis fails, the cache steps aside: the call goes to the source and an error is counted.
- **Retention:** `app/services/retention.py` lists the policies. `python -m app.cli prune` reports counts and only deletes with `--apply`.
- **Benchmark:** a script runs against a backend that is already running.

**Tech stack:** redis-py (already installed), prometheus-client (Phase 8), FastAPI, SQLAlchemy, Next.js. No new dependencies.

**Spec:** `PRD.md` §15 Phase 10 (exit: "Cache and memory behavior is observable, tested, and never overrides authoritative business records."), `CLAUDE.md` §4 (Redis is disposable), §11 (memory, cache and retrieval rules), §10.

## Global constraints

- Never cache: products, prices, offers, suppliers, listings, store data, approvals, workflow state, marketing drafts or model answers. Cache only research connector results.
- A cache failure never fails a request: the call goes to the source and the error is counted.
- Cache keys hold a SHA-256 of the normalised call parameters, never raw user text. Values hold no secrets: connector results are public data, and API keys are never part of a key or a value.
- The TTLs come from settings and have defaults:
  - `CACHE_ENABLED=true`;
  - `CACHE_TTL_TRENDS_SECONDS=1800`;
  - `CACHE_TTL_SEARCH_SECONDS=21600` (SearXNG);
  - `CACHE_TTL_YOUTUBE_SECONDS=21600`.
- Retention defaults (days):
  - `RETENTION_SESSIONS_DAYS=7` (expired or revoked sessions);
  - `RETENTION_INCIDENTS_DAYS=90` (Observer incident audit rows);
  - `RETENTION_EVAL_REPORTS_DAYS=90` (report JSON only; the run summary is kept);
  - `RETENTION_CHECKPOINTS_DAYS=30` (LangGraph checkpoints of completed or failed workflow runs; the `workflow_runs` row is kept).
- Prune never deletes products, offers, suppliers, approvals, workflow runs, listings, marketing drafts, research runs or candidates, or any audit event other than Observer incidents.
- Tests use `dropgenius_test` and run one suite at a time on the shared Postgres.

## Review focus

1. **Redis down, slow, or returning garbage:** the research run still works from the source, and the error is counted. Test: `test_cache_errors_fall_through` (Task 1).
2. **A failed or partial source answer is cached:** it must never be, or an outage would stay "stuck" for six hours. Test: `test_only_success_is_cached` (Task 1).
3. **A cached result looks fresh:** each item keeps its original `retrieved_at`, and the result carries the "from cache" warning. Test: `test_cached_result_keeps_original_retrieval_time` (Task 1).
4. **Prune deleting business data, or a running workflow's checkpoints:** only finished runs older than the limit are pruned. Test: `test_prune_keeps_business_records_and_active_runs` (Task 3).
5. **Clearing the cache by a non-admin, or clearing other Redis data** (rate limits share the Redis): only keys under the `dg:cache:` prefix are removed. Test: `test_clear_only_removes_cache_keys` (Task 2).

---

### Task 1: The research cache

**Files:**
- Create: `backend/app/cache/__init__.py`, `backend/app/cache/store.py` (Cache protocol, `RedisCache`, `MemoryCache`), `backend/app/cache/research.py` (`CachedSearch`, `CachedTrends`, `cache_key`).
- Modify: `backend/app/core/config.py` (settings above), `backend/app/observability/metrics.py` (`CACHE_REQUESTS` counter: labels `cache` = trends|searxng|youtube and `result` = hit|miss|store|skip|error, all pre-initialised), `backend/app/main.py` (wrap the connectors when `cache_enabled`; keep `app.state.cache`), `.env.example`.
- Test: `backend/tests/unit/test_research_cache.py`, `backend/tests/integration/test_research_cache_redis.py` (a real Redis, a test-only prefix).

**Interfaces:**
- `class Cache(Protocol)`: `get(key: str) -> str | None`, `set(key: str, value: str, ttl_seconds: int) -> None`, `clear(prefix: str) -> int`. Errors raise `CacheError`.
- `RedisCache(redis_url: str, prefix: str = "dg:cache:", timeout_s: float = 0.5)`: keys are stored as `prefix + key`. `clear` uses `SCAN MATCH prefix*` with `UNLINK`.
- `cache_key(source: str, **params: str | int) -> str` = `f"research:{source}:v1:" + sha256(json.dumps(params, sort_keys=True))`. Text parameters are lower-cased and stripped first.
- `CachedSearch(inner: ResearchConnector, cache: Cache, *, source: str, ttl_seconds: int)` has the same `search`, `health_check` and `name` as the inner connector. `CachedTrends(inner, cache, ttl_seconds)` does the same for `fetch_topics`.
- A hit returns `ConnectorResult` with the extra warning `FROM_CACHE = "From cache: fetched earlier (each item shows when)."`. Health checks are never cached.

- [ ] **Step 1: Failing tests:**
  - `test_second_identical_search_is_a_hit` (the inner connector is called once; metrics show miss → store → hit);
  - `test_key_ignores_case_and_spaces_but_not_geo_or_limit`;
  - `test_only_success_is_cached` (partial, unavailable and error results are not stored);
  - `test_cached_result_keeps_original_retrieval_time`;
  - `test_cache_errors_fall_through` (a cache that raises means the inner connector is called and `result="error"` is counted);
  - `test_corrupt_cached_value_is_ignored`;
  - `test_ttl_comes_from_settings`;
  - `test_health_checks_are_not_cached`;
  - `test_trends_are_cached_per_geo_and_limit`;
  - integration: `test_redis_cache_round_trip_and_ttl` and `test_clear_only_removes_cache_keys`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run them. Expected: PASS. Then ruff, format and mypy.
- [ ] **Step 5:** Commit `feat(cache): Redis cache for research sources with TTLs and metrics`.

### Task 2: Clearing the cache

**Files:**
- Create: `backend/app/api/v1/cache.py`.
- Modify: `backend/app/api/v1/__init__.py`, `frontend/components/research/SourcesPanel.tsx` (an admin-only "Clear cached results" button with a confirm dialog), `frontend/lib/server/allowlist.ts` and its test, and the Research page props (pass `isAdmin`).
- Test: `backend/tests/integration/test_cache_api.py`, the frontend `research.test.tsx` additions.

**Interfaces:**
- `GET /api/v1/cache/status` (admin, operator) returns `{enabled: bool, backend: "redis"|"off", ttl_seconds: {trends, searxng, youtube}}`.
- `DELETE /api/v1/cache/research` (admin) returns `{removed: int}`.
  - It is audited as `cache.cleared`.
  - It returns 503 "The cache is not reachable" when Redis is down, and 409 when the cache is off.

- [ ] **Step 1: Failing tests:**
  - `test_admin_clears_research_cache_and_it_is_audited`;
  - `test_operator_cannot_clear` (403);
  - `test_status_shows_ttls`;
  - `test_clear_when_redis_down_is_503`;
  - dashboard: `clears cache after confirm`, `non-admins see no clear button`;
  - allowlist: `GET cache/status` and `DELETE cache/research` (and the allowlist now accepts DELETE for this one route only).
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run them. Expected: PASS. Lint, types and build are clean.
- [ ] **Step 5:** Commit `feat(cache): admin can clear cached research results`.

### Task 3: Retention rules and the prune command

**Files:**
- Create: `backend/app/services/retention.py`.
- Modify: `backend/app/cli.py` (`prune` sub-command), `backend/app/core/config.py` (retention settings), `.env.example`.
- Test: `backend/tests/integration/test_retention.py`.

**Interfaces:**
- `POLICIES: list[Policy]`, where `Policy(name, description, days_setting)`.
- `preview(db, settings, now) -> list[PolicyCount]` and `apply(db, settings, now) -> list[PolicyCount]`. The caller commits. `PolicyCount(name, description, older_than_days, count)`.
  - `sessions`: `auth_sessions` that expired or were revoked before `now - days`.
  - `incidents`: `audit_events` with `entity_type='incident'` created before `now - days`.
  - `eval_reports`: `eval_runs.report` set to NULL for runs that finished before `now - days`. The row and its summary stay.
  - `checkpoints`: rows in LangGraph's `checkpoints`, `checkpoint_writes` and `checkpoint_blobs` whose `thread_id` is a `workflow_runs.id` with status `completed` or `failed` and `updated_at` before `now - days`. Plain SQL through the session; these tables belong to LangGraph and are not modelled.
- `python -m app.cli prune` prints a table and changes nothing. `python -m app.cli prune --apply` deletes, commits, records one audit event `retention.pruned` with the counts, and prints the table.

- [ ] **Step 1: Failing tests:**
  - `test_preview_counts_without_deleting`;
  - `test_apply_removes_only_old_rows`;
  - `test_prune_keeps_business_records_and_active_runs` (products, approvals, workflow runs, a waiting run's checkpoints and non-incident audit rows all stay);
  - `test_eval_report_body_dropped_summary_kept`;
  - `test_apply_is_audited`;
  - `test_cli_prune_is_dry_run_by_default`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5:** Commit `feat(retention): retention rules and a dry-run-by-default prune command`.

### Task 4: Benchmark, live check and docs

**Files:**
- Create: `scripts/bench.py` (run with the backend venv), `docs/phase-reports/phase-10.md`.
- Modify: `README.md` (a new section "Cache, retention and performance (Phase 10)"), `docs/architecture.md` (decisions 83–86: the research-only cache, retention, no pgvector yet, no vLLM), `docs/threat-model.md` (T51 stale or poisoned cache, T52 over-eager deletion), `memory.md`, `memory3.md`.

`scripts/bench.py --base http://127.0.0.1:8010 --users 10 --requests 200`:
- it logs in once, with the email and password from environment variables;
- it calls `GET /health`, `GET /api/v1/products`, `GET /api/v1/research/runs` and `GET /api/v1/approvals` through a thread pool;
- it prints count, errors, p50, p95, p99 and the maximum per endpoint;
- it never writes anything.

The live check (scratchpad script):
1. start the backend on 8010 with a random admin;
2. run the bench at 1 and at 10 users;
3. a cache check: run a SearXNG search through the real connector and `CachedSearch` twice, and show the miss and hit latency. If SearXNG is not running, use Google Trends;
4. `GET /cache/status`, then `DELETE /cache/research`;
5. `prune` as a preview, then with `--apply` (on the dev DB, removing only old rows by the policies);
6. check the logs and stop the servers.

- [ ] **Step 1:** Write the bench script and run the live check.
- [ ] **Step 2:** Write the docs with the measured numbers.
- [ ] **Step 3:** Run `scripts/check.ps1` (alone on Postgres).
- [ ] **Step 4:** Commit `docs: Phase 10 report, README, decisions 83-86, T51-T52`.

## Out of scope (with reasons, in the report)

- **pgvector and semantic retrieval:** no feature needs similarity search yet (lookups are exact by id or SKU), and CLAUDE.md §11 says not to replace exact queries. It is reconsidered when there is a real need, such as matching duplicate supplier products.
- **The vLLM profile:** this laptop has no GPU (CPU-only Ollama), so there is nothing to serve it from.
- **A background scheduler for prune:** it is run by hand or with Windows Task Scheduler (README shows how). A job runner is added only when needed.
- **Caching model answers:** they are not deterministic and not expensive here. The evaluation recordings serve the testing need.
