# Phase 11b Report — Deployment hardening

PRD §15 Phase 11: "Add backups, restore tests, security scans, and runbooks. Configure production secrets and HTTPS.
Add deployment and rollback procedures. Perform end-to-end, load, and security tests."

**Nothing was deployed.** The deployment files are templates and instructions for when you decide to go live
(CLAUDE.md §17).

## What was implemented

- **Backups that are proven to restore.**
  - `scripts/backup.ps1` dumps both databases (`pg_dump -Fc` inside the Postgres container) into `backups\` and keeps
    the newest 14.
  - `scripts/restore-check.ps1` restores the newest dumps into scratch databases, compares every table's row count
    with the live one, and drops the scratch copies. Exit code 0 only when all counts match.
  - Runbook: `docs/runbooks/backup-restore.md`, with Task Scheduler steps and a real restore.
- **Security scan** (`scripts/security-scan.ps1`, read-only):
  - pip-audit on the backend lock file and on DropShop's installed packages;
  - npm audit (high, production dependencies) for both websites;
  - `scripts/secret_scan.py` over git-tracked files.
- **Production refuses unsafe settings at startup:**
  - placeholder database password;
  - `METRICS_TOKEN` missing or under 24 characters;
  - credentials in service URLs;
  - plain `http` to another machine.
- **Auth matrix tests** for both APIs. Every route from the app's OpenAPI document must answer 401 without a login,
  except a short public list.
- **Deployment guide and HTTPS template:**
  - `docs/deployment.md`: one server; only the two websites public, behind Caddy; everything else on 127.0.0.1;
    firewall 22/80/443.
  - `infra/caddy/Caddyfile.example`.
- **Runbooks:** `incident-response.md`, `rotate-keys.md`, `deploy-and-rollback.md`.
- **End-to-end check** (`scripts/e2e-check.ps1`), the whole journey across both apps:
  1. product;
  2. offer;
  3. pricing;
  4. validation with approval;
  5. listing with approval, arriving in DropShop as a draft;
  6. publishing it as the shop admin;
  7. a paid order;
  8. sync;
  9. analytics revenue;
  10. AI marketing draft;
  11. backup and restore check.

  Every step is a `PASS`/`FAIL` line, and the exit code says whether all passed.
- **Load check for the shop:** `bench.py --target shop` (the public catalog; no login).

## Live verification

2026-12-02, this laptop (8 CPU threads, no GPU, Docker Postgres and Redis, Ollama `llama3.2`). Phase 11b code with
the main branch's virtual environments.

**Backups and the restore check** (Task 1): both databases backed up. The restore check restored them and found the
same row counts in every table (dropgenius 21 tables, dropshop 7). `Restore check: OK`.

**Security scan** (Task 2):
- pip-audit, backend lock file: no known vulnerabilities.
- pip-audit, DropShop's installed packages: the first run flagged an old setuptools in the shop's virtual environment.
  It was upgraded to 84.2.1; nothing else was found.
- npm audit, both websites: 0 vulnerabilities.
- Secret scan: no findings.
- Re-run on the final branch: `Security scan: nothing found` (exit code 0).

**End-to-end check** (`scripts/e2e-check.ps1`): **18 PASS, 0 FAIL**, in 276 s, including the AI step.

| Step | Result |
|---|---|
| DropGenius reaches DropShop | reachable, writes `live` (this process only) |
| Validation | waits for approval; after approval the product is ready for listing |
| Listing | **nothing in DropShop before approval**; after approval exactly 1 product, status **draft**, price 999.00 |
| Shop admin publishes, shopper orders 2 and pays | paid, total 1998.00 |
| Sync and analytics | synced; product revenue **1998.00** for 2 units (hand maths: 2 × 999.00) |
| Buyer personal data in what DropGenius reads | none |
| AI marketing draft (`product_copy`) | written and checked by the content rules, 0 findings, not blocked, never posted |
| Backup, then restore check | both OK |
| Clean-up | temporary DropShop key revoked; 0 servers left; 0 errors in the DropGenius log; no key in any log |

**Load, 20 users at once, 200 requests per endpoint** (one uvicorn process each; read-only):

| Endpoint | p50 / p95 / max ms | Errors |
|---|---|---|
| DropShop `/health` | 75 / 102 / 151 | 0 |
| DropShop `/api/v1/store/products` (public catalog) | 226 / 329 / 413 | 0 |
| DropGenius `/health` | 80 / 127 / 265 | 0 |
| DropGenius `/api/v1/products` | 430 / 889 / 965 | 0 |
| DropGenius `/api/v1/research/runs` | 578 / 1053 / 1196 | 0 |
| DropGenius `/api/v1/approvals` | 458 / 756 / 853 | 0 |

No errors at 20 users. Answers are about 4× slower than with 10 users in Phase 10 (p95 under 260 ms). The requests
queue on a single process, and the database now holds more test records. The backend must stay one process, because
workflows run inside it (`docs/deployment.md`). For a team of operators that is enough. The shop catalog stays well
under half a second.

## Final review (fresh reviewer, whole branch)

Verdict: **ready after fixes**. It found nothing that could touch the real databases and no way around the
production checks. 1 critical, 5 important and several minor findings, all fixed except the two noted at the end:

1. **Critical: the guide ran the backend with 2 worker processes.** Workflows, research runs and the Observer run
   inside the server process. A second process would mark the first one's running work as failed, close its
   approvals and send every alert twice. The guide now says one process, never `--workers`.
2. **The e2e clean-up could stop halfway** (PowerShell 5.1 treats "process not found" on stderr as an error). Each
   clean-up step now runs on its own. The key-in-log check now reads DropShop's logs too.
3. **DropShop's per-address limits are shared in production.** Checkout runs through the website, so "10 orders per
   minute" applies to the whole shop. This is now documented, with advice to block abusive addresses in front of the
   app. A code fix (passing the real visitor address) is listed as a limitation.
4. **Prometheus could not scrape a server set up this way.** The guide now says plainly that Prometheus and Grafana
   are not wired for a server, and that production alerts come from the Observer through Telegram.
5. **The rollback runbook skipped DropShop's migrations and the lock file.** Both are covered now.
6. **The vLLM URL (which carries its API key) and the trace collector URL were not checked.** Both are now; there
   are tests for `localhost`, `[::1]`, `localhost.example.com` and credentials on a local URL.

Minor fixes:
- the DropShop auth test lists each public route (and checks that an order needs its own token);
- the secret scan refuses `.env.local` and `.env.production`;
- `backup.ps1` accepts `-Keep` from 1 to 365 only, never leaves a half-written dump, and always removes its
  temporary file;
- the restore runbook uses an all-or-nothing restore, checks the exit code, and asks for encrypted copies;
- the websites get their own small environment files;
- the cron backups are spelled out;
- Python 3.12 is named for Ubuntu 24.04.

Not changed: the secret scan still skips test folders (they hold fake keys on purpose), and `--no-owner` was dropped
from `pg_dump` (it had no effect there).

## Tests

| Suite | Result |
|---|---|
| Backend (lint, format, types, all tests) | **896 passed**: production settings 15 (new), auth matrix 2 (new), plus everything before. Two older tests that started production without a `METRICS_TOKEN` were updated |
| DropShop API | **84 passed**: auth matrix 4 (new) |
| End-to-end check after the fixes | **18 PASS, 0 FAIL** in 116 s, AI step included |
| Security scan | nothing found |
| Dashboard / DropShop website | not changed in this phase. Last run on main: 254 and 56 |

## How to use it

README §17b. Nothing to migrate.

## Keys and accounts

Nothing new for local use. For going live (when you decide to):
- a server;
- two domain names;
- a new `METRICS_TOKEN`;
- a new database password;
- a new DropShop key, made in the production shop.

## Known limitations

- **Not deployed:** going live is a manual step that follows `docs/deployment.md`.
- **Backups stay on this PC** until you copy them elsewhere. A disk failure would take both the data and the backups.
- **Per-address limits are shared by all visitors in production.** Each API sees only its website's address. This
  affects:
  - DropGenius logins;
  - DropShop admin logins;
  - **DropShop checkout: 10 orders per minute for the whole shop.**

  Until the websites pass the real visitor address (a code change), block abusive addresses in front of the app
  (`docs/deployment.md` §5).
- **Prometheus and Grafana are not wired for a server.** In production, alerts come from the Observer through
  Telegram.
- **The backend must run as one process** (workflows and the Observer run inside it).
- **The end-to-end check uses your local dev databases** and leaves test records named `E2E-…`. This is the same
  approach as the earlier phase checks.
- **No third-party penetration test.**

## Security and cost

- The scans and the restore check are read-only on your real data.
- The e2e check switches shop writes on only for the server process it starts. It revokes its temporary DropShop
  key and never prints passwords or keys; a check confirms that no key appears in the logs.
- No paid services. Going live costs a server and domains (your choice of provider).
