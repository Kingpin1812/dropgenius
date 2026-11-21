# Phase 3a Report — Product Research Backend

Date: 2026-11-21 · Branch: `phase-3a-product-research` · Plan: `docs/superpowers/plans/2026-11-14-phase-3a-product-research-backend.md` · Spec: `PRD.md` Journey A, FR-02, §15 Phase 3; `FREE_APIS_AND_AGENT_TOOLS.md` §2–4

## What was implemented

- **Research sources** behind one typed contract. Each reports an explicit status (`success`, `partial`, `unavailable`, `not_configured` or `error`) and never fakes data:
  - **Google Trends RSS**: public, no key, parsed safely with `defusedxml`.
  - **SearXNG**: a self-hosted search engine in Docker, profile `research`, pinned by tag and digest.
  - **YouTube Data API v3**: optional key; reports `not_configured` without one.
- **The trend agent.** One model call per run turns trend topics into product names, which must appear in the topic text. Names coming from injected sentences are dropped. Typed-in topics skip the model.
- **Deterministic scoring** `research-score-v1` (0–100) with a breakdown, a confidence level and warnings. Names are normalised and near-duplicates merged.
- **Research runs** execute in the background with their own DB session.
  - Only one run at a time; a second request gets 409.
  - Each step commits, which doubles as a heartbeat.
  - Runs from an earlier server process are marked "Interrupted (server restarted)" instead of blocking new ones.
  - Each run is one Langfuse trace.
- **Persistence:** `research_runs`, `product_candidates` and `candidate_evidence` (source URL, `retrieved_at`, `published_at`), via migrations `0002` and `0003`.
- **API** (`/api/v1/research`): connectors, start/list/get runs, candidates, candidate detail with evidence, shortlist (which creates a product with status `shortlisted`), and dismiss. Viewers can read; admins and operators can act.

**PRD Phase 3 exit criterion: "User can run research and inspect evidence-backed product candidates."**
- ✅ Met for the backend.
- Proven by `test_trends_run_end_to_end_with_fakes` and `test_manual_topics_run_without_llm`, and by live runs on 2026-11-21 (below).
- Inspecting results in a browser arrives with the dashboard (Phase 3b). Until then it works from PowerShell or `/docs`.

## Live verification (2026-11-21, this laptop)

The README §7 commands were run as written, against port 8010:

| Check | Result |
|---|---|
| Connectors | google_trends `configured`, searxng `available`, youtube **`configured`** (your key) |
| Trends + typed topic run | `completed` in **304 s**. Trends: no products today (all news/sport, which is valid). Typed topic "portable neck fan" scored 15, confidence medium, 5 evidence items |
| YouTube | ✅ real videos returned (e.g. "best neck fan for summer… TOP 5 Comparison") |
| SearXNG | ✅ 28 results on an earlier run. On this run its upstream engines returned none (rate limits), which shows as the warning "SearXNG found no results" and doesn't fail the run |
| Shortlist | ✅ created a product with status `shortlisted`. Dismissing it afterwards gives 409, as intended |
| Langfuse trace `cd1b13ef…` | Root `product-research` with a summary input → nested generation `trend-candidates` (llama3.2, 2,001 in / 340 out tokens). **0 emails, 0 YouTube keys, 0 secret keys, 0 bearer tokens** |

## Found and fixed during the live runs

1. **Every Trends run failed with "AI model unavailable (ProviderTimeout)".** Measured: classifying 5 topics took 121.7 s and 10 topics 151.7 s on this CPU, against a 120 s limit. Smaller batches don't help, because prompt reading dominates the time.
   - **Fix:** background research uses its own model provider with `RESEARCH_LLM_TIMEOUT_SECONDS=300`. The interactive extract keeps 120 s.
   - Tests: `tests/unit/test_research_wiring.py`.
2. **A run interrupted by a server restart blocked new runs for 30 min.**
   - **Fix:** each server process has a `boot_id`, and runs store it as `executor_id` (migration 0003). Runs owned by an earlier process are marked failed on start, list or get.
   - 4 tests.
3. **PowerShell status checks sometimes failed instantly** ("The request was aborted: The request was canceled").
   - Investigated with the debugging process. curl through a full run never failed, and neither did idle PowerShell polling.
   - **Root cause:** a keep-alive race. PowerShell 5.1 reused a pooled connection just as uvicorn closed it at its 5 s default, and the polling interval was also 5 s, with CPU saturation adding jitter.
   - Evidence: 4 of 31 polls failed at the default, **0 of 25** with `--timeout-keep-alive 30`.
   - **Fix:** the README start command uses `--timeout-keep-alive 30`, and polling waits 3 s with `-TimeoutSec 60`. No code change was needed.
4. **AVG intercepts HTTPS inside Docker too**, so SearXNG got no results.
   - **Fix:** `scripts/export-ca-bundle.ps1` exports Windows' trusted roots to a git-ignored bundle that the container uses. Verification stays on.
5. **The plan's name-normalisation example was wrong:** NFKC turns "Fan™" into "FanTM".
   - **Fix:** symbol marks (™ ® ©) are dropped first, so "Neck-Fan™" de-duplicates with "neck fan".

## Files

