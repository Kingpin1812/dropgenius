# Phase 11b — Deployment hardening: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The project can be backed up and restored (proven by a restore check), is scanned for vulnerable dependencies and leaked secrets, refuses unsafe production settings, and has written runbooks for deployment, rollback, incidents and key rotation. An end-to-end check runs the whole journey across DropGenius and DropShop. **Nothing is deployed:** the owner deploys when ready.

**Spec:** `PRD.md` §15 Phase 11:
- "Add backups, restore tests, security scans, and runbooks."
- "Configure production secrets and HTTPS."
- "Add deployment and rollback procedures."
- "Perform end-to-end, load, and security tests."

The exit criterion: "Production deployment has monitoring, recovery, access control, auditability, and documented operational procedures."

Also `CLAUDE.md` §16 and §17. §17 says: "Do not deploy or introduce production infrastructure during early phases unless explicitly requested". So the deployment files are templates with documentation, and nothing is started on a server.

## Global constraints

- **Backups** go to `backups/` (gitignored), one file per database per run (`pg_dump -Fc` through the Postgres container). The 14 newest are kept, and older ones are removed only by the backup script itself. Credentials come from `.env` and are never printed.
- **The restore check** restores into a scratch database (`<db>_restore_check`), compares row counts of key tables with the live database, then drops the scratch database. It never touches the real databases.
- **Security scans** read only. The pip-audit and npm audit findings are reported; upgrading packages is a separate, reviewed step.
- **Production settings:** the backend refuses to start in production without `METRICS_TOKEN`, with any URL credential in config, or with DropShop or Ollama on plain http to a non-local host. The existing placeholder-password check stays.
- **Tests:** an auth matrix test walks every route of both APIs and expects 401 without credentials, except a short explicit public list.

## Tasks

1. **Backups and the restore check.**
   - `scripts/backup.ps1` covers both databases and keeps the newest 14.
   - `scripts/restore-check.ps1` restores the newest dump into a scratch database and prints a table/count comparison; its exit code is 0 only when the counts match.
   - `.gitignore`: `backups/`.
   - Live run: back up, then run the restore check.
   - Runbook: `docs/runbooks/backup-restore.md`, including Windows Task Scheduler and how to restore for real.
2. **Security scans.**
   - `scripts/security-scan.ps1`:
     - `pip-audit` against `backend/requirements-lock.txt` and the shop's lock (pip-audit is added to the dev extras, pinned);
     - `npm audit --omit=dev --audit-level=high` for `frontend` and `shop/web`;
     - `scripts/secret_scan.py`, which reads git-tracked files for key-like patterns (`dsk_`, `sk-`, `AKIA`, private-key blocks, `password=` with a value) and allows `.env.example` placeholders.
   - Run it and record the results; fix only what is safe and small, and list the rest.
3. **Production settings and the auth matrix.**
   - Settings validators (tests first).
   - `backend/tests/integration/test_auth_matrix.py` and `shop/api/tests/test_auth_matrix.py` iterate the app's routes and require 401 or 403 without credentials, outside the public allowlist (`/health`, `/ready`, `/metrics` (token), `/api/v1/auth/login`, and the DropShop storefront and order endpoints).
4. **Deployment and HTTPS templates, plus runbooks.**
   - `docs/deployment.md`:
     - the architecture on one machine;
     - a Caddy reverse proxy with automatic HTTPS (`infra/caddy/Caddyfile.example`);
     - environment and secret handling, migrations, health checks, uvicorn workers, start order;
     - rollback: a git tag, `alembic downgrade`, restoring a backup.
   - Runbooks:
     - `docs/runbooks/incident-response.md` (Observer, Grafana, traces);
     - `docs/runbooks/rotate-keys.md` (DropShop key, Langfuse, Telegram, sessions);
     - `docs/runbooks/deploy-and-rollback.md`.
5. **End-to-end and load checks, plus the final docs.**
   - `scripts/e2e-check.ps1` runs the whole journey on local servers with test data:
     1. create a product;
     2. add an offer and pricing, and validate;
     3. request a listing in DropShop live with approval;
     4. publish it in the DropShop admin;
     5. place and pay an order in DropShop;
     6. sync it into DropGenius and check the analytics revenue;
     7. generate marketing copy (when the model is up);
     8. back up and run the restore check.
   - Load: `bench.py` at 20 users, plus a DropShop catalog read bench.
   - Docs: README section "Operations and deployment (Phase 11b)", decisions 90–93, T55–T57, the phase report, memory.

## Out of scope

- Deploying to a real server, or buying a domain or TLS certificates: the owner does this, following `docs/deployment.md`.
- Upgrading dependencies flagged by scans: listed for a reviewed follow-up.
- Penetration testing by a third party.
