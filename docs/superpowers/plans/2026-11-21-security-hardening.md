# Security Hardening (2026-11-21) — Fix Plan

**Why:** the owner asked for `docs/safety.md` to be checked against the code and for the application to be audited. A read-only audit subagent ran on `main` after the Phase 3a merge. It found no Critical/High issues, 11 Medium/Low issues, a list of hardening items, and 12 `safety.md` corrections. Branch: `security-hardening`.

**Rules:**
- Every fix starts with a failing test (TDD). Docs-only items are exempt.
- No new dependencies.
- Unit tests make no network calls.
- Then a full suite run, a fresh review, and a merge.

## Fixes (in order)

| # | Finding (severity) | Fix | Test(s) |
|---|---|---|---|
| S1 | `AGENTS_ENABLED=false` doesn't stop research runs (Medium) | `start_run` raises `AgentsDisabled` → **503**. `_execute` re-checks before Trends, before the model call, and before each candidate's searches, and stops with `failed` "AI features are disabled (AGENTS_ENABLED=false)". Document that a **restart** is needed | `test_kill_switch_blocks_new_research_runs`, `test_kill_switch_stops_research_before_sources` |
| S2 | Login argon2 CPU/memory DoS by rotating emails (Medium) | Process-wide `BoundedSemaphore(2)` around password verification (wait ≤10 s, then 503 "Login temporarily busy"). Per-IP limiter `login-ip:{ip}`: 20 attempts per window → 429 | `test_password_checks_are_capped_concurrently`, `test_login_per_ip_limit_across_emails` |
| S3 | Unauthenticated audit growth with attacker-chosen emails (Medium-Low) | Failed logins for **unknown** accounts are audited without the email (`{"account": "unknown"}`). Growth is bounded per IP by S2 | `test_failed_login_for_unknown_email_does_not_store_email` |
| S4 | No request body size limit (Low) | Pure ASGI middleware: `Content-Length` > 256 KiB → **413**. Streamed bodies are counted and cut at the same cap | `test_oversized_body_rejected_413`, `test_streamed_oversized_body_rejected` |
| S5 | Masking gaps: phones, `AIza…` keys, `password: x` in free text, Unicode emails (Low) | Add patterns to `_mask_text` | `test_mask_free_text_secrets_phones_unicode_emails` |
| S6 | Email regex is quadratic (2 s on 20k adversarial chars) (Low) | Bounded quantifiers (`{1,64}@{1,253}`) | `test_mask_email_regex_is_fast_on_adversarial_input` (< 0.2 s) |
| S7 | `GET /research/runs*` writes (recovery side effect) (Low) | GETs only **present** foreign-boot runs as failed/interrupted; persisting happens on POST `start_run` only | `test_reading_runs_does_not_write` |
| S8 | YouTube key in the query string (httpx INFO logs URLs) (Low) | Send `X-Goog-Api-Key` header, no `key` param. Pin the `httpx`/`httpcore` loggers at WARNING | update `ok()` in `test_research_youtube.py`; `test_key_sent_as_header_not_in_url` |
| S9 | SQLAlchemy errors include bound parameters such as emails (Low) | `create_engine(..., hide_parameters=True)` | `test_engine_hides_parameters` |
| H1 | No security headers | Middleware: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` on `/api/` | `test_security_headers_present` |
| H2 | `/docs` and `/openapi.json` are public in production | `docs_url`/`openapi_url` set to `None` when `APP_ENV=production` | `test_docs_disabled_in_production` |
| H3 | Moving image tags `redis:7-alpine`, `pgvector/pgvector:pg16` | Pin by digest (as for SearXNG) | `docker compose config` + `up` verified |
| H4 | `.gitignore` gaps | Add `*.pem`, `*.key`, `*.log`, `*.sql`, `*.dump` | `git check-ignore` |
| H5 | CA bundle includes roots from the Disallowed store | Skip thumbprints in `Cert:\LocalMachine\Disallowed` and `Cert:\CurrentUser\Disallowed`. Keep `CurrentUser\Root` (where antivirus roots may live), as owner-decided | Script run + AVG root still present |
| D1 | `docs/safety.md`: 12 corrections | Make every claim match the code. Mark unbuilt features (LangGraph approvals, payload hashes, idempotency, margin maths, caching) as **planned**. Replace the unsafe incident-response steps | Doc review |

## Deferred (with reasons)

- **Double-run / double-shortlist race:** Phase 3b, already planned, needs DB locks and a two-session test.
- **Redis password (`requirepass`):** Phase 11 production hardening. Local-only bind today.
- **`pip-audit` in CI, outbound response size caps, `redis_url` as `SecretStr`, session-table purge, retention jobs:** Phase 10–11.
- **Python 3.11.9 → latest 3.11.x** (stdlib CVEs, incl. `urlsplit` bracketed hosts): owner installs it; then rebuild the venv.
