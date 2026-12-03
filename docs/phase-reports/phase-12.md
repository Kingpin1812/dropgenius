# Phase 12 Report — Apple-style look and feel (dashboard)

**Goal.** Restyle the DropGenius dashboard (`frontend/`) in an Apple-like way, with dark mode and accessibility, after all functional phases were done.

**Scope.** The dashboard only. DropShop's shop website is unchanged and could follow later.

**Rules kept.**
- No new runtime packages.
- No behaviour changes: same pages, approvals and safety rules.
- Every existing test still passes.

**Design and plan.**
- Design: `docs/superpowers/specs/2026-12-03-apple-ui-design.md`.
- Plan: `docs/superpowers/plans/2026-12-03-apple-ui.md`, 8 tasks.

## What was implemented

**1. Design tokens and dark mode** (`app/globals.css`, `app/layout.tsx`)
- **Colour tokens**, each with a light and a dark value: `bg`, `surface`, `surface-2`, `fill`, `label`, `label-2`, `separator`, `accent`, `accent-fill`, `accent-tint`, and `success`/`warning`/`danger` with tints.
- **Dark mode** follows the operating system (`prefers-color-scheme`). There is no switch inside the app.
- **Type:** the system font stack and a type scale: `text-title1`, `title2`, `headline`, `body`, `callout`, `footnote`, `caption`.
- **Materials:** a `.material` class for translucent surfaces. It becomes solid when "reduce transparency" is on.
- **Motion:** dialogs fade and scale in with `@starting-style`. There is no motion under "reduce motion".
- **Contrast:** "increase contrast" makes separators darker.
- **Browser bar:** `theme-color` for light and dark.

**2. Shared controls** (`lib/ui.ts`, `components/ui/*`, `GateBadge`)
- **Buttons:** primary, secondary and danger. Each has a press effect (`scale 0.97`, 120 ms, off under reduce motion) and a visible focus ring.
- **Fields and cards:** inputs, cards, `LINK`, `PAGE_TITLE`, `SECTION_TITLE`, `MUTED`.
- **Restyled components:** `StatusBadge`, `ErrorPanel`, `ExternalLink` and `ConfirmDialog` use the tokens.

**3. App shell** (`components/AppNav.tsx`)
- **Computer:** a translucent sidebar with 7 sections.
- **Phone:** a sticky tab bar you can swipe sideways.
- **Current page:** a section stays highlighted on its detail pages (`/products/<id>`). It is not highlighted on look-alike paths such as `/products-archive`.
- **Other screens:** login, error and "backend down" screens use the same cards and buttons.

**4–7. Every page restyled:** research, products, listings, validation, workflows and approvals, marketing, suppliers, analytics, and evaluations.
- A scratch script did the mechanical class swaps. Each folder's diff was then reviewed by hand.
- A guard test (`lib/palette-guard.test.ts`) now covers all of `app/` and `components/`. It fails on any raw Tailwind palette colour, so dark mode can't be broken by accident.

**8. Visual check and polish**
- `scripts/ui-screenshots.py` (new dev tool, see README §17c) takes 38 screenshots: 9 pages, light and dark, 1280×800 and 375×812, plus keyboard focus.
- It uses a temporary admin and a product with a 120-character unbroken name.
- `next.config.ts`: Next's dev-only indicator moved to the bottom right. By default it covered the sidebar's "Log out" link.

## Decisions (and why)

| Decision | Why |
|---|---|
| Semantic tokens, not a component library | No new runtime packages. One place to change colours. Dark mode comes almost free |
| Dark mode follows the OS, no toggle | Apple's own behaviour. No stored preference, no flash of the wrong theme |
| Neutral status pills are `bg-fill text-label` | The grey-on-grey version failed AA contrast |
| Dialog backdrops `rgb(0 0 0 / 0.4)`, same as ConfirmDialog | The mechanical swap had turned 4 dialog backdrops into the accent colour. Fixed by hand and in the script |
| `global-error.tsx` keeps inline styles | It renders when the root layout (and its CSS) failed. It now uses the system font and `color-scheme: light dark` |
| Kept `text-sm`/`text-xs` sizes in dense tables. Only headings moved to the type scale | Smaller, safer diff. Tables stay compact |
| A slow existing test got 15 s (same assertions) | It took 4.6 s alone and timed out at 5 s in full parallel runs |

## Before and after

- **Before:** a top bar of plain links, stone-grey Tailwind colours, light mode only, sharp corners, no press feedback, focus rings on some controls only.
- **After:**
  - a sidebar or phone tabs;
  - calm system colours in light and dark;
  - 14 px card corners and 10 px input corners;
  - press feedback;
  - a focus ring on every control;
  - long product names wrap inside cards on a phone.

**Screenshot review**
- Pages checked:
  - login;
  - research;
  - products;
  - a product detail page;
  - suppliers, pricing and approvals;
  - analytics and evaluations.
- Each page was checked in light and dark, at desktop and phone sizes. Two full runs.
- Found:
  - the dev indicator over "Log out" (fixed);
  - nothing else. No unreadable text, no overflow at 375 px, no light surfaces left in dark mode, and the focus ring is visible.
- Two effects are only in the screenshots, not in the browser:
  - a full-page capture draws the fixed sidebar only 800 px tall;
  - the dev indicator does not exist in production builds.

## Tests and gates (`frontend`)

| Gate | Result |
|---|---|
| `npm run lint` | pass |
| `npm run typecheck` | pass |
| `npm test` | **274 passed** (30 files). Was 254 on main. 20 new: palette and tokens guard 2, shared control styles (`lib/ui`) 10, AppNav 6, next config 2 |
| `npm run build` | pass. Only warning: a stray `package-lock.json` in your user folder, outside this repo |
| `ruff` on `scripts/ui-screenshots.py` | pass |
| Backend, DropShop | not changed in this phase |

**Flaky timing.** Twice a full run had 5 s timeouts in files that the change did not touch: once right after edits (a cold cache), and once while other apps were busy. Warm runs of the same tests on this branch take about the same time as on main (250–650 ms). Re-runs passed 272/272. No global timeout was raised.

## How to use it

Nothing to install for the app itself. Start the dashboard as usual (README §3). It follows your system's light or dark setting. The screenshot tool is optional (README §17c).

## Known limitations

- DropShop's shop website still has its old look.
- There is no in-app light/dark switch, by design.
- The screenshot tool needs Microsoft Edge, Docker's Postgres, and free ports 3000 and 8010.
- It leaves one `ui-shot-…` user and one `UiCheck…` product per run in your dev database. Delete them from the products page or leave them; they are clearly named.
- The translucent sidebar's blur costs a little GPU on very old PCs. "Reduce transparency" turns it off.

## Security and cost

- **Packages:** no new runtime dependencies. Playwright is a dev tool in the git-ignored `.tools-venv`.
- **Secrets:** the screenshot tool's password is random, lives only in memory, and is never printed or written. Nothing leaves the PC.
- **Unchanged:** the security headers (`nosniff`, `DENY` framing, `no-referrer`), now pinned by a test.
- **Cost:** none.
