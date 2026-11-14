# memory.md — DropGenius AI project memory

> **Read this first in every new session.** It records where the project stands, what's pending,
> how the work is done, and the machine-specific traps already solved.
> Update it at the end of every phase, and whenever a task finishes or a decision is made.
> The specs are in `PRD.md`, `CLAUDE.md` and `FREE_APIS_AND_AGENT_TOOLS.md`. Each phase's details are in `docs/phase-reports/`.

_Last updated: 2026-11-13_

---

## 1. Where the project stands

The PRD has **12 phases (0–11)**. **2 are done, 1 is nearly done, and 9 haven't started.**

| Phase | What it builds | Status |
|---|---|---|
| 0 | Repo foundation: FastAPI skeleton, `/health` + `/ready`, Docker Postgres/Redis, ruff/mypy/pytest, CI, docs | ✅ **Done**, merged to `main` |
| 1 | Database (SQLAlchemy + Alembic), login/logout (opaque session tokens), RBAC admin/operator/viewer, audit log, products + suppliers API, create-admin CLI | ✅ **Done**, merged to `main` (`cdf0585`) |
| 2 | LLM provider (Ollama, vLLM-compatible), structured output + validation, guardrails, tool registry, Langfuse tracing, first AI feature `POST /api/v1/ai/extract-product` | 🟡 **~95%**: on branch `phase-2-llm-guardrails-langfuse`. Code done and live-verified; docs + final review + merge pending (see §2) |
| 3 | Product research agent (Google Trends RSS, SearXNG, YouTube…) + first Next.js dashboard | ⏳ Not started |
| 4 | Supplier discovery agent (manual/CSV first, CJ/Alibaba only with real access) | ⏳ |
| 5 | Product validation: deterministic Decimal cost/margin calculator | ⏳ |
| 6 | LangGraph workflows + human-approval interrupts + checkpoints | ⏳ |
| 7 | Store (WooCommerce, read-only first) + marketing drafts, approval-gated | ⏳ |
| 8 | OpenTelemetry + Prometheus + Grafana + Observer agent | ⏳ |
| 9 | Evaluation agent: datasets, Langfuse scores, CI regression gates | ⏳ |
| 10 | Redis caching, pgvector, durable checkpoints, vLLM profile if a GPU ever exists | ⏳ |
| 11 | Sales analytics, backups, security hardening, deployment | ⏳ |

**Tests at the last full run:** 154 passed, plus 1 tracing test added afterwards (155 expected). They need Docker up; the live Ollama test needs Ollama running.

---

## 2. Pending tasks (do these next, in order)

### Finish Phase 2 (branch `phase-2-llm-guardrails-langfuse`, plan `docs/superpowers/plans/2026-11-13-phase-2-llm-guardrails-langfuse.md`)

The plan's Tasks 1–6 are complete and committed. **Task 7 is in progress.** Its code fixes and the live Langfuse check are done (commit `3adb1df`). Still to do:

1. [ ] **README:**
   - Add "6. AI features (Phase 2)" after section 5 and renumber the later sections. Cover: `ollama list` showing `llama3.2:latest`, the model allowlist, the Langfuse Cloud keys in `.env`, `TLS_USE_SYSTEM_TRUST_STORE`, `GET /api/v1/ai/status`, a `POST /api/v1/ai/extract-product` PowerShell example (about 35–50 s), the expected envelope, how to find the trace, and the error table (503/504/502/429).
   - Update the "Current status" block to Phase 2.
   - Every command must be one actually run.
2. [ ] **`docs/architecture.md`:**
   - Mark Phase 2 done.
   - Decisions to record:
     - One OpenAI-compatible adapter.
     - JSON-schema output, Pydantic-validated, with 1 repair retry.
     - Grounding by verbatim quote, and dropping quotes that are themselves instructions.
     - Random-boundary data blocks.
     - Concurrency 1.
     - Langfuse Cloud (hardware).
     - truststore for AVG.
     - Workflows as trace roots (FastAPI span).
     - Prompts versioned in code.
3. [ ] **`docs/threat-model.md`:** T1 (prompt injection) and T2 (hallucination) become "partially enforced". Add **T19: trace data leaves the machine** (mitigated by masking, summary-only root input, UUID user ids, and tracing off without keys) and **T20: TLS interception by antivirus** (OS trust store; verification stays on).
4. [ ] **`docs/phase-reports/phase-2.md`** (CLAUDE.md §19 format): real test counts, live timings (42 s test, 35–47 s via API), the trace audit result, the findings list (§4 below), and the next phase (3).
5. [ ] Commit, then run `task-done` for Task 7 (ledger: `.superpowers/sdd/2026-11-13-phase-2-llm-guardrails-langfuse/progress.md`).
6. [ ] **Final whole-branch review:** a fresh reviewer subagent on the most capable model, using the plan's Review Focus. Then ONE fix pass (each fix test-first), with minor items deferred.
7. [ ] Merge into `main` locally (`git merge --no-ff`), run the full suite on `main`, delete the branch and the `.superpowers/sdd/...` workspace.
8. [ ] Update this file (Phase 2 ✅).

### Then

- Phase 3 plan (writing-plans) → owner approval → build. Use the installed design skills (`.claude/skills/`, emilkowalski) for the dashboard.

### Deferred minor items (known, accepted for now)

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
  - Per-email login lockout can be abused to lock out a known admin; needs a per-IP limiter later.
  - Passwords with non-ASCII characters are unverified through PS 5.1.
- Phase 2:
  - Small models (llama3.2 3B) often leave `name` null even when it's obvious; consider a larger model when hardware allows.
  - Trace tags aren't set (optional per Langfuse best practices).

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
- **Live trace audit passed** (2026-11-13, trace `738449c66581844211029633fad676fb`): root span → generation nesting, model and usage present, 0 emails, 0 secret keys, 0 bearer tokens.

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
