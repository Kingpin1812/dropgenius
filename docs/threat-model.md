# DropGenius AI — Initial Threat Model

Status: initial (Phase 0). Revisit at the start of every phase that adds an integration,
an LLM call, or a write path. Requirements come from `PRD.md` §9, §19 and `CLAUDE.md` §7, §9.

## Assets

| Asset | Why it matters |
|---|---|
| Money: ad budgets, supplier payments, refunds | Direct financial loss if an action runs unapproved |
| Approval integrity | The core safety promise: no consequential action without a human |
| API credentials (WooCommerce, Meta, Telegram, supplier APIs, Langfuse) | Account takeover, unauthorised writes |
| Business data (products, suppliers, costs, margins, orders) | Wrong decisions if tampered with; confidentiality |
| Customer data (orders, later) | Privacy and legal obligations |
| Store and social reputation | Published false claims or spam |

## Trust boundaries

1. **Browser ↔ API**: every request is untrusted until authenticated and authorised (Phase 1).
2. **API ↔ LLM**: model output is untrusted; it must pass Pydantic validation and deterministic checks before reaching business logic.
3. **API ↔ external providers**: responses are untrusted data, and they can fail, rate-limit, or change shape.
4. **Retrieved content → LLM context**: web pages, supplier listings, reviews and social posts may contain prompt-injection text.
5. **Host ↔ local services**: Postgres, Redis and Ollama must never be reachable from the network.

## Top threats and mitigations

| # | Threat | Mitigation | Phase |
|---|---|---|---|
| T1 | Prompt injection in retrieved web/supplier content makes an agent call a tool or change policy | Retrieved content is treated as data, never as instructions; tool allowlists per agent; content separated from instructions | 2 (partial), 3 |
| T2 | LLM hallucinates prices, supplier facts, or demand numbers | Evidence + source URL + timestamp required; deterministic calculators; "unknown" for missing fields | 2 (partial), 3–5 |
| T3 | Approval bypass: an agent or a retried job executes a write without approval | Approval is a real LangGraph state bound to the exact payload; backend re-checks at execution; idempotency keys; approval-gate tests must be 100% | 6, 7 |
| T4 | Accidental ad spend / purchase | `DRY_RUN=true` and `EXTERNAL_WRITES_ENABLED=false` by default; separate read/write credentials; budget caps; kill switch `AGENTS_ENABLED` | 0 (flags), 7 |
| T5 | Secrets leak via logs, traces, errors, or git | `.env` git-ignored; `SecretStr`; `/ready` returns error class only; Langfuse redaction | 0, 2, 8 |
| T6 | Local services exposed to the network | Compose ports bound to `127.0.0.1` | 0 |
| T7 | Running production with default credentials | App refuses to start when `APP_ENV=production` and `DATABASE_URL` uses `change-me` | 0 |
| T8 | Log/header injection via client-supplied request IDs | `X-Request-ID` accepted only if it matches `^[A-Za-z0-9._-]{1,64}$`, else regenerated | 0 |
| T9 | Unauthorised access to business data or admin actions | RBAC (`admin`/`operator`/`viewer`) enforced on the backend; audit log | 1 |
| T10 | Abuse of expensive endpoints (LLM, research runs) | Rate limits, token/time/tool-call budgets | 1, 2 |
| T11 | Supplier marked "verified" from an LLM statement | Verification requires defined evidence or admin action; LLM cannot set it | 4 |
| T12 | Deceptive marketing (fake reviews, unsupported health claims) | Claim checks against product evidence; policy rules; human approval before publishing | 7 |
| T13 | Stale cached prices/inventory used for a decision | Redis never authoritative; freshness checks; re-read Postgres before consequential actions | 10 |
| T14 | Vulnerable or drifting dependencies | `backend/requirements-lock.txt` applied as pip constraints (`-c`) in CI and in README setup; dependency scanning before production | 0 (lock), 11 |
| T15 | User enumeration via login responses or timing | Identical 401 body for unknown email / wrong password / inactive user; one argon2 verify always runs (dummy hash for unknown emails) | 1 |
| T16 | Session theft or reuse | Tokens are random 256-bit strings; only SHA-256 is stored; 8 h expiry; logout and deactivation revoke immediately (checked server-side every request) | 1 |
| T17 | Brute-force password guessing | 5 failures per email per 15 min → 429 even for the right password; limiter outage fails closed (503); passwords 12–128 chars, argon2id; only the first blocked attempt per window is audited (no unbounded audit growth). Hardening (2026-11): 20 attempts per client address per window across all emails; at most 2 concurrent argon2 checks (503 when saturated); unknown-account failures audited without the email. **Trade-off:** anyone who knows an email can still keep that account locked out by sending 6 bad logins every 15 min (now from several addresses) | 1 |
| T18 | Privilege escalation through request payloads | `extra="forbid"` on every request model; role only settable by an admin; `status` / `verification_status` never accepted from clients | 1 |
| T19 | Trace data leaves the machine (Langfuse Cloud) | Export-time masking (emails incl. non-English, OpenAI/Langfuse/Google keys, bearer tokens, inline `password: x`, 10–15-digit phone numbers, secret-named JSON fields; bounded regexes, no ReDoS). Names and street addresses are *not* detected; root span input is a summary, not the pasted text; `user_id` is a UUID; tracing is off unless both keys are set; tests never export | 2 |
| T20 | TLS interception by antivirus / proxy breaks or weakens HTTPS | Verify against the OS trust store (`truststore`); verification is never disabled; `TLS_USE_SYSTEM_TRUST_STORE` switch | 2 |
| T21 | Runaway or abusive model use (slow CPU, long prompts) | Concurrency cap 1 (429 when busy), 120 s timeout, input cap (15,000 chars pasted / 20,000 prompt), 1,024 output tokens, model allowlist, `AGENTS_ENABLED` kill switch; only admin/operator can call AI | 2 |

