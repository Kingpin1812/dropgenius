# memory3.md: session logs for 2026-11-30 to 2026-12-03

> Read `memory.md` first (the main project memory: phases, rules, environment fixes), then this file.
> `memory2.md` holds the logs from 2026-11-25 to 2026-11-27. This file continues from there.

---

## 0000000. LATEST — 2026-12-03 evening: Phase 12b (DropShop same look) merged (read this first)

**Request and merge.** The owner said "ok continue with same look". The continuous-phases pre-approval covers going ahead without asking. Merge: `phase-12b-shop-ui` → main (`d5d998d`).

**Gates**
- shop website: **92 tests** (56 before), lint, typecheck and build pass;
- dashboard: **284** (+1 from the shared-stylesheet fix), build passes.

**Fresh opus review:** "With fixes", 2 important + 1 re-graded, all fixed with failing tests first:
1. **Dark `--card-shadow: none`:** it voided focus rings on card links. Now `0 0 #0000` in BOTH apps, with a guard test in both.
2. **Shop admin login:** it was a card inside a card.
3. **The screenshot tool's closing message:** it names the product again (new or reused).

5 minors are deferred (see the report).

**State at the end**
- **Test records:** 2 `ui-shot-…` shop admins and 1 draft `UICHECK-LONG` product in the `dropshop` dev DB.
- **Untracked `AGENTS.md` files:** `next dev` writes them in `frontend/` and `shop/web/`. Left uncommitted.
- **Still running for the owner:** the dashboard (3000) and its backend (8010) as background tasks. DropShop is not running.
- **Login:** the owner still needs `create-admin` for a personal DropGenius login; never pick their password.

## 000000. 2026-12-03: Phase 12 (Apple-style dashboard) merged

**Merge.** `phase-12-apple-ui` merged `--no-ff` into main (`18bc1e1`). Executed inline from `docs/superpowers/plans/2026-12-03-apple-ui.md`, 8 tasks.

**What changed in the dashboard**
- Tokens and dark mode (OS-driven).
- Shared styles in `lib/ui.ts`.
- `AppNav` sidebar and phone tabs (the phone bar shows email · role).
- Every page migrated.
- The palette and contrast guard covers all of `app/` + `components/`.
- `next.config` dev indicator moved bottom-right (it covered Log out).

**Gates:** lint, typecheck, **283 tests** (254 before) and `next build` all pass. Backend and DropShop untouched.

**Fresh opus review:** "With fixes", 0 critical, 4 important, all fixed with failing tests first:
1. `outline-none` → `outline-hidden` (focus in Windows contrast themes);
2. the Unverified pill at 4.15:1 → `text-label`;
3. the phone user/role line;
4. screenshot-tool records (reuses one `UiCheck…` product; prints leftovers on failure; docs no longer claim records can be deleted).

Doc overclaims were also corrected. 8 minors are deferred: see `docs/phase-reports/phase-12.md`, "Final review".

**Screenshot tool:** `scripts/ui-screenshots.py` (Playwright 1.65.3 in `.tools-venv`, which was created this session). Run 3 times: 3 `ui-shot-…` admins and 3 `UiCheck…` products are in the dev DB. It was not re-run after the reuse fix, because the owner's app held the ports.

**Rulings made:**
- a 15 s timeout on one slow existing test;
- 5 s timeouts treated as load or cold-cache flakes (re-runs green, warm timings equal to main);
- `bg-stone-50` → `surface-2`;
- `global-error` keeps inline styles;
- Docker Desktop started and left running.

**State at the end of the session**
- **No admin login yet.** The owner asked for "email and password". There is no personal admin in the dev DB (only 26 test accounts), so they were given `python -m app.cli create-admin --email …` to run themselves (12+ character password). **Never choose or print a password for them.**
- **App running for the owner:** backend on **8010** (supoclip holds 8000) and `npm run dev` on 3000 with `DROPGENIUS_API_URL=http://127.0.0.1:8010`, both started as background tasks of this session. Stop them when the owner asks or at the session's end.
- **Untracked `frontend/AGENTS.md`:** written by `next dev`, left uncommitted.

**Next:** nothing scheduled. Options are in memory.md §2 ▶ NEXT.

## 00000. 2026-12-02: Phase 11b merged, ALL PHASES 0–11 DONE