**Created:**
- `backend/app/models/research.py`
- `backend/app/research/{__init__,types,http,scoring,service}.py`
- `backend/app/research/connectors/{__init__,google_trends,searxng,youtube}.py`
- `backend/app/agents/trend_candidates.py`
- `backend/app/schemas/research.py`
- `backend/app/api/v1/research.py`
- `backend/migrations/versions/{0002_research,0003_research_executor}.py`
- `infra/searxng/settings.yml`, `scripts/export-ca-bundle.ps1`
- Tests: `tests/fakes.py`, `tests/fixtures/google_trends_sample.xml`, `tests/unit/test_research_{types,trends,searxng,youtube,scoring,wiring}.py`, `tests/unit/test_trend_candidates.py`, `tests/integration/test_research_{models,api,live}.py`
- `docs/phase-reports/phase-3a.md`

**Modified:** `backend/app/{main.py,core/config.py,api/deps.py,api/v1/__init__.py,models/__init__.py}`, `backend/pyproject.toml`, `backend/requirements-lock.txt`, `docker-compose.yml`, `.env.example`, `.gitignore`, `README.md`, `docs/architecture.md`, `docs/threat-model.md`, `memory.md`.

**New dependency:** `defusedxml` 0.7.1. `httpx` moved from dev-only to runtime.

## Test results

| Suite | Result |
|---|---|
| Full suite (Docker, SearXNG, Ollama running) | **248 passed**, 0 failed. Ruff and mypy strict clean |
| Live SearXNG test | Skips with a reason when SearXNG answers but its engines return nothing (seen once due to rate limits). It still fails on a bad status |
| GitHub Actions CI | Not run (no remote) |

## Commands (PowerShell)

```powershell
# project folder: once, then after antivirus/certificate changes
powershell -ExecutionPolicy Bypass -File scripts\export-ca-bundle.ps1
docker compose --profile core --profile research up -d
# backend folder
.\.venv\Scripts\python.exe -m alembic upgrade head        # adds 0002 + 0003
uvicorn app.main:app --reload --timeout-keep-alive 30      # add --port 8010 if 8000 is taken
# then README section 7
```

## Keys to add

| Key (`.env` line) | What it unlocks | Where to get it | Cost / quota | Status |
|---|---|---|---|---|
| `YOUTUBE_API_KEY=` | YouTube video evidence for candidates | Google Cloud console → create a project → enable **YouTube Data API v3** → Credentials → **API key**. Restrict it to that API | Free quota (10,000 units/day by default). 1 unit per search, at most 10 searches per run | ✅ **already added; works** |
| `SEARXNG_SECRET=` | Required by the local search engine | `python -c "import secrets; print(secrets.token_hex(32))"` | Free | ✅ generated locally |

**No other keys are needed for Phase 3.** Not used, by design:
- **Reddit** needs app approval and has commercial-use terms (FREE_APIS §2).
- **The paid Trends API** is optional.
- **TikTok and Meta** aren't available for this use.

## Known limitations

- On many days Google Trends for India has no product topics, so a trends-only run finds nothing. Typed-in topics are the reliable path.
- The model is slow on this CPU (2–5 min per Trends run). While it's working, API responses can take up to about 60 s.
- SearXNG's upstream engines (DuckDuckGo, Google CSE, Brave) sometimes rate-limit, which can mean zero web results on a run.
- Competition isn't measured yet (no data source).
- Runs assume a single server process.
- Web and YouTube searches aren't separate steps in the Langfuse trace; only the run and the model call are.

## Security and cost notes

- Threat model T22 (hostile source content), T23 (keys leaking through URLs) and T24 (research abuse) are enforced and tested.
- No paid services are used. YouTube stays within its free quota.

## Suggested next phase

**Phase 3b: the dashboard** (Next.js). It will cover:
- logging in through a server-side proxy with an httpOnly cookie, so tokens never reach browser JavaScript;
- starting runs and watching their status;
- browsing candidates with their score breakdown, warnings and evidence links with timestamps;
- shortlisting or dismissing, with a confirmation step;
- clear loading, empty and error states (CLAUDE.md §15).

## Final review fixes

A fresh reviewer checked the whole branch and found nothing critical. Its spot checks confirmed three things: the background run lifecycle works, with the POST answered before the run ends and nothing blocking the event loop; keys stay secret; and scoring and grounding are sound.

These were fixed, each with a test that failed first or a reproduced failure:
- **One broken source could crash the whole run** (malformed JSON, non-text fields, an exception in a connector). Every source call is now guarded, so a crash becomes that source's `error` status and the run continues with the others. The connectors also type-check responses, and the text helpers ignore non-text values. Tests: `test_crashing_source_does_not_fail_the_run`, `test_crashing_trends_source_does_not_fail_manual_run`, and `test_malformed_payloads_are_errors_or_skipped_not_exceptions` (SearXNG and YouTube).
- **The heartbeat often didn't move,** because assigning an equal value emits no UPDATE. `updated_at` is now set explicitly at each step. Test: `test_heartbeat_moves_updated_at_each_step`.
- **An older `.env` without `SEARXNG_SECRET` stopped even `--profile core` from starting.** The secret now defaults to empty in compose. Reproduced first (`docker compose config` exited 1), now exits 0.
- **README:** shortlist and dismiss are shown as alternatives, since copying both gave a 409. The list of reasons a run fails is now complete.

After the fixes: **252 passed**, with ruff and mypy clean.

**Moved to Phase 3b:** a double-click race, where two simultaneous POSTs could start two runs, or shortlisting twice at once could create two products. It needs DB-level locking (`pg_advisory_xact_lock` / a conditional UPDATE) with a real two-session concurrency test, and it only becomes likely once the dashboard has buttons.
