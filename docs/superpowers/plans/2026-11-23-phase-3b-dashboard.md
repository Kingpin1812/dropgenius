# Phase 3b — Research Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An operator can log in to a web dashboard, start a product-research run, watch it progress, inspect evidence-backed candidates, shortlist or dismiss them, and see the resulting products. This completes the PRD Phase 3 exit criterion ("User can run research and inspect evidence-backed product candidates").

**Architecture:**
- A Next.js App Router app in `frontend/` acts as a *backend-for-frontend*.
- The browser never sees the bearer token. A Next.js route handler logs in to FastAPI and stores the token in an httpOnly cookie. Every data call goes through one allow-listed proxy route (`/api/backend/...`) that adds the token server-side.
- Pages are thin server components: they check the session and render client components. Those fetch through the proxy and own the loading, empty, error, and retry states.
- Backend change: the carried double-click race fix.

**Tech Stack:** Next.js 16.4.5, React 19.3.1, TypeScript 5.9.3, Tailwind CSS 4.3.5, Vitest 5.1.0 + Testing Library + jsdom 31.0.0, ESLint 10.14.0. Backend: FastAPI/SQLAlchemy as before.

**Spec:**
- `PRD.md` §"Phase 3 — Product research" ("Add product research API and UI").
- `CLAUDE.md` §15 (Frontend Standards) and §9 (security).
- `memory.md` §"NEXT: Phase 3b".

## Global Constraints

- **Exact pinned versions** (`"save-exact"`; each at least 2 weeks old on 2026-11-23):

  | Package | Version |
  |---|---|
  | `next` | 16.4.5 |
  | `react`, `react-dom` | 19.3.1 |
  | `typescript` | 5.9.3 |
  | `tailwindcss`, `@tailwindcss/postcss` | 4.3.5 |
  | `vitest` | 5.1.0 |
  | `@vitejs/plugin-react` | 6.2.1 |
  | `jsdom` | 31.0.0 |
  | `@testing-library/react` | 16.3.3 |
  | `@testing-library/user-event` | 14.6.8 |
  | `@testing-library/jest-dom` | 7.0.1 |
  | `eslint` | 10.14.0 |
  | `eslint-config-next` | 16.4.5 |
  | `@types/react`, `@types/react-dom` | 19.3.0 |
  | `@types/node` | 24.19.2 |

  No other runtime dependencies (no UI kit, no state library, no fetch library).
- **npm behind AVG:** run `$env:NODE_OPTIONS="--use-system-ca"` first. TLS checks are never disabled.
- **The token never reaches browser JavaScript.**
  - Cookie `dg_session`: `httpOnly`, `sameSite: "strict"`, `path: "/"`, `secure` when `NODE_ENV === "production"`, `expires` = the backend's `expires_at`.
  - No `NEXT_PUBLIC_*` variable holds a URL or secret.
- **Backend URL** comes from the server-only env `DROPGENIUS_API_URL` (default `http://127.0.0.1:8000`). Use `127.0.0.1`, never `localhost` (IPv6 stall on this PC). Port 8000 may be taken by the owner's other project; then use 8010.
- **Dev server:** `next dev -H 127.0.0.1 -p 3000`.
- **Copy rules** (CLAUDE.md §15):
  - Statuses are shown as words: Queued, Running, Completed, Failed.
  - Every evidence item shows its source link, `published_at` (or "date unknown") and `retrieved_at`.
  - Times are shown in the viewer's local time, with the UTC ISO value in the `title` attribute.
  - "A trend is not proof of sales" appears on the run and candidate pages.
  - Error messages are plain language, never raw JSON.
- **Untrusted text** (titles, snippets, names) is rendered as text only (no `dangerouslySetInnerHTML`). External links:
  - only `http:`/`https:`;
  - `target="_blank" rel="noopener noreferrer"`.
- **Role awareness:** the Start, Shortlist and Dismiss controls render only for `admin`/`operator`. The backend still enforces roles.
- **Frontend checks:** `npm run lint`, `npm run typecheck`, `npm test`, and `npm run build` all pass. Backend gates are unchanged (ruff, ruff format, mypy `app`, pytest).

## Review Focus