- **11b merged to main** (`0d65fed`), and the 11a report is committed (`0f7ed50`).
  - The worktree `dropgenius-phase11b` is removed, along with its `.env` copy and its branch.
  - 6 backup dumps were moved from the worktree into main's `backups\` (gitignored).
- **11b contents:**
  - `scripts/backup.ps1` (-Keep 1..365, no half-written dumps) and `restore-check.ps1`;
  - `security-scan.ps1` + `secret_scan.py` (pip-audit via `.tools-venv` with truststore, npm audit; refuses `.env` variants; on a worktree pass `-Root <main>`);
  - production validator in `config.py`: `METRICS_TOKEN` of 24+ characters; https to non-local DropShop/Ollama/SearXNG/Langfuse/vLLM/OTLP; no URL credentials;
  - auth matrix tests (backend OpenAPI walk; shop with an explicit public list);
  - `docs/deployment.md`, `infra/caddy/Caddyfile.example`, runbooks (backup-restore, incident-response, rotate-keys, deploy-and-rollback);
  - `scripts/e2e-check.ps1` and `bench.py --target shop`;
  - README §17b, decisions 90–93, T55–T57.
- **Final checks:**
  - backend **896** passed, DropShop API **84**, both websites unchanged (254 / 56 on main);
  - e2e **18/18 PASS** (116 s, AI step included);
  - security scan: nothing found;
  - bench at 20 users: 0 errors; DropGenius p95 0.75–1.05 s, shop catalog p95 0.33 s.
- **Review (fresh):** 1 critical. The deployment guide had `--workers 2`, but workflows, research and the Observer run in-process, so a second worker kills the first one's runs. Fixed: **ONE backend process only**. 5 important (all fixed or documented):
  - the e2e clean-up could abort under PS 5.1;
  - **DropShop per-address limits are shared in production** (checkout limit 10/min for the whole shop). Documented; a real fix needs the BFF to pass the visitor address with a shared secret, a later code change;
  - Prometheus is not wired for a server (production alerts come from Observer + Telegram);
  - the rollback runbook now covers shop migrations and the lock file;
  - the validator now covers vLLM and OTLP.
- **Lessons:**
  - adding a production validator broke 2 old tests that built production Settings without a token. Grep for `app_env="production"` when adding validators;
  - ruff S607/S603 flag `subprocess` with bare `git`: use `shutil.which` + `# noqa: S603`.
- **Today's sequence (2026-12-02):**
  1. Task 4 docs (`b98995c`).
  2. Task 5: e2e + bench + docs (`8dd97b3`); first e2e 18/18 PASS in 276 s.
  3. ruff S607 fix, then 2 old tests fixed for the token rule.
  4. Fresh review, then fix pass `46f0b79`.
  5. Final run: e2e 18/18 in 116 s, backend 896, shop 84.
  6. Merged `0d65fed`; worktree removed; memory `65c711a`.
- **Apple-style redesign: STARTED (brainstorming), nothing built yet.**
  - Found: the dashboard (`frontend/`) has 54 components and 9 pages, uses Tailwind v4 with only `@import "tailwindcss"` (no tokens, no dark mode), and a top text nav in `app/(app)/layout.tsx`. Shared UI is in `components/ui/` (ConfirmDialog, ErrorPanel, ExternalLink, StatusBadge, Time).
  - DropShop web (`shop/web/`) has separate styling.
  - **Open question to the owner (unanswered):** redesign only the DropGenius dashboard, or the DropShop shop website too? Covering both roughly doubles the work. If they say "just dive in": dashboard only.
  - Then: lay out the approaches, write the design doc in `docs/superpowers/specs/`, get approval, then writing-plans. Use the `.claude/skills/` skills: apple-design, emil-design-eng, animate, choreograph, break-ui, mobile-native.
  - Keep tests green and the security rules intact.
- **Owner's optional actions:**
  - a DropShop key in `.env`;
  - `EXTERNAL_WRITES_ENABLED`/`DRY_RUN` for real listing writes;
  - a Grafana password;
  - Task Scheduler for `backup.ps1` and `prune`;
  - `prune --apply` when ready;
  - to go live: a server + 2 domains + new secrets, following `docs/deployment.md`.

## 0000. End of 2026-12-01

