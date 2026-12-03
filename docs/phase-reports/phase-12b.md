# Phase 12b Report — DropShop gets the same look

**Request:** the owner asked, on 2026-12-03, to "continue with same look": give DropShop's website the dashboard's Phase 12 design.

**Scope:** `shop/web`, meaning the storefront and the shop admin.
- **Not changed:** DropShop's API, the cart, checkout, test payments, admin actions and security headers.
- **No new runtime packages.**

**Plan and design:**
- Plan: `docs/superpowers/plans/2026-12-03-shop-ui.md` (4 tasks).
- Design: the Phase 12 spec (`docs/superpowers/specs/2026-12-03-apple-ui-design.md`).

## What was implemented

1. **Tokens, dark mode and shared styles.**
   - `shop/web/app/globals.css` and `lib/ui.ts` are copies of the dashboard's files, with the review fixes already in: `outline-hidden` focus that survives Windows contrast themes, and the contrast guard.
   - The root layout gets the light and dark browser-bar colour and the system font.
   - `next.config.ts` moves the dev-only badge to the bottom right.
   - New guard tests: no raw Tailwind colours, and no secondary text on the fill colour.
2. **Storefront.**
   - **Header:** a sticky translucent header holding "DropShop" and the cart link.
   - **Footer:** the test-mode footer ("payments are in test mode and no money moves") stays on every page, and a test pins it.
   - **Product tiles:** rounded cards with a focus ring and a soft hover border. Names wrap; prices use primary text.
   - **Image placeholder:** a soft grey "No image" box in both themes.
   - **Product page:** a large price. Its description and the order page's delivery address use primary text.
   - **Dialogs and errors:** they match the dashboard.
3. **Shop admin.**
   - **New `components/admin/AdminNav.tsx`:** a translucent sidebar on a computer and scrollable tabs on a phone, with your email. The items are Products, Orders, API keys and View shop.
   - **Current page:** detail and "new" pages mark their section. "View shop" is never marked, because it leaves the admin.
   - **Login:** the login page is a centred card.
   - **Links and pills:** back links and Log out use the shared link style. Order cards and status filters have focus rings.
   - **New API key notice:** it gets its own warning card. Before, a white card class and a warning tint fought each other.
4. **Screenshot tool.**
   - `scripts/ui-screenshots.py --target shop` takes 34 pictures: shop, cart, a shop product, admin login, products, the long-name product, orders and API keys, in light and dark, desktop and phone, plus keyboard focus.
   - The dashboard stays the default target.
   - The shop test product is a draft with SKU `UICHECK-LONG` and is reused across runs.

## Decisions (and why)

| Decision | Why |
|---|---|
| Copy the tokens and `lib/ui.ts` into `shop/web` instead of sharing a package | Two separate apps. A shared package needs workspace tooling for about 150 lines. The README says to keep the copies in step |
| Placeholder text uses `text-label`, not the planned `text-label-2` | The planned pair is the one the contrast guard forbids (4.15:1) |
| Shopper-facing prices, descriptions and the delivery address use primary text | The Phase 12 review noted secondary grey on primary content. Applied here from the start |
| New-key notice has its own card | `CARD` (white) plus a warning tint is a conflict whose winner depends on stylesheet order. It already existed before this phase |

## Screenshot review

All key pages were checked in light and dark, desktop and phone.

**Found and confirmed fine:**
- no unreadable text;
- the dark-mode placeholder is grey, not white;
- the 120-character name wraps in the admin title, and the input scrolls inside itself;
- order cards and filters fit at 375 px;
- the focus ring is visible on product tiles;
- the API-keys page shows only key prefixes.

**Two things to know:**
- **The admin products table on a phone:** it scrolls sideways inside its own box. This is unchanged from before and by design (at least 36rem wide), so the screenshot cuts off the right-hand columns.
- **The "N" badge:** it is the Next.js dev indicator, absent from real builds.

**Nothing needed fixing.**

## Tests and gates (`shop/web`)

| Gate | Result |
|---|---|
| `npm run lint` | pass |
| `npm run typecheck` | pass |
| `npm test` | **90 passed** (13 files). Was 56. 34 new: shared styles 16, palette/contrast/tokens guard 3, next config 2, store layout 3, AdminNav 10 |
| `npm run build` | pass. Only warning: the stray `package-lock.json` in your user folder |
| `ruff` on `scripts/ui-screenshots.py`, plus a one-off helper check | pass |
| Dashboard, backend, DropShop API | not changed |

## How to use it

Start DropShop as usual (`scripts\start-dropshop.ps1`, README §12). It follows your system's light or dark setting. Screenshots: README §17c.

## Known limitations

- Each website has its own copy of the style files. A change to one should be copied to the other.
- Each screenshot run adds one `ui-shot-…` shop admin to the dev database. The `UICHECK-LONG` draft can be deleted from the shop admin if you like, and the next run makes it again.
- The deferred minors from Phase 12 apply here too, because the files are copies: the palette guard misses other colour families, and the primary-button hover is about 4:1 while hovered.

## Security and cost

- **Nothing new reaches shoppers:** the test product is a draft, and the test-mode notice is pinned by a test.
- **Passwords:** the screenshot tool's password is random and lives in memory only.
- **Unchanged:** the security headers, now pinned by a test.
- **Cost:** none.