1. **Backend down or unreachable:** every page shows "Can't reach the DropGenius server. Is it running?" with a Retry button. The page never crashes or goes blank. → tests in Tasks 2 and 5.
2. **Session expires mid-use** (backend 401 through the proxy): the client clears the session and goes to `/login?expired=1`, which says "Your session ended. Please log in again." → tests in Tasks 4 and 5.
3. **Hostile evidence text** (`<script>`, `javascript:` URL, 5,000-character title): shown as inert text; a non-http link renders as plain text, not an anchor; long text wraps or clamps without breaking the layout. → test in Task 7.
4. **Double-click on Start / Shortlist:**
   - only one request leaves the browser (the button is disabled while in flight);
   - if two arrive anyway, the backend answers one 201/202 and one 409, and the UI shows the 409 message.
   → tests in Tasks 1, 5 and 7.
5. **Leaving a running run's page:** polling stops on unmount and on any final status (completed/failed). No requests continue in the background. → test in Task 6.

---

### Task 1: Backend — close the double-click races

**Files:**
- Modify: `backend/app/research/service.py` (`start_run`, `shortlist_candidate`, `dismiss_candidate`)
- Test: `backend/tests/integration/test_research_concurrency.py` (new)

**Interfaces:**
- Produces: unchanged API. `POST /research/runs` → 202 or 409. `POST /candidates/{id}/shortlist` → 200 or 409. Exactly one Product per shortlisted candidate.

- [ ] **Step 1: Write the failing tests.** They use the session-scoped `test_engine` fixture. Two real `Session`s commit to `dropgenius_test`, and the rows they create are deleted in a `finally` block.
  - `test_two_simultaneous_starts_create_one_run`:
    - Two threads, started together by a `threading.Barrier(2)`, each call `start_run(...)` then `commit()` in their own session.
    - Assert exactly one thread gets `RunConflict`, and the table holds exactly one queued run created by the test user.
    - To make the race real without the fix, monkeypatch `service.recover_interrupted_runs` to sleep 0.2 s once before returning.
  - `test_two_simultaneous_shortlists_create_one_product`:
    - Same pattern on one candidate.
    - Assert one `CandidateAlreadyShortlisted` and exactly one `Product` with that name.
    - Widen the window with a 0.2 s sleep injected into `record_audit` via monkeypatch.
- [ ] **Step 2: Run the tests and confirm they fail.**
  `cd backend; .\.venv\Scripts\python -m pytest tests/integration/test_research_concurrency.py -v`
  Expected: FAIL (two runs or two products created).
- [ ] **Step 3: Implement.**
  - In `start_run`, first statement after the kill-switch check: `db.execute(select(func.pg_advisory_xact_lock(RESEARCH_START_LOCK)))`, with `RESEARCH_START_LOCK = 0x44_47_52_53` (module constant, "DGRS"). The lock is held until the caller commits, so the second request sees the first run and gets `RunConflict`.
  - In `shortlist_candidate` and `dismiss_candidate`, call `db.refresh(candidate, with_for_update=True)` (row lock) **before** the status check.
- [ ] **Step 4: Run the tests and confirm they pass,** then run the full backend suite: `powershell -ExecutionPolicy Bypass -File scripts\check.ps1`. Expected: all green.
- [ ] **Step 5: Commit.** `fix(research): serialise run starts and shortlists (double-click race)`

### Task 2: Frontend scaffold + server-side backend client

**Files:**
- Create:
  - `frontend/package.json`, `frontend/.npmrc` (`save-exact=true`), `frontend/tsconfig.json`, `frontend/next.config.ts`, `frontend/postcss.config.mjs`, `frontend/eslint.config.mjs`, `frontend/vitest.config.ts`, `frontend/vitest.setup.ts`
  - `frontend/app/layout.tsx`, `frontend/app/globals.css`
  - `frontend/lib/server/config.ts`, `frontend/lib/server/backend.ts`, `frontend/lib/types.ts`
- Modify:
  - `.env.example` (add `DROPGENIUS_API_URL=http://127.0.0.1:8000`)
  - `.gitignore` (add `.next/`, `frontend/next-env.d.ts`)
  - `scripts/check.ps1` (add a frontend step: lint, typecheck, test)
  - `.github/workflows/ci.yml` (add a frontend job on Node 24 with `npm ci`)