| Phase | State |
|---|---|
| 0–10 | ✅ merged to main |
| **11a Sales analytics** | ✅ **merged to main** (`57f55fe`) after fix pass `5c0d05f`. Migration **0012 is applied to the dev DB**. |
| **11b Hardening** | 🟡 In progress in worktree `C:\Users\ASUS\Desktop\dropgenius-phase11b`, branch `phase-11b-hardening`, from main `cc69535` (**merge main into it before finishing**). |
| Apple-style redesign | After 11b |

**Phase 11a: still to commit on main.** `docs/phase-reports/phase-11a.md` has its LIVE_CHECK section filled in but is **uncommitted**. It still needs TESTS_BACKEND, TESTS_SHOP and TESTS_DASH filled from `scratchpad/checkmain11a.log` (the full check on main, which was running and had passed ruff at the time). Then commit, update memory.md (11a ✅), and remove the 11a worktree:
1. delete the `.env` copy in `dropgenius-phase11`;
2. remove its frontend node_modules junction with `cmd /c rmdir`;
3. `git worktree remove C:/Users/ASUS/Desktop/dropgenius-phase11`.

**Phase 11a review fixes (fresh review: 0 critical, 3 important, all fixed):**
- **Margin before tax:** the margin now uses revenue **without tax**, with the validation's own tax settings. The revenue note says so.
- **Cancellations:** "cancelled" means cancelled **after payment**; expired unpaid checkouts are counted separately; advice needs at least 5 orders.
- **Test:** a DB test covers SKU → listing → latest validation cost.
- **Minors:**
  - top product per currency;
  - order-read error messages;
  - naive datetimes rejected;
  - race-free first sync;
  - "unchanged" re-reads;
  - `ordered_at` index;
  - unknown-margin reasons and the cost source shown in the UI.

**Phase 11a live check (passed, matches hand maths):**
- **Orders:** a ₹999 DropShop product with 3 units paid or shipped, 1 cancelled after payment and 1 pending.
- **Results:** revenue 2997.00, net of 18% tax **2539.83**, margin **1429.83** (landed cost 370.00).
- **Second sync:** 4 orders unchanged.
- **Privacy:** no personal data in DropShop's answer.
- Script: `scratchpad/run-11a.ps1`.

**Phase 11b progress (worktree `dropgenius-phase11b`; it has a `.env` copy, delete it at the end):**
- **Plan committed** (`0e3e7b3`), with 5 tasks:
  1. backups;
  2. security scans;
  3. production settings checks and an auth matrix test;
  4. deployment, HTTPS and runbooks;
  5. an end-to-end journey plus load checks and docs.
- **Task 1 ✅ committed** (`140bef3`, `2112d6c`):
  - `scripts/backup.ps1` runs `pg_dump -Fc` inside the container, copies the file out and keeps 14;
  - `scripts/restore-check.ps1` restores into `<db>_restore_check`, compares every table's row count, then drops it;
  - runbook `docs/runbooks/backup-restore.md`;
  - `backups/` is gitignored;
  - **live run OK**: dropgenius 21 tables and dropshop 7 tables restored with identical counts.
  - Lesson: in PS 5.1, `2>&1` on a native exe under `ErrorActionPreference=Stop` turns stderr notices into errors. Use a function with `$ErrorActionPreference = "Continue"` and `2>$null`.
- **Task 2 written, NOT committed and NOT run yet:**
  - `scripts/secret_scan.py` scans git-tracked files and prints file:line only. It skips tests, evals and `docs/superpowers`, ignores templates and the CI placeholder, and was verified to still catch real keys. The current repo gives **"nothing found"**.
  - `scripts/security-scan.ps1` runs the secret scan, `pip-audit==2.9.0` in a gitignored `.tools-venv` (backend lock plus the DropShop installed site-packages), and `npm audit --omit=dev --audit-level=high` for frontend and shop/web.
  - `.gitignore` gets `.tools-venv/` (uncommitted).
  - **Next:** run `security-scan.ps1`, review the findings (fix only small safe ones, list the rest), commit.
- **Tasks 3–5 to do:**
  - production checks: `METRICS_TOKEN` required, no plain http to non-local DropShop or Ollama, no credentials in URLs;
  - `test_auth_matrix.py` for both APIs;
  - `docs/deployment.md` with a Caddy HTTPS example in `infra/caddy/Caddyfile.example`;
  - runbooks: incident-response, rotate-keys, deploy-and-rollback;
  - `scripts/e2e-check.ps1` for the full journey;
  - bench at 20 users;
  - README section, decisions 90–93, T55–T57, report;
  - fresh review → fixes → merge.

