# Phase 10 Report — Cache, memory and performance

Branch `phase-10-cache`. Plan: `docs/superpowers/plans/2026-12-01-phase-10-cache-retention.md`.

**PRD exit criterion:** "Cache and memory behavior is observable, tested, and never overrides authoritative business records." **Met:**
- only research source answers are cached;
- cache behaviour is counted in Prometheus and tested against a real Redis;
- the retention rules are narrow, previewed and audited.

## What was implemented

- **A research cache in Redis** (`app/cache/`). The three research sources are wrapped: Google Trends for 30 min, SearXNG and YouTube for 6 h (settings `CACHE_*`).
  - Only successful answers are stored.
  - A cached answer keeps each item's original retrieval time and carries a "From cache" warning.
  - Keys are hashes under `dg:cache:`.
  - A Redis failure falls back to the source.
  - Counted in the metric `dropgenius_cache_requests_total{cache, result}` (hit, miss, store, skip, error).
- **Cache status and clearing:**
  - `GET /api/v1/cache/status` for admins and operators;
  - `POST /api/v1/cache/research/clear` for admins: audited, 409 when the cache is off, 503 when Redis is down, and it removes research keys only;
  - a **Cached research answers** panel for admins on the Research page.
- **Retention** (`app/services/retention.py`, `python -m app.cli prune [--apply]`). Four policies:
  - expired or revoked sessions, 7 days;
  - Observer incident rows, 90 days;
  - evaluation report bodies, 90 days (the summary is kept);
  - checkpoints of finished workflow runs, 30 days.

  `prune` previews by default; `--apply` is audited as `retention.pruned`. Business records and active runs are never touched.
- **Benchmark:** `scripts/bench.py`, read-only. It logs in once from environment variables and runs concurrent GETs.

## Live verification (2026-12-01, this laptop, backend on 8010, dev DB)

Benchmark, 100 requests per endpoint:

| Endpoint | 1 user: p50 / p95 ms | 10 users: p50 / p95 ms | Errors |
|---|---|---|---|
| `/health` | 5.7 / 9.6 | 22.7 / 36.8 | 0 |
| `/api/v1/products` | 23.1 / 34.4 | 131.6 / 198.1 | 0 |
| `/api/v1/research/runs` | 24.2 / 36.7 | 148.0 / 192.9 | 0 |
| `/api/v1/approvals` | 29.2 / 60.3 | 146.6 / 256.7 | 0 |

With ten users at once, answers stay under about 260 ms at p95 on a single uvicorn process (CPU laptop, Docker Postgres). That is enough for one operator team; more worker processes are a deployment setting (Phase 11).

| Check | Result |
|---|---|
| Real SearXNG search through the cache | first call (miss) **1912 ms**, second call (hit) **6 ms**, 5 items both times, `from_cache` only on the second |
| `GET /cache/status` | enabled, reachable, TTLs 1800 s / 21600 s |
| `POST /cache/research/clear` | removed 1 entry |
| `prune` preview on the dev DB | would remove 5 old expired sessions and nothing else. **Not applied:** the owner runs `--apply` when ready; tests prove what apply removes. |
| Server errors / servers left running | 0 / 0 |

The cache probe ran in its own process, so the server's `dropgenius_cache_requests_total` stayed at 0: Prometheus counters are counted in each process separately. Unit tests check the counters.

## Found and fixed during the work

- **Clearing a report wrote a JSON `null`, not an SQL NULL,** so the row still counted as "has a report". It now writes an SQL NULL. Found by `test_apply_removes_only_old_rows`.
- **The proxy has no DELETE support,** so clearing is `POST /cache/research/clear` instead of the plan's `DELETE`.

## Final review (fresh reviewer, whole branch)

Verdict: **with fixes**. 0 critical, 3 important, 8 minor. All 3 important findings are fixed:

1. **`prune` deleted the "opened" record of incidents still open,** so the Observer opened and announced them again. Incidents whose latest record is "opened" are now kept however old. Test: `test_open_incidents_are_kept_however_old`.
2. **Empty "success" answers were cached for 6 hours.** SearXNG answers that way when its engines are blocked. Empty answers are no longer cached. Test: `test_empty_answers_are_not_cached`.
3. **A stopped Redis added about 1 s to every research call.** After a failure, Redis now counts as down for 30 seconds: no network attempt and no write after a failed read. The timeout is 0.2 s. Tests: `test_unreachable_redis_is_skipped_for_a_while` and `test_a_failed_read_skips_the_write`.

Minors fixed:
- **Traces:** spans carry `cache.hit`.
- **Failed clears** are audited (`cache.clear_failed`).
- **Cache key:** includes the SearXNG address.
- **Cache panel:** shows the YouTube time limit, reloads after Clear, and shows errors as alerts.
- **`bench.py`:** refuses plain http to another machine.
- **A Phase 9 test** depended on the order of report file names. It now checks all the reports.

Minors left, with the reason:
- **The prune preview counts checkpoints by row of `checkpoints` only;** the related writes and blobs go too. It is a count, not a promise of size.
- **After pruning, a workflow's trace list or an evaluation's case list is simply empty,** with no "pruned" note. The run summary and the logs remain.
- **`bench.py` leaves its login session to retention.**

## Tests

| Suite | Result |
|---|---|
| Backend (main, after the merge) | **852** passed, 1 skipped (live Ollama test, model not running): research cache 18 unit + 3 Redis, cache API 6, retention 6, plus everything before |
| Dashboard (`vitest`) | **246** (cache panel 2 new); DropShop API 74 and website 56 unchanged |

## How to use it

README §16.

## Keys and accounts

None.

## Known limitations

- The cache is per Redis. With Redis down, research works but is slower, and the cache panel says it is not reachable.
- `prune` is manual, or run by Windows Task Scheduler. There is no built-in scheduler yet.
- Cache counters are per process. With several worker processes, Prometheus sums them.
- The benchmark covers read endpoints only. Load-testing writes (orders, approvals) belongs to Phase 11.

## Out of scope (with reasons)

- **pgvector:** no similarity search is needed yet (decision 85).
- **vLLM:** there is no GPU here, and the provider is already OpenAI-compatible (decision 86).
- **Caching model answers:** they are not deterministic, and evaluations already have recordings.
- **Durable checkpoints:** already in PostgreSQL since Phase 6; only retention was added.

## Security and cost

- The cache holds only public research data and never secrets. Keys are hashes. Clearing is admin-only and audited.
- Prune never touches business records. It previews by default and is audited when applied.
- No paid services. The cache saves YouTube quota.

## Next phase (not started)

**Phase 11: analytics and deployment hardening.** It covers:
- order and campaign analytics, and business reports;
- backups with a restore test;
- security scans and runbooks;
- production secrets and HTTPS;
- deployment and rollback procedures;
- end-to-end, load and security tests.
