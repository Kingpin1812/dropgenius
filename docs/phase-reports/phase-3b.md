# Phase 3b Report — Research Dashboard

Date: 2026-11-23 · Branch: `phase-3b-dashboard` · Plan: `docs/superpowers/plans/2026-11-23-phase-3b-dashboard.md` · Spec: `PRD.md` §15 Phase 3 ("Add product research API and UI"), `CLAUDE.md` §9 and §15

## What was implemented

- **A web dashboard** (`frontend/`, Next.js 16 + React 19 + Tailwind 4) on http://127.0.0.1:3000:
  - **Login / logout.** The session token lives in an httpOnly, `SameSite=Strict` cookie. Page scripts can never read it.
  - **Research home:** data-source status, a start form (Google Trends and/or typed topics, max candidates), and recent runs.
  - **Run page:** live status, updated every 3 s until the run finishes. It shows per-source results, warnings, any error, the trace ID, and the candidates table with score breakdowns.
  - **Candidate page:** every piece of evidence with its source link, publish date (or "date unknown") and retrieval time. **Shortlist** and **Dismiss** each ask for confirmation first.
  - **Products page:** everything shortlisted.
  - Loading, empty, error-with-Retry, and "session ended" states on every page. Viewers see no action buttons.
- **A safe gateway** (`/api/backend/...`). It forwards only the 10 backend calls the dashboard needs, adds the token on the server, refuses requests from other websites (Origin check), caps request bodies at 16 KiB, and passes only `limit`/`offset` query parameters.
- **Backend: double-click races closed.** Two simultaneous "start run" or "shortlist" requests now give one success and one 409:
  - run starts take a Postgres advisory lock;
  - shortlist and dismiss take a row lock.
- **Checks:** `scripts\check.ps1` now also runs the dashboard's lint, type check and tests. CI has a dashboard job: lint, types, tests, build.

**PRD Phase 3 exit criterion: "User can run research and inspect evidence-backed product candidates."** ✅ Met, through the browser. Proven by the live check below and the component tests.

## Live verification (2026-11-23, this laptop)

The built dashboard (`next start`, port 3000) was run against the real backend (port 8010; port 8000 belongs to another project), driven over HTTP exactly as a browser would:

| Check | Result |
|---|---|
| Login | ✅ 200. The cookie is `HttpOnly` and `SameSite=Strict`; the token is **not** in the response body |
| Session through the gateway | ✅ `auth/me` returns the admin |
| Pages render | ✅ research, run and candidate pages; `X-Frame-Options: DENY` and `nosniff` are present |
| Research run (typed topic "portable neck fan") | ✅ completed. SearXNG `success`, YouTube `success`. 1 candidate, score 40, **10 evidence items**, all with `retrieved_at` |
| Shortlist | ✅ shortlisted. A second shortlist gives **409**, and the product appears in Products |
| Guards | ✅ a cross-site POST gives **403**; `users` through the gateway gives **404** |
| Logout | ✅ 204. Afterwards `auth/me` gives **401**, and protected pages send you to login |

**Found and fixed during the live check:** the first run failed right after login (401). In a production build the cookie was marked `Secure`, and clients never send a Secure cookie back over plain `http://127.0.0.1`. The flag now follows the real scheme: Secure exactly when the site is served over HTTPS. A test reproduces the bug (it failed first), and the second live run passed 24/24.

## Final review (fresh reviewer, whole branch)

0 critical, 3 important, 9 minor. The security core was confirmed sound: the allowlisted gateway, the httpOnly cookie, the Origin check and the database locks.

**Fixed, each with a test that failed first:**
- With the backend off, a **full page load or refresh** showed Next's generic error page instead of "Can't reach the DropGenius server" with Retry. The page layout now handles it. Live-checked with the backend stopped.
- A **slow** backend (the CPU-only model busy) was reported as "not running", and live updates stopped. Timeouts now say "busy" (or, for a POST, "may still have done it: check before trying again"), and the run page keeps retrying with backoff.

**Deferred (recorded):**
- Behind the dashboard, the backend's per-address login limit is shared. On this PC that was already true (everything is 127.0.0.1). It's fixed at deployment (Phase 11) by forwarding a trusted client address.
- The minors are listed in `memory.md`.

The live check was re-run after the fixes: **24/24**.

## Tests

| Suite | Result |
|---|---|
| Backend (`pytest`, Docker up) | **280 passed**, 0 failed, 0 skipped. Includes 2 new two-session race tests |
| Dashboard (`vitest`) | **89 passed** in 14 files. Lint and type check are clean, and the production build succeeds |

## Files

- **Created:**
  - `frontend/`: app pages and route handlers, components, lib, tests, and config with pinned versions and `package-lock.json`.
  - `backend/tests/integration/test_research_concurrency.py`.
  - `frontend/.env.example`.
  - This report.
- **Edited:**
  - `backend/app/research/service.py` (locks).
  - `.gitignore`, `.env.example`, `scripts/check.ps1`, `.github/workflows/ci.yml`.
  - `README.md` (new §8 Dashboard; later sections renumbered; YouTube quota corrected to 100 units per search).
  - `docs/architecture.md` (decisions 36–40), `docs/threat-model.md` (T25 XSS token theft, T26 CSRF), `memory.md`.
- **Deleted:** none.

## How to run it (PowerShell)

See README §8. In short:

1. **Once:** `cd frontend; $env:NODE_OPTIONS="--use-system-ca"; npm ci`.
2. **Window 1:** start the backend (README §3). Add `--port 8010` if 8000 is taken.
3. **Window 2:** in `frontend`, run `npm run dev`. If the backend is on 8010, first set `$env:DROPGENIUS_API_URL="http://127.0.0.1:8010"`.
4. Open http://127.0.0.1:3000 and log in.

## Keys and accounts

**None new.** Phase 3b uses only what exists: your admin login, plus `YOUTUBE_API_KEY` and `SEARXNG_SECRET` from Phase 3a.

## Known limitations

- **No Content-Security-Policy yet.** It needs per-request nonces for Next.js scripts. Other XSS defences are in place (T25).
- **The dashboard is for this computer only.** There's no HTTPS setup; deployment is Phase 11.
- **No dashboard pages yet for:** AI extraction, users, suppliers.
- **Polling is a fixed 3 s.** A run takes a few minutes on this laptop.

## Security and cost

- **Nothing is published, bought or spent.** Shortlisting only creates a product row in your database.
- Each research run costs YouTube quota: 100 units per candidate searched, out of 10,000 free units per day.
- `npm audit` reports 0 vulnerabilities.

## Next phase (not started)

**Phase 4 — Supplier discovery:** manual/CSV import first, comparison of offers, no fabricated data.