- Test: `frontend/lib/server/backend.test.ts`

**Interfaces:**
- Produces:
  - `backendUrl(): string`: validated `DROPGENIUS_API_URL`. Throws `Error("DROPGENIUS_API_URL must be an http(s) URL")` when it isn't one.
  - `callBackend(path: string, init: { method: "GET" | "POST"; token?: string; body?: unknown; search?: string }): Promise<BackendResult>`, with `type BackendResult = { status: number; data: unknown }`.
    - Timeout: 15 s, via `AbortSignal.timeout`.
    - Sends `Authorization: Bearer <token>` when a token is given.
    - Network error or timeout → `{ status: 503, data: { detail: "Can't reach the DropGenius server. Is it running?" } }`.
    - A non-JSON body → `{ status, data: { detail: "Unexpected response from the server" } }`.
  - `lib/types.ts` mirrors the backend schemas: `User`, `Role`, `Run`, `RunStatus`, `Candidate`, `CandidateDetail`, `Evidence`, `ConnectorHealth`, `Product`. Field names match exactly, in snake_case.
- `package.json` scripts:
  - `dev`: `next dev -H 127.0.0.1 -p 3000`
  - `build`: `next build`
  - `start`: `next start -H 127.0.0.1 -p 3000`
  - `lint`: `eslint .`
  - `typecheck`: `tsc --noEmit`
  - `test`: `vitest run`

- [ ] **Step 1: Write the failing tests** in `backend.test.ts`, with `vi.stubGlobal("fetch", ...)`:
  - `sends bearer token and JSON body to DROPGENIUS_API_URL + /api/v1 + path`
  - `maps a network error to 503 with the can't-reach message`
  - `maps a non-JSON body to "Unexpected response from the server"`
  - `rejects a non-http DROPGENIUS_API_URL`