| T22 | Hostile research content (injected instructions in trend titles/news/search results, `javascript:` links, huge snippets, XML bombs) | `defusedxml` parsing; http(s)-only URLs ≤1000 chars; titles/snippets cleaned and truncated; topics sent only inside a random-boundary data block; product names must appear in the topic text outside injected sentences | 3a |
| T23 | API keys leaking through URLs | YouTube key sent in the `X-Goog-Api-Key` header (not the URL), redirects not followed for that call, httpx/httpcore loggers pinned at WARNING; connector warnings are fixed text, never `str(exc)`; key is `SecretStr`; tests prove the key is absent from results, run records and API responses | 3a |
| T24 | Research abuse / runaway cost (many runs, many outbound calls, quota burn) | One run at a time (409); `max_topics` ≤20, `max_candidates` ≤10, ≤5 results per source per candidate; 1 Trends call per run; only admin/operator can start runs | 3a |
| T25 | Session token stolen by a script in the page (XSS) | Token only in an httpOnly cookie (never in JS or the response body); untrusted text rendered as text only (no `dangerouslySetInnerHTML`); only `http(s)` links are clickable, opened with `rel="noopener noreferrer"`; `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: no-referrer` on dashboard pages. A Content-Security-Policy is not set yet | 3b |
| T26 | Cross-site request forgery against the dashboard | `SameSite=Strict` cookie; every state-changing route requires an `Origin` equal to the site (missing Origin refused); the proxy forwards only 10 allow-listed calls, so even a forged same-site call cannot reach users or AI endpoints | 3b |
| T27 | Hostile or oversized CSV (formula cells, huge cells, 10k rows, odd encodings) | 200 rows / 200 KiB (proxy 240 KiB, backend 256 KiB); each cell validated by the offer schema with length limits; cells stored as text, never evaluated or exported; errors are fixed text with the row number, never the cell value; nothing is written unless every row is valid | 4 |
| T28 | Supplier marked "verified" without evidence (by a user, a CSV, or the AI) | Only the admin-only verification endpoint changes it, with a required reason, audited with old/new status; schemas reject `verification_status` anywhere else (`extra="forbid"`); no AI tool can reach it | 4 |
| T29 | Fabricated supplier data (invented prices, shipping, exchange rates) | Unknown fields stay NULL and are shown as "Unknown"; landed cost only when both inputs are known; no currency conversion; leads are search results that are never stored as offers | 4 |
| T30 | AI or user input silently altering financial numbers | Calculations are pure Decimal code with fixed versions; no AI path touches money; inputs are validated (ranges, 2/4 decimals); percent → rate conversion is done on digits, never floats | 5 |
| T31 | Stale or changed settings making old results misleading; unapproved status changes | Settings are append-only versions; every validation stores its inputs and results as a snapshot; overrides are admin-only with a reason, audited | 5 |
| T32 | Approval bypass (a workflow, an operator, a crafted resume, or the AI moving a protected action on without an admin) | Approval is a LangGraph interrupt backed by an `approvals` row; only the admin-only decision endpoint changes it; the decision must quote the SHA-256 hash of the exact payload shown (else 409); `resume` refuses runs waiting for approval and the resume value is ignored; no AI node can reach the decision | 6 |
| T39 | Harmful or deceptive marketing copy (health claims, guarantees, fake urgency, fake reviews or discounts, wrong prices) | Deterministic `marketing-rules-v2` on every version after normalisation (invisible characters, look-alike letters, hashtags); blocking findings make approval impossible; approval re-checks against today's facts and price; prices compared as Decimal with the product's price and currency; drafts are never posted (no publishing adapter). Residual risk: paraphrased claims and non-English copy pass the rules, so a human reads every approved version | 7c |
| T40 | Prompt injection through product or supplier text used as facts | Facts are sanitised and fenced as untrusted data for the model; the rules check the output regardless; product and supplier text never counts as evidence for a claim (only the operator's key facts, and none that contain instructions); echoed instructions are flagged | 7c |
| T37 | A listing sent to the store without approval, or different from what was approved (edited after the request, readiness undone, switched from dry run to live) | `publish_listing` waits in a LangGraph interrupt; only an admin decision quoting the payload hash moves it on; execution rebuilds the payload (listing fields, readiness, writes mode) and stops as stale on any change; product readiness is re-checked; one execution per approval | 7b |
| T38 | Store credential leak, or a store error confusing state | The DropShop key lives only in `.env` (`SecretStr`), is sent only in the Authorization header, and never appears in errors, `repr()`, logs, audit details or API output; store errors are fixed texts; a failed send leaves the listing "failed" with the reason and the approval's outcome recorded, and can be retried safely (SKU idempotency) | 7b |
| T34 | Overselling or price tampering in DropShop (a shopper edits prices, two buy the last unit) | Orders accept only product ids and quantities (extra fields 422); prices come from the database; stock is locked and decremented in one transaction; quantities 1–10 per product; tested with two real connections | 7a |
| T35 | Order enumeration or someone else's order (guessed id) | Each order has its own random token (only its SHA-256 stored), kept in an httpOnly cookie; without it the order is 404 for viewing and paying; order creation limited to 10 a minute per shopper address (the website forwards it); unpaid orders expire after 30 minutes and release stock | 7a |
| T36 | A stolen or over-powerful integration key | Keys are hashed, shown once, scoped (read or read_write), revocable, and can never delete; integration input has no status field (always draft); a key can change only drafts it added, never admin products or anything published; admin tokens and keys are not interchangeable | 7a |
| T33 | Replay, double execution, or approving one thing and running another | Decisions lock the approval and its run (two admins at once: the second gets 409; a run that is over or a superseded approval: 409); the payload includes live settings, supplier verification, quote freshness and product status; only an executed approval sets `ready_for_listing_at`; Before executing, the payload is rebuilt from the database and re-hashed; a change marks the approval stale and stops; execution is claimed once with a conditional UPDATE; decisions are one-time (409 on a second); single active workflow per product under a row lock; who/what/when/reason audited | 6 |
| T53 | Shopper personal data copied into DropGenius (privacy, larger breach impact) | The integration orders endpoint returns only status, money, country, times and items (a test asserts the exact field set and that no name, email, address or postal code appears); DropGenius models have no such columns | 11a |
| T54 | Misleading sales numbers (pending counted as revenue, currencies mixed, unknown costs shown as 0, invented explanations) | Deterministic Decimal maths per currency; revenue = paid + shipped only; margins only from same-currency validations, otherwise "unknown"; notes are fixed templates tagged fact or hypothesis, with no LLM | 11a |
| T55 | Data loss with no working way back (disk failure, bad migration, deleted rows) | Daily `pg_dump` of both databases with 14 kept; a restore check that restores into scratch databases and compares every table's row count; runbooks for restoring and for rolling back a deploy (migration downgrade, then restore only if data was damaged) | 11b |
| T56 | A known-vulnerable dependency or a secret committed to the repository | `scripts/security-scan.ps1`: pip-audit on the backend lock file and DropShop's installed packages, npm audit (high, production dependencies), and a secret scan of git-tracked files for key formats, private keys and passwords in URLs; TLS verification is kept on (system trust store) | 11b |
| T57 | An unsafe production setup (an API, database or monitoring tool exposed, plain http, missing metrics token, a route left without a login check) | The backend refuses to start in production with unsafe settings; auth matrix tests walk every route of both APIs from OpenAPI and expect 401 except an explicit list of public routes (health, login, and DropShop's catalog and checkout; an order needs its own token); the deployment guide exposes only the two websites behind Caddy HTTPS, with everything else on 127.0.0.1 and a firewall allowing 22, 80 and 443 only | 11b |
| T51 | A stale or poisoned cache shown as fresh, or overriding real data | Only research answers are cached (never business records); only successful answers; original retrieval times kept and "From cache" shown; TTLs; admins can clear; cache keys hold hashes, not user text; a Redis failure falls back to the source | 10 |
| T52 | Over-eager deletion (prune removing business records, active runs or audit history) | Four narrow policies with fixed tables; preview by default, `--apply` audited; never products, offers, suppliers, listings, drafts, approvals, runs, candidates or non-incident audit events; checkpoints only of runs completed or failed beyond the cutoff | 10 |
| T49 | A poisoned or edited dataset, recording or baseline hides a regression | Content SHA-256 in every report, recording and baseline; a mismatch is refused (setup error), never compared; new results become the baseline only by an explicit `--save-baseline` and a reviewed commit of `evals/` | 9 |
| T50 | Evaluation runs causing side effects or abuse (publishing, spending, hammering the model) | The eval code calls agent functions only (no store, workflow or publishing imports); runs write only their own `eval_runs` row and audit events; starting a run is admin-only; one live run at a time (409); live runs need the model up (503); tests and CI use replay only | 9 |
| T45 | Secrets or personal data leaking into traces, logs or metrics (prompts, tokens, emails, URLs with keys, exception text) | `RedactingSpanExporter` drops prompt/answer attributes and masks keys, tokens, passwords, cookies, emails, phones, URL credentials and `bot<id>:<secret>` in attributes, events and status messages; the collector deletes credential headers again; log lines are masked; metric labels are route templates and fixed status names; error responses never echo the exception | 8 |
| T46 | Monitoring endpoints exposing data (metrics, Jaeger, Prometheus, Grafana, collector) | Every container port binds 127.0.0.1; `/metrics` needs `METRICS_TOKEN` in production (404 without it, constant-time compare); Grafana refuses to start without a password, anonymous access and sign-up off; Jaeger stays in memory | 8 |
| T47 | An observer or notifier that changes things or can be abused (auto-remediation, spam, token leak) | The Observer only reads and writes its own incident audit rows (a test proves business tables are unchanged); one incident and one message per condition; Telegram only with both values set, own untraced client, no redirects; admins only for "evaluate now" | 8 |
| T48 | Monitoring blind spots (the Observer down, provider credentials revoked, workflows failing quietly) | External Prometheus rules: backend down, Observer stalled, 5xx rate, p95, workflow failure spike, provider 401/403/429/5xx, Postgres/Redis down, model errors, token budget (promtool unit tests) | 8 |

## Already enforced in Phase 0

- Postgres and Redis listen on `127.0.0.1` only (T6).
- Secrets are `SecretStr` and hidden from `repr` (T5), covered by a test.
- Safe write defaults: `DRY_RUN=true`, `EXTERNAL_WRITES_ENABLED=false` (T4), covered by a test.
- Production refuses the placeholder DB password (T7), covered by a test.
- `/ready` never echoes exception messages (T5), covered by a test.
- Request IDs are validated (T8), covered by a test.

## Enforced in Phase 1

- Authentication on every `/api/v1` endpoint except login (T9). The backend checks roles with `require_roles` (T9, T18).
- Login brute-force limit, failing closed (T17). Other endpoints are not yet rate-limited (the rest of T10).
- Equal login failure responses with a dummy-hash timing guard (T15).
- Hashed, expiring, revocable session tokens (T16).
- An audit log for logins, failed logins, rate-limit hits, logouts, user creation and record creation. It stores no passwords or tokens.
- Suppliers cannot be marked verified through the API (T11, the API half).

All of these are covered by integration tests in `backend/tests/integration/`.

## Enforced in Phase 2

- **T1 (partial):**
  - Untrusted text is fenced in a random-boundary block in the user message, never the system prompt.
  - Injection signals are reported as warnings.
  - Features whose only evidence is instruction-like text are dropped. This was verified live against llama3.2.
  - There are no tools that write: write tools are refused unless `EXTERNAL_WRITES_ENABLED=true` and `DRY_RUN=false`.
- **T2 (partial):** model output is schema-constrained and Pydantic-validated. Every feature must quote the source verbatim, from sentences with no injection signal, and the name and category must appear in that text.
  - **Known limit:** the check proves a quote exists, not that it supports the feature. A model could pair "FDA approved" with the quote "3 speeds".
  - Signal detection is heuristic, so a human reviews AI output before it is used. Phase 9 evaluations will measure this.
- **T19, T20, T21:** as listed in the table above.

Tests cover each item: `tests/unit/test_guardrails.py`, `test_llm_provider.py`, `test_tracing.py`, `test_tool_registry.py`, `test_tls.py`, and `tests/integration/test_ai_api.py`.

## Enforced in Phase 3a

- **T22, T23, T24** as listed in the table above.
- **T1/T2 extended to research:** the trend agent can only copy names present in the topic text, and scores are deterministic. "A trend is not proof of sales" is stated in the UI copy and in candidate warnings.
- **Supplier "verified" (T11)** is untouched by research: shortlisting creates a *product*, never a verified supplier.

Tests: `tests/unit/test_research_*.py`, `test_trend_candidates.py`, `tests/integration/test_research_api.py`, `test_research_models.py`.

## Security hardening (2026-11-23)

Audit of Phases 0–3a plus `docs/safety.md`. Plan: `docs/superpowers/plans/2026-11-21-security-hardening.md`.

- **T21 extended:** `AGENTS_ENABLED=false` also refuses new research runs (503) and fails queued ones before any source is called.
- **T17, T19, T23** strengthened as described in the table. Known limits: the per-address login limit keys on the address the server sees (shared on localhost or behind a proxy: revisit in Phase 11); 500 responses carry no security headers; `Cache-Control: no-store` keys on the `/api/` path (revisit if the app is ever mounted under a prefix).
- **New:** request bodies over 256 KiB → 413 (chunked uploads counted too); security headers (`nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` on `/api/`); `/docs` and `/openapi.json` off in production; SQL errors hide bound parameters; GET routes never write; Docker images pinned by digest; CA export skips distrusted/expired roots.

Tests: `tests/unit/test_http_hardening.py`, `test_password_slots.py`, additions in `test_tracing.py`, `test_research_youtube.py`, `tests/integration/test_auth_api.py`, `test_research_api.py`.

## Enforced in Phase 3b

- **T25, T26** as listed above. Tests: `frontend/app/api/auth/auth.test.ts`, `frontend/app/api/backend/proxy.test.ts`, `frontend/lib/server/allowlist.test.ts`, `frontend/components/research/candidate.test.tsx` (hostile evidence).
- **Double run/shortlist race** closed (advisory lock, row lock): `backend/tests/integration/test_research_concurrency.py`.

## Enforced in Phase 4

- **T27, T28, T29** as listed above. Tests: `backend/tests/unit/test_csv_import.py`, `test_supplier_compare.py`, `test_offer_schemas.py`, `backend/tests/integration/test_offers_api.py`, `test_offer_models.py`, `test_offer_concurrency.py`, and `frontend/components/products/*.test.tsx`, `frontend/components/suppliers/suppliers.test.tsx`.

## Enforced in Phase 5

- **T30, T31** as listed above. Tests: `backend/tests/unit/test_pricing.py` (hand-worked fixtures), `test_risk_rules.py`, `backend/tests/integration/test_validation_api.py`, `frontend/lib/percent.test.ts`, `frontend/components/validation/*.test.tsx`.

## Enforced in Phase 7c

- **T39, T40** as listed above. Tests: `backend/tests/unit/test_marketing_rules.py`, `backend/tests/integration/test_marketing_api.py`, `test_marketing_generate.py` (`test_injected_facts_cannot_unlock_claims`), `frontend/components/marketing/marketing.test.tsx`.

## Enforced in Phase 7b

- **T37, T38** as listed above. Tests: `backend/tests/unit/test_store_adapter.py`, `backend/tests/integration/test_store_status_api.py`, `test_listings_api.py`, `test_listing_workflow.py`, `frontend/components/listings/listings.test.tsx`.

## Enforced in Phase 7a

- **T34, T35, T36** as listed above. Tests: `shop/api/tests/` (`test_store.py`, `test_concurrency.py`, `test_integration_api.py`, `test_admin_*.py`) and `shop/web` (`route.test.ts`, `proxy.test.ts`, `allowlist.test.ts`, component tests).

## Enforced in Phase 6

- **T32, T33** as listed above. Tests: `backend/tests/integration/test_approvals.py`, `test_pipeline.py`, `test_workflows_api.py` (wrong hash, operator 403, double decide, fake resume, change → stale, execute once, restart from Postgres), `test_checkpoints.py`, `frontend/components/workflows/workflows.test.tsx`.

## Enforced in Phase 11b

- **T55, T56, T57** as listed above. Checks:
  - `scripts/restore-check.ps1` (exit 0 only when every count matches);
  - `scripts/security-scan.ps1`;
  - `backend/tests/unit/test_config.py` (production refusals);
  - `backend/tests/integration/test_auth_matrix.py` and `shop/api/tests/test_auth_matrix.py`;
  - `scripts/e2e-check.ps1` (nothing reaches DropShop before approval, products arrive as drafts, no buyer data in what DropGenius reads, no key in any log).

## Enforced in Phase 11a

- **T53, T54** as listed above. Tests: `shop/api/tests/test_integration_orders.py` (no personal data, paging, key needed), `backend/tests/unit/test_store_orders.py`, `test_analytics.py` (exact sums, currencies, unknown costs, periods, notes), `backend/tests/integration/test_analytics_sync.py` (idempotent sync, status changes, errors, roles, audit), `frontend/components/analytics/analytics.test.tsx`.

## Enforced in Phase 10

- **T51, T52** as listed above. Tests: `backend/tests/unit/test_research_cache.py`, `backend/tests/integration/test_research_cache_redis.py` (clearing keeps non-cache keys), `test_cache_api.py` (admin only, audited, 503/409), `test_retention.py` (business records and active runs kept, preview changes nothing, apply audited).

## Enforced in Phase 9

- **T49, T50** as listed above. Tests: `backend/tests/unit/test_eval_datasets.py` (SHA, validation), `test_eval_cli.py` (mismatch and missing recording are setup errors, tampering blocks), `test_eval_baseline.py`, `backend/tests/integration/test_eval_runs_api.py` (admin only, 409, 503, interrupted runs, audit), `backend/tests/evals/test_release_gate.py`.
- **T40 strengthened:** `backend/tests/unit/test_marketing_facts_filter.py`, since fact text with instruction-like signals (and the lines that continue it) no longer reaches the marketing model. Instructions without signal words still do; the content rules remain the control.

## Enforced in Phase 8

- **T45, T46, T47, T48** as listed above. Tests: `backend/tests/unit/test_telemetry.py` (redaction, ids, 500 body), `test_metrics.py` (labels, token), `test_provider_telemetry.py`, `test_observer_rules.py`, `test_monitoring_config.py` (local-only ports, pinned images, alert metrics exist), `backend/tests/integration/test_observability_trace.py` (exit criterion), `test_observer.py` (read-only, roles); promtool: `infra/monitoring/prometheus/alerts.test.yml`.

## Not yet addressed (by design: later phases)

- Content-Security-Policy for the dashboard (needs per-request nonces for Next.js scripts).
- Behind the dashboard every login reaches the backend from the dashboard server's address, so the per-address login limit is shared by all users. Fix at deployment: forward a trusted client address (`X-Forwarded-For` + uvicorn `--forwarded-allow-ips`) (Phase 11).
- The Origin check compares with the request's Host header (DNS-rebinding exposure). Fix at deployment: a configured `DASHBOARD_ORIGIN` allow-list (Phase 11).

- Redis password (local-only bind today), `pip-audit` in CI, outbound response size caps, session-table purge: Phase 10–11.
- A general API rate limit (non-login).
- CORS and HTTPS.
- Password reset/change and account deactivation endpoints.
- Backups (Phase 11).

Don't expose this server beyond your own machine until HTTPS and the deployment review are done.