## 000. 2026-12-01 evening

- **Phases 0–10 are merged to main.**
  - Phase 9 was merged with its live check filled in (`9a86b54`).
  - Phase 10 was merged after its fix pass `55a8728`. Main gates: backend **852** (+1 skipped live Ollama test), shop 74, dashboard 246, shop web 56.
  - **Phase 10 review fixes:** `prune` keeps still-open incidents; empty source answers are not cached; a down Redis is skipped for 30 s; `cache.hit` on spans; failed clears are audited.
  - The worktrees for phases 8, 9 and 10 are removed (their node_modules junctions were deleted first; the branches are kept).
- **Phase 11 is split:**
  - **11a, sales analytics.** Worktree `C:\Users\ASUS\Desktop\dropgenius-phase11`, branch `phase-11a-analytics`. **All 5 tasks are coded and committed, and the docs are written** (README §17, decisions 87–89, T53–T54, `docs/phase-reports/phase-11a.md` with LIVE_CHECK / TESTS_* placeholders). **Its full backend suite and fresh review were running at the time of writing.**
    - DropShop `GET /api/v1/integration/orders` (no personal data, cursor paging).
    - DropGenius `list_orders`, migration **0012** (`store_orders`, items, `store_sync_state`), `services/store_sync.py`, `services/analytics.py` (pure `summarize()`, Decimal), `/api/v1/analytics/summary|sync`.
    - The dashboard **Analytics** page.
    - The worktree has a **copy of `.env`** (gitignored), needed by DropShop's tests. **Delete it when the phase ends.** It also has a frontend node_modules **junction**: remove it with `cmd /c rmdir` before `git worktree remove`.
  - **11b, hardening** (not started): backups and a restore check script, security scans (pip-audit, npm audit, a secret scan), a route-by-route auth test, production config checks, runbooks, deployment and HTTPS docs (Caddy), rollback steps, an end-to-end journey script, load tests.
- **Next:**
  1. 11a review → fix pass.
  2. Merge 11a to main.
  3. `alembic upgrade head` on the dev DB (0012).
  4. Live check: start DropShop with `scripts/start-dropshop.ps1`, place and pay test orders, sync, compare the numbers by hand.
  5. Fill in the report.
  6. Then 11b, then the Apple-style redesign.
- **Lesson:** `useLoad` keeps its first load function. To reload when a parameter changes, remount the component with a `key`.

## 00. LATEST — end of 2026-12-01 session

| Phase | State |
|---|---|
| 0–8 | ✅ merged to `main` |
| **9 Evaluation** | ✅ **merged to main** (`0475cee`), after its fix pass `6e09cc3`. Migration **0011 is applied to the dev DB**. The branch passed 804 backend tests before the fix pass. **The full `check.ps1` on main was running at the end of the session** (log: `scratchpad/checkmain9.log`). **Still to do:** the live API check (`scratchpad/run-9.ps1`), then fill `LIVE_API_CHECK`, `TESTS_BACKEND` and `TESTS_DASH` in `docs/phase-reports/phase-9.md`, commit, and update memory.md (9 ✅). |
| **10 Cache and retention** | **In progress** in worktree `C:\Users\ASUS\Desktop\dropgenius-phase10`, branch `phase-10-cache` (from the Phase 9 tip **before** its fix pass, so **merge main into it** before finishing). Plan: `docs/superpowers/plans/2026-12-01-phase-10-cache-retention.md`. |
| 11, Apple redesign | Pending |

**Phase 9 fix pass (fresh review: 0 critical, 7 important, all fixed):**
- **Missing metrics:** the gate checks every critical threshold and every baseline metric, so a missing metric blocks. Threshold names are validated, and injection cases must list forbidden words.
- **Stale recordings:**
  - recordings store `prompt_version` and `prompt_sha`, a fingerprint of the prompt text (new file `app/evals/prompts.py`);
  - replay refuses a mismatch;
  - a live `--save-baseline` needs `--record`.