- [ ] **Step 2: Run** `cd frontend; npm test`. Expected: FAIL (module missing).
- [ ] **Step 3: Scaffold.**
  - Write the config files by hand; don't run `create-next-app`, which pulls unpinned versions.
  - Install exactly the pinned versions: `npm install --save-exact ...`.
  - Implement `config.ts` and `backend.ts` (both start with `import "server-only"`; it is built into Next.js, so there's no extra dependency).
  - `app/layout.tsx`: `<html lang="en">`, Tailwind import, title "DropGenius".
- [ ] **Step 4: Run** `npm test; npm run lint; npm run typecheck; npm run build`. Expected: all pass.
- [ ] **Step 5: Commit.** `feat(frontend): Next.js scaffold and server-side backend client`

### Task 3: Login, logout, session

**Files:**
- Create:
  - `frontend/lib/server/session.ts`
  - `frontend/app/api/auth/login/route.ts`, `frontend/app/api/auth/logout/route.ts`
  - `frontend/app/login/page.tsx`, `frontend/components/LoginForm.tsx`
  - `frontend/app/(app)/layout.tsx` (protected shell: nav with Research and Products, user email and role, Log out)
- Test: `frontend/app/api/auth/auth.test.ts`, `frontend/components/LoginForm.test.tsx`

**Interfaces:**
- Consumes: `callBackend` (Task 2).
- Produces:
  - `SESSION_COOKIE = "dg_session"`.
  - `getSessionToken(): Promise<string | null>` (reads `cookies()`).
  - `getCurrentUser(): Promise<User | null>`: GET `auth/me` with the token. Returns null on 401 and throws on other errors.
  - `requireUser(): Promise<User>`: redirects to `/login` when null. Used by `(app)/layout.tsx`.
  - `POST /api/auth/login` takes `{email, password}`:
    - On success: 200 `{ user }` plus a `Set-Cookie` for the token. The body never contains the token.
    - On failure: the backend's status and `detail` are passed through (401, 422, 429, 503).
  - `POST /api/auth/logout`: calls the backend logout (ignoring its errors), deletes the cookie, returns 204.

- [ ] **Step 1: Write the failing tests.**
  - `login sets an httpOnly strict cookie and never returns the token`: assert `set-cookie` contains `dg_session=`, `HttpOnly`, `SameSite=strict`, `Path=/`, and the response text does not contain the fake token.
  - `login passes through 401 and 429 details`.
  - `logout clears the cookie even when the backend is down`.
  - `LoginForm` tests:
    - disables the button while submitting;
    - shows "Invalid email or password" on 401;
    - shows "Too many login attempts. Try again later." on 429;
    - on success, calls `router.replace("/research")`;
    - with `?expired=1`, shows "Your session ended. Please log in again.".
- [ ] **Step 2: Run** `npm test`. Expected: FAIL.
- [ ] **Step 3: Implement.** Use `cookies()` from `next/headers` (async in Next 16). Route handlers return `NextResponse.json`. The login form uses `type="email"`, `autoComplete="username"` / `"current-password"`, and labels on every field.
- [ ] **Step 4: Run** all frontend checks. Expected: pass.
- [ ] **Step 5: Commit.** `feat(frontend): cookie-based login and logout`

### Task 4: Allow-listed backend proxy

**Files:**
- Create: `frontend/app/api/backend/[...path]/route.ts`, `frontend/lib/server/allowlist.ts`, `frontend/lib/api.ts` (browser-side client)
- Test: `frontend/lib/server/allowlist.test.ts`, `frontend/app/api/backend/proxy.test.ts`, `frontend/lib/api.test.ts`

**Interfaces:**
- Consumes: `callBackend`, `getSessionToken`.
- Produces:
  - `isAllowed(method: "GET" | "POST", path: string): boolean`. `ID` = a lowercase UUID regex. Exact allowlist:
    - GET: `auth/me`, `research/connectors`, `research/runs`, `research/runs/{ID}`, `research/runs/{ID}/candidates`, `research/candidates/{ID}`, `products`
    - POST: `research/runs`, `research/candidates/{ID}/shortlist`, `research/candidates/{ID}/dismiss`
  - Proxy behaviour:
    - Path not allowed → 404 `{detail:"Not found"}`.
    - No cookie → 401.
    - POST whose `Origin` host ≠ request `Host` → 403 `{detail:"Cross-site request refused"}` (CSRF defence on top of SameSite).
    - POST body over 16 KiB → 413.
    - Only the `limit` and `offset` query parameters are forwarded.
    - The backend's status and JSON pass through.
    - A backend 401 also deletes the cookie.
  - Browser client:
    - `apiGet<T>(path: string): Promise<T>` and `apiPost<T>(path: string, body?: unknown): Promise<T>`.
    - On failure they throw `ApiError { status: number; message: string }`, where `message` = the backend's `detail` if it's a string, else "Something went wrong (HTTP <status>)".
    - On 401, they call `window.location.assign("/login?expired=1")` before throwing.

- [ ] **Step 1: Write the failing tests.**
  - allowlist tests: every allowed route passes; these fail: `auth/login`, `users`, `research/runs/../users`, `research/runs/not-a-uuid`, and DELETE.
  - proxy tests:
    - `adds bearer from cookie, never forwards the browser's Cookie or Authorization`;
    - `refuses cross-origin POST with 403`;
    - `clears cookie on backend 401`;
    - `drops unknown query params`.
  - `api.test.ts`: `redirects to /login?expired=1 on 401`, `uses backend detail as message`.
- [ ] **Step 2: Run** `npm test`. Expected: FAIL.
- [ ] **Step 3: Implement.** In Next 16 the route `context.params` is a Promise; await it.
- [ ] **Step 4: Run** all frontend checks. Expected: pass.
- [ ] **Step 5: Commit.** `feat(frontend): allow-listed backend proxy and browser API client`

### Task 5: Research home — runs list, start form, sources

**Files:**
- Create: `frontend/app/(app)/research/page.tsx`, `frontend/app/(app)/page.tsx` (redirects to `/research`), `frontend/components/research/RunsList.tsx`, `frontend/components/research/StartRunForm.tsx`, `frontend/components/research/SourcesPanel.tsx`, `frontend/components/ui/StatusBadge.tsx`, `frontend/components/ui/ErrorPanel.tsx`, `frontend/components/ui/Time.tsx`, `frontend/lib/format.ts`
- Test: `frontend/components/research/research.test.tsx`, `frontend/lib/format.test.ts`

**Interfaces:**
- Consumes: `apiGet`, `apiPost`, `ApiError`, the types, and `requireUser` (the page passes `canRun = role !== "viewer"`).
- Produces:
  - `formatLocal(iso: string): string`, using `Intl.DateTimeFormat(undefined, {dateStyle:"medium", timeStyle:"short"})`.
  - `<Time iso={...} />`: the local text, with `title` = the ISO value.
  - `<StatusBadge status={RunStatus | string} />`, with labels Queued, Running, Completed, Failed (anything else is shown as-is).
  - `<ErrorPanel message onRetry />`.
  - The start form posts `{use_trends, manual_topics, max_candidates}`:
    - geo is left out, so the backend default applies;
    - manual topics are one per line, at most 20, each 2–100 characters (validated client-side with the same limits as the backend);
    - after a 202 it navigates to `/research/runs/{id}`.

- [ ] **Step 1: Write the failing tests** (fetch stubbed):
  - `RunsList shows empty state "No research runs yet." and a list with status words and local times`.
  - `RunsList shows ErrorPanel with the can't-reach message on 503 and refetches on Retry`.
  - `StartRunForm is hidden for viewers`.
  - `StartRunForm sends one request on double click and shows the 409 message "A research run is already in progress."`.
  - `StartRunForm rejects "Enable Google Trends or type at least one topic" when both are empty, without a request`.
  - `SourcesPanel shows each connector's status and detail` (e.g. YouTube "not_configured" → "Not configured").
  - `formatLocal` unit test with a fixed ISO value.
- [ ] **Step 2: Run** `npm test`. Expected: FAIL.
- [ ] **Step 3: Implement.** Load the design skills `emil-design-eng` and `break-ui` before writing UI. Keep it plain and readable, with no animation beyond button and focus states.
- [ ] **Step 4: Run** all frontend checks. Expected: pass.
- [ ] **Step 5: Commit.** `feat(frontend): research home with runs, start form and sources`

### Task 6: Run detail with polling and candidates

**Files:**
- Create: `frontend/app/(app)/research/runs/[id]/page.tsx`, `frontend/components/research/RunDetail.tsx`, `frontend/components/research/CandidatesTable.tsx`, `frontend/lib/usePolling.ts`
- Test: `frontend/components/research/run-detail.test.tsx`, `frontend/lib/usePolling.test.ts`

**Interfaces:**
- Consumes: `apiGet`, `StatusBadge`, `Time`, `ErrorPanel`.
- Produces:
  - `usePolling<T>(load: () => Promise<T>, opts: { intervalMs: number; stopWhen: (v: T) => boolean }): { data: T | undefined; error: ApiError | undefined; retry: () => void }`.
    - It waits for each response before scheduling the next call (no overlapping calls).
    - It stops on unmount, when `stopWhen` is true, and on error until `retry` is called.
  - The run page polls `research/runs/{id}` every 3000 ms while the status is `queued`/`running`. It loads `research/runs/{id}/candidates` once the status is `completed`.
  - It shows:
    - the connector statuses (each as a word);
    - the run warnings as a list;
    - the `error` for failed runs;
    - `trace_id` as text;
    - the started and finished times;
    - the notice "A trend is not proof of sales."
  - Candidates table:
    - sorted as the backend returns them;
    - columns: name (links to `/research/candidates/{id}`), score with a breakdown tooltip/list, confidence, origin, evidence count, status.
    - Empty: "No product candidates found in this run."

- [ ] **Step 1: Write the failing tests** (fake timers):
  - `polls while running and stops when completed`: 3 calls, then none after a further 10 s.
  - `stops polling on unmount`.
  - `shows the error text for a failed run`.
  - `renders candidates with score breakdown and the empty message`.
- [ ] **Step 2: Run** `npm test`. Expected: FAIL.
- [ ] **Step 3: Implement.** The page awaits `params` (a Promise in Next 16) and passes `id` to `RunDetail`.
- [ ] **Step 4: Run** all frontend checks. Expected: pass.
- [ ] **Step 5: Commit.** `feat(frontend): run detail with polling and candidates`

### Task 7: Candidate detail — evidence, shortlist, dismiss

**Files:**
- Create: `frontend/app/(app)/research/candidates/[id]/page.tsx`, `frontend/components/research/CandidateDetail.tsx`, `frontend/components/research/EvidenceList.tsx`, `frontend/components/ui/ConfirmDialog.tsx`, `frontend/components/ui/ExternalLink.tsx`
- Test: `frontend/components/research/candidate.test.tsx`

**Interfaces:**
- Consumes: `apiGet`, `apiPost`, `Time`, `ErrorPanel`; `canAct` from the page (role).
- Produces:
  - `<ExternalLink href>`: an anchor only for `http:`/`https:` URLs, otherwise plain text.
  - `<ConfirmDialog title body confirmLabel onConfirm onCancel busy />`: native `<dialog>`, focus trapped by the browser, Escape cancels.
  - The candidate view shows:
    - the name, score with its breakdown, confidence, warnings, and status;
    - evidence: connector, linked title, snippet, "Published <Time>" or "date unknown", "Retrieved <Time>";
    - if `status === "shortlisted"`, a link to `/products` instead of action buttons.
  - Shortlist confirm text: "Shortlist "<name>"? This creates a product record. Nothing is published or bought."
  - Dismiss confirm text: "Dismiss "<name>"? You can still see it in this run."

- [ ] **Step 1: Write the failing tests:**
  - `renders hostile title/snippet as text and javascript: URL as non-link`: the evidence title is `<img src=x onerror=alert(1)>`, the URL is `javascript:alert(1)`. Assert no `img` element and no anchor with that href.
  - `shows "date unknown" when published_at is null`.
  - `shortlist asks for confirmation, sends one POST on double click, then shows the link to products`.
  - `shows the 409 "Candidate is already shortlisted." message`.
  - `hides actions for viewers`.
- [ ] **Step 2: Run** `npm test`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** all frontend checks. Expected: pass.
- [ ] **Step 5: Commit.** `feat(frontend): candidate evidence with shortlist and dismiss`

### Task 8: Products page, docs, live verification

**Files:**
- Create: `frontend/app/(app)/products/page.tsx`, `frontend/components/products/ProductsList.tsx`, `docs/phase-reports/phase-3b.md`
- Modify: `README.md` (new §"Dashboard": install, start both servers, log in, run research, shortlist; PowerShell commands; port 8000/8010 note; NODE_OPTIONS note), `docs/architecture.md` (decisions: the backend-for-frontend pattern with an httpOnly cookie, the proxy allowlist, pinned versions), `docs/threat-model.md` (T25: token theft through XSS, mitigated by the httpOnly cookie, text-only rendering, and the allowlist; T26: CSRF, mitigated by SameSite=Strict plus the Origin check), `memory.md`
- Test: `frontend/components/products/products.test.tsx`

**Interfaces:**
- Consumes: `apiGet`, `Time`, `ErrorPanel`.
- Produces: the products list (name, status, created time). Empty: "No products yet. Shortlist a research candidate to add one."

- [ ] **Step 1: Write the failing test:** `ProductsList shows products and the empty message`.
- [ ] **Step 2: Run** and confirm it fails. Then implement and run all frontend checks.
- [ ] **Step 3: Live verification** (backend on 8010 if 8000 is taken; Ollama and SearXNG up):
  - Run `npm run build` and `npm run start`.
  - Script the flow with `Invoke-WebRequest` and a `WebSession`:
    1. login → cookie is set, no token in the body;
    2. `/api/backend/auth/me` → 200;
    3. start a manual-topics run, then poll until completed;
    4. candidates → candidate detail → shortlist → products shows it;
    5. logout → `/api/backend/auth/me` → 401.
  - Then open `http://127.0.0.1:3000` in a browser for a visual check.
  - Record the results in the phase report.
- [ ] **Step 4: Full checks:** backend `scripts\check.ps1`, plus frontend lint, typecheck, test, and build. Expected: all green.
- [ ] **Step 5: Commit.** `docs: Phase 3b dashboard report, README, architecture, threat model`
