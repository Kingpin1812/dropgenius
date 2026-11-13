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
| T1 | Prompt injection in retrieved web/supplier content makes an agent call a tool or change policy | Retrieved content is treated as data, never as instructions; tool allowlists per agent; content separated from instructions | 2, 3 |
| T2 | LLM hallucinates prices, supplier facts, or demand numbers | Evidence + source URL + timestamp required; deterministic calculators; "unknown" for missing fields | 3–5 |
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

## Already enforced in Phase 0

- Postgres and Redis listen on `127.0.0.1` only (T6).
- Secrets are `SecretStr` and hidden from `repr` (T5), covered by a test.
- Safe write defaults: `DRY_RUN=true`, `EXTERNAL_WRITES_ENABLED=false` (T4), covered by a test.
- Production refuses the placeholder DB password (T7), covered by a test.
- `/ready` never echoes exception messages (T5), covered by a test.
- Request IDs are validated (T8), covered by a test.

## Not yet addressed (by design: later phases)

Authentication, RBAC, rate limiting, CORS, HTTPS, audit logging, LLM guardrails, approval workflow,
Langfuse redaction, backups. Do not expose this server beyond your own machine until Phase 1+ lands.