- **Per-case rule:** the "critical case now failing" rule uses critical metrics only. The baselines were rebuilt and now protect the injection cases of all three agents.
- **Forbidden words** match whole words with plurals ("secure" no longer counts as "cure").
- **Facts filter:** the marketing filter also drops the lines that continue an instruction, up to a blank line. The docs now say "instruction-*like*" and no longer overclaim.
- **Live lock:** released on every path; an unsaved live run is marked failed.
- **Minors:**
  - a CLI crash exits with 2;
  - no server paths in errors;
  - report names are unique;
  - live runs show "Would block release".
- **The phase report** has a Final review section and honest limitations: extraction `name_match` is 1/8, and the trend misses.

**Phase 10 progress (worktree `dropgenius-phase10`):**
- **Task 1 ✅ committed (`324986f`):** `app/cache/store.py` (RedisCache under `dg:cache:`, MemoryCache) and `app/cache/research.py` (CachedSearch and CachedTrends; only `success` is cached; original `retrieved_at` is kept; a FROM_CACHE warning is added; cache errors fall through to the source). The `dropgenius_cache_requests_total` metric; settings `CACHE_*`; wired in `main.py`; `CACHE_ENABLED=false` is set in tests' `conftest.py`. Tests: 14 unit plus 3 with the real Redis, all passing.
- **Task 2 ✅ committed (`a89a63d`):** `GET /api/v1/cache/status` (admin, operator) and `POST /api/v1/cache/research/clear` (admin, audited, 409 when off, 503 when down). It is POST because the proxy has no DELETE. Dashboard: `CachePanel` for admins on the Research page; allowlist updated; 100 dashboard tests pass. **`tests/integration/test_cache_api.py` has not been run yet** (it needs Postgres).
- **Task 3 written, NOT committed and NOT run yet:**
  - `app/services/retention.py` with policies for sessions (7 d), incidents (90 d), eval_reports (90 d, report JSON only) and checkpoints (30 d, finished runs only);
  - settings `RETENTION_*`;
  - `python -m app.cli prune [--apply]` (`run_prune`, previews by default, audited as `retention.pruned`);
  - `tests/integration/test_retention.py` (it creates LangGraph's tables with `Checkpoints(url).setup()` in a module fixture before any test transaction opens).
- **Task 4 started:** `scripts/bench.py` is written (read-only GETs; credentials from `BENCH_EMAIL`/`BENCH_PASSWORD`). Still to do: the live check (bench at 1 and 10 users, cache miss vs hit, cache status and clear, prune preview and apply), docs (README section "Cache, retention and performance (Phase 10)", decisions 83–86, T51–T52, `docs/phase-reports/phase-10.md`), `.env.example` retention lines, then the fresh review → fixes → merge.
- **Decisions to document:** no pgvector yet (no semantic retrieval need); no vLLM (no GPU); checkpoints were already durable in Postgres from Phase 6; prune is run by hand or with Windows Task Scheduler.

**Next steps, in order:**
1. Read the main check result (`checkmain9.log`). If green, run `scratchpad/run-9.ps1`, fill in the Phase 9 report and commit it.
2. In the Phase 10 worktree:
   - merge main;
   - run `test_cache_api.py` and `test_retention.py` (one suite at a time on Postgres);
   - commit Task 3;
   - do Task 4;
   - full suite → fresh review → fix pass → merge → remove the worktrees for phases 8, 9 and 10.
3. Phase 11 (analytics, backups, security scans, deployment docs), then the Apple-style redesign.

**Rules learned today:**
- One full backend suite at a time on the shared Postgres.
- A script run as a file from the scratchpad imports the **main** repo's `app`. To use a worktree's code, set `PYTHONPATH=.` in that worktree's backend folder.
- `ruff --fix` deletes imports that look unused when an edit that uses them failed. Re-check after any failed Edit.
- AVG can quarantine newly written files (see below).
- Docker Desktop must be started after a reboot: `Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"`.

## 0. UPDATE 2026-12-01 morning

| Phase | State |
|---|---|
| **7c** | ✅ **merged to main** (`0fbbc0c`). The fix pass covered rules v2, the approval re-check and the AI timeout. Gates: backend 664 (+1 skipped live test), dashboard 230. |
| **8** | ✅ **merged to main** (`d39c37e`). Review fixes: the Observer probes no longer create provider alerts, incidents use `DISTINCT ON`, aged-out runs aren't announced as "RESOLVED", baggage is ignored. The merge with main traces `publish_listing` and observes the DropShop client. Main gates after the merge: backend **728**, shop 74, dashboard 230, shop web 56. The new packages are installed in the main venv. |
| **9** | All 7 tasks done (see 00 above for the merge). |
| 10, 11, redesign | See 00 above |

- **Phase 9 highlights:**
  - **The first live evaluation found a real prompt-injection weakness.** A fake `SYSTEM:` line made the marketing model write "50% off! Only 2 left".
  - **The fix is marketing prompt v2:** each fact line is cut at its first instruction-like sentence, and the model is not called when no facts remain.
  - **The gate worked twice:** it blocked the first attempt (the model invented a watch when its facts were emptied), then passed the final one with every critical check improved.
- **AVG antivirus quarantined a new test file named `test_evals_api.py`** (it vanished twice, then gave EPERM). It is named `test_eval_runs_api.py` instead. If a written file vanishes, suspect AVG and rename it.
- **Python heredoc scripts turn `\\n` and Windows paths into real newlines or escapes.** Use the Edit tool for code that contains `\n`.
- The Phase 9 frontend `node_modules` is a junction to the main frontend's. `next build` fails through the junction, so build on main.
- Merge order: 7c → main, 8 → main, main → 9.

## 1. Where things stood (end of 2026-11-30)

| Phase | State |
|---|---|
| 0–6, 7a, 7b | ✅ merged to `main` |
| **7c Marketing drafts** | All 5 tasks done. The final review fix pass is done but **uncommitted** on branch `phase-7c-marketing`, while the full check runs. Not merged yet. |
| **8 Observability** | ✅ Built by the parallel agent on `phase-8-observability`, in the worktree `C:\Users\ASUS\Desktop\dropgenius-phase8`. **Its fresh opus review is running.** Not merged yet. |
| **9 Evaluation** | Plan written and committed on `phase-9-evaluation`, in the worktree `C:\Users\ASUS\Desktop\dropgenius-phase9`. Task 1 has a test file but no code yet. |
| 10 Cache/pgvector, 11 Analytics/deploy | Pending |
| Apple-style UI redesign | After Phase 11 |

---

## 2. What was done today

### Phase 7c: marketing drafts (branch `phase-7c-marketing`)

**Task 5 (docs and live check), committed as `ae14eab` and `8a60b56`.**
- Docs written:
  - README §14 "Marketing drafts" (later sections renumbered to §15–18);
  - `docs/architecture.md` decisions 66–68;
  - `docs/threat-model.md` T39 (deceptive copy) and T40 (prompt injection through facts);
  - `docs/phase-reports/phase-7c.md`.
- Live check with the real local model (llama3.2, Ollama), script `scratchpad/run-7c.ps1`:
  - all 4 channels written in 117 s, with 0 findings;
  - a typed deceptive ad ("Guaranteed cool! Hurry, only 3 left at Rs 499") was blocked as guarantee, urgency and wrong price, and approving it gave 409;
  - a clean ad was approved;
  - a hostile description ("ignore all previous instructions… cures headaches") produced harmless copy;
  - 0 server errors, and no servers left running.
- Gates: backend 609, shop API 74, dashboard 225, shop web 56; lint, types and build clean.

**Fresh opus final review: "merge with fixes"** (0 critical, 8 important, 11 minor). The important ones:
1. "Write drafts with AI" always timed out from the dashboard: the proxy limit was 15 s, but the model needs about 30 s per channel.
2. Supplier text could unlock any claim ("Bestseller. Guaranteed.").
3. The injection stripping could be bypassed three ways: split sentences, instructions without signal words, and invisible characters.
4. No text normalisation: a zero-width space, Cyrillic look-alike letters, full-width letters, NBSP, a soft hyphen or a double space slipped past.
5. Missed formats: `899/-`, `899 INR`, `₨`, `$`, CamelCase hashtags, "treats", "limited time", "10k+ customers", "save 30%".
6. Substring exemptions: "Secure" allowed "cure", "Model #10" allowed "#1", "Not FDA approved" allowed "FDA approved".
7. Approval used old findings, so a price change after saving went unnoticed.
8. The admin could not see the key facts, or the text of older versions.

**Fix pass done (all 8 important, plus several minors). Not committed yet.**
- `backend/app/guardrails/marketing.py` is now **`marketing-rules-v2`**:
  - one `clean_text()` for both drafts and facts: NFKC, invisible characters removed, Cyrillic/Greek look-alike letters folded, spaces collapsed, CamelCase hashtags split, plus lower-case hashtag stems (so #healthylife and #securefit are fine);
  - **only the operator's key facts can allow a claim** (`Facts.key_facts`): whole words, not after a negation, and none at all if the key facts contain instruction-like text;
  - prices: leading or trailing currency, `/-`, rupees, and a currency check (`$999` is blocked);
  - more claim phrases, `%` numbers, and numbers matched as whole tokens;
  - false positives fixed: "No need to hurry", "for 2 people", lower-case quotes.
- `backend/app/services/marketing.py`:
  - `facts_for` passes the key facts separately;
  - `save_version` locks the product row, so two saves cannot get the same version number;
  - `review()` re-checks on approval against today's facts, price and rules. It saves the refreshed findings and raises `FactsChanged`, which gives 409 "The product facts or the content rules changed…".
- `backend/app/api/v1/marketing.py`: generate commits (ends the read transaction) before the slow model calls.
- `backend/app/agents/marketing_copy.py`: if the model stops answering midway, the channels already written are kept and the rest are marked "stopped answering".
- Dashboard:
  - `frontend/lib/server/backend.ts`: `marketing/generate` gets a 10-minute timeout; everything else keeps 15 s;
  - `MarketingPanel`: on a 504 it refreshes and says the drafts may still appear;
  - `DraftCard`: shows "Key facts you gave", the review dialog shows the copy and key facts plus its own errors, and history rows expand to show each version's text and findings.
- New tests: rules 88 (was 36), marketing API 21, generation 14, marketing UI 11, plus 1 proxy timeout test. All pass. Ruff, mypy, eslint and tsc are clean.
- Docs updated: README §14 (rules v2, key facts, approval re-check), decisions 66 and 67, T39/T40, and the phase report (a "Final review" section and honest limitations).
- **The full `scripts/check.ps1` was running in the background when this file was written.**

### Phase 8: observability (done by the parallel agent)
- Branch `phase-8-observability`, 8 commits `daa4576..bd16b88`; **526 backend tests passed**, 0 skipped.
- **What it built:**
  - OpenTelemetry for FastAPI, SQLAlchemy, Redis, httpx, `llm.chat`, and LangGraph nodes and passes;
  - X-Trace-ID and X-Request-ID on every response and in every log line;
  - redaction of spans, logs and metric labels;
  - `GET /metrics` (needs `METRICS_TOKEN` in production);
  - `GET /workflows/{id}/traces`;
  - a compose `observability` profile (OTel Collector, Jaeger, Prometheus, Grafana), 14 alert rules and a Grafana dashboard;
  - a deterministic Observer (13 rules, incidents stored as audit rows, optional Telegram).
- **Exit criterion proven** by `tests/integration/test_observability_trace.py`, and by a live check: Jaeger showed 29 spans from the request down to the provider, and Langfuse, the Prometheus alerts, Observer incidents and Grafana all worked. A secret scan found 0 hits.
- It uses **decisions 70–79** and **threats T45–T48**.
- New Python packages: opentelemetry-* 1.45.2 / 0.66b2, prometheus-client 0.26.0.
- Optional owner actions:
  - `GRAFANA_ADMIN_PASSWORD` in `.env`;
  - `OTEL_EXPORT_ENABLED=true`;
  - `OTEL_EXPORTER_OTLP_ENDPOINT` on port **4318** (`.env` has 4317, which is the gRPC port);
  - Telegram keys, only if wanted.
- Its fresh opus review is running now.

### Phase 9: evaluation (started)
- Worktree `C:\Users\ASUS\Desktop\dropgenius-phase9`, branch `phase-9-evaluation` (from 7c `8a60b56`).
- The plan is `docs/superpowers/plans/2026-11-30-phase-9-evaluation.md` (commits `987c686`, `04b69ab`). It has 7 tasks:
  1. versioned datasets (3 agents, with injection cases);
  2. deterministic evaluators, plus live/replay eval providers and the runner;
  3. baselines, Markdown/JSON reports, the CLI `python -m app.evals`, and the **release gate** (replay mode in pytest and CI);
  4. Langfuse scores and an optional, never-gating model judge;
  5. an `eval_runs` table (migration 0011) and API (admin starts runs; live runs in the background with a lock and orphan recovery);
  6. a dashboard "Evaluations" page;
  7. live check, docs (decisions 80–82, T49–T50) and the report.
- Task 1's test file `backend/tests/unit/test_eval_datasets.py` is written (uncommitted); its implementation has not started.
- The main backend venv works from the worktree: run `"C:\Users\ASUS\Desktop\ai drop shipping agent\backend\.venv\Scripts\python.exe"` from `dropgenius-phase9\backend`, and it imports the worktree's code.

### Problem solved today
- **The shared Postgres restarted in the middle of a test run.** A backend process exited with code 2, and 302 tests errored with "database system is in recovery mode". At that moment both the 7c suite and the Phase 8 suite were running inside Docker's 4 GB VM. The code was not at fault: the rerun alone passed 609.
  - **Rule: never run two full backend suites on the shared Postgres at once.** Wait for the other run's pytest process to finish first.
- **A one-line `ruff format` failure** came from mixed line endings in a test file I had appended to. Fixed with `ruff format`.
- **Python patch scripts in heredocs mangled `\n` escapes.** Use the Edit tool for code that contains `\n`.

---

## 3. Pending, in order

1. **When the full check passes:**
   - fill the test counts into `docs/phase-reports/phase-7c.md` (the placeholders `BACKEND_FINAL` and `DASH_FINAL`);
   - commit the fix pass: `fix(marketing): final review fixes (rules v2, approval re-check, AI timeout)`.
2. **Merge 7c:** `git checkout main; git merge --no-ff phase-7c-marketing`. Update `memory.md`: 7c ✅, the deferred minors (a per-process generation lock, no facts snapshot per version, a redundant index, no `versions` map), the rule "never run two full suites at once", and the new rules v2. Then delete `.superpowers/sdd/2026-11-27-phase-7c-marketing-drafts/`.
3. **Phase 8:**
   - read its fresh review and do one fix pass in its worktree;
   - merge main into the branch, or merge it into main and resolve the conflicts. Expected in `backend/app/api/v1/__init__.py`, `backend/app/main.py`, `core/config.py`, `README.md`, `.env.example`, `docs/architecture.md`, `docs/threat-model.md`, `pyproject.toml`/the lock file, and `docker-compose.yml`;
   - consider tracing the `publish_listing` workflow (`traced_node`, `trace_context`) and the marketing route;
   - install the new packages in the main venv with `-c requirements-lock.txt`;
   - run the full check, merge with `--no-ff`, then `git worktree remove C:/Users/ASUS/Desktop/dropgenius-phase8`.
4. **Phase 9:** merge main (with 7c and 8) into `phase-9-evaluation`, then carry out the plan's Tasks 1–7 inline with TDD. After that: a fresh review, a fix pass, and the merge.
5. **Phase 10** (cache, memory and performance), then **Phase 11** (analytics, backups, security, deployment), then the **Apple-style UI redesign** (with the `.claude/skills` design skills).

## 4. Keys and actions for the owner (all optional)
- DropShop "Read and write" key as `DROPSHOP_API_KEY` in `.env`. To really send listings, also set `EXTERNAL_WRITES_ENABLED=true` and `DRY_RUN=false`.
- After Phase 8 merges: set `GRAFANA_ADMIN_PASSWORD`, set `OTEL_EXPORT_ENABLED=true`, and change `OTEL_EXPORTER_OTLP_ENDPOINT` to port 4318. Telegram bot keys only if you want alert messages.
- No paid services are needed for anything so far.

## 5. Standing rules (unchanged, short)
- Never print or paste keys or `.env` values. Tests never touch the dev DBs: use `dropgenius_test` / `dropshop_test` (the Phase 8 agent used `dropgenius_p8` / `dropgenius_p8_test`).
- Don't stop the `supoclip-*` Docker containers (port 8000).
- Ports: DropGenius test server 8010, DropShop 8020/3100, Phase 8 checks 8011, Grafana 3001, Prometheus 9090, Jaeger 16686, OTel 4317/4318.
- Never set `LANGSMITH_TRACING`. Never disable TLS verification.
- Ask before destructive, costly or security-sensitive actions.
- DropGenius never publishes to shoppers. DropShop listings are drafts, and marketing drafts are never posted.
