# memory3.md: session log for 2026-11-30

> Read `memory.md` first (the main project memory: phases, rules, environment fixes), then this file.
> `memory2.md` holds the logs from 2026-11-25 to 2026-11-27. This file continues from there.

---

## 0. UPDATE 2026-12-01 (read this first)

| Phase | State |
|---|---|
| **7c** | ✅ **merged to main** (`0fbbc0c`). The fix pass covered rules v2, the approval re-check and the AI timeout. Gates: backend 664 (+1 skipped live test), dashboard 230. |
| **8** | ✅ **merged to main** (`d39c37e`). Review fixes: the Observer probes no longer create provider alerts, incidents use `DISTINCT ON`, aged-out runs aren't announced as "RESOLVED", baggage is ignored. The merge with main traces `publish_listing` and observes the DropShop client. Main gates after the merge: backend **728**, shop 74, dashboard 230, shop web 56. The new packages are installed in the main venv. |
| **9** | **All 7 tasks done** on `phase-9-evaluation` (worktree `C:\Users\ASUS\Desktop\dropgenius-phase9`). **The fresh opus review and the full suite are running.** Next: fix pass → merge → migration 0011 on the dev DB → live API check → fill in the report's test counts. |
| 10, 11, redesign | Pending |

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
