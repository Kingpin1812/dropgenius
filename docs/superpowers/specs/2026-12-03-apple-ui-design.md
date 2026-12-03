# Apple-style dashboard redesign: design

**Owner's request (2026-11-23):** "use skill i download to create best apple app style ui after finishing all phase".
All phases 0–11 are done (2026-12-02).
**Scope decided 2026-12-03:** the DropGenius dashboard (`frontend/`) only. The owner answered "resume" to the scope
question, so the stated default applies; DropShop (`shop/web/`) can follow as a separate step.

## Intent

The operator spends their working day in this dashboard. It should feel like a calm, polished Apple app:
- system typography with a clear hierarchy;
- quiet colours, with colour used only for meaning (status, the main action, links);
- depth from translucent materials, not heavy borders;
- immediate press feedback, and short, purposeful motion;
- automatic dark mode;
- comfortable on a phone.

Function, safety and every existing test stay exactly as they are.

## Goals

- **One set of design tokens** (colours, type scale, radii, shadows) in `app/globals.css`, with light and dark values that follow the system setting.
- **Every page uses the tokens.** No raw Tailwind palette colours remain in `app/` or `components/` (enforced by a test).
- **App shell:**
  - a translucent sidebar on desktop and a translucent top bar with scrollable tabs on phones;
  - the current section is highlighted (`aria-current="page"`);
  - the user and log out sit at the bottom of the sidebar.
- **Accessibility:**
  - text contrast meets WCAG AA in both themes;
  - visible focus rings;
  - `prefers-reduced-motion`, `prefers-reduced-transparency` and `prefers-contrast` are respected.
- **Motion** in CSS only:
  - press scale 0.97 at 100–150 ms;
  - dialogs "materialize" (opacity + scale 0.96 → 1, about 200 ms ease-out) with a fading backdrop;
  - no page transitions, and no motion on lists that update often.

## Non-goals

- No new runtime dependencies: no UI kit, no animation library, no web fonts (the system font is Apple's own on Apple devices, and it keeps privacy).
- No behaviour, data or API changes. No new pages.
- No DropShop restyle in this step.

## Anti-goals (a failure even if it "works")

- A test weakened or deleted to make the restyle pass.
- Text rendered as HTML, or any loosening of the BFF, cookies or allowlist.
- Low-contrast grey text that is hard to read, especially in dark mode.
- Decorative animation that slows down repeated daily work.

## Approaches considered

1. **Semantic tokens + restyle every component (chosen).** Tailwind v4 `@theme` tokens backed by CSS variables that switch for dark mode. The shared classes in `lib/ui.ts` and `components/ui/` are redone, then each feature folder is migrated from `stone-*`, `red-*` and similar classes to semantic ones (`bg-surface`, `text-label-2`, `border-separator`, `text-danger`…). Consistent, themeable, no dependencies, and reviewable folder by folder.
2. **Token-only reskin** (remap the existing palette colours globally). Cheap, but dark mode can't be done well when components hard-code `bg-white`, and the result would be "grey Tailwind, re-tinted" rather than Apple-like.
3. **Adopt a component library** (Radix/shadcn plus Motion). It adds dependencies and a larger rewrite for no gain. The dashboard has no gestures that need springs, and native `<dialog>` already gives focus trapping.

## Design decisions (the builder's reference)

- **Colours:** the token values are in the plan. They are Apple system greys, with blue `#0071e3` as the accent. In dark mode the accent text is `#2997ff`, while the button fill stays `#0071e3`, so white text stays at AA contrast.
- **Type:** the system font stack, with a scale of `title1`, `title2`, `headline`, `body`, `callout`, `footnote` and `caption`. Tracking is negative on large sizes and slightly positive on the smallest.
- **Shapes:**
  - cards are 14 px radius with a hairline and a soft shadow;
  - controls are 10 px radius;
  - status badges are tinted pills.
- **Sidebar:** 15 rem wide, `surface` at 72 % with a 20 px blur. It becomes solid with reduced transparency.

## Left to the builder

- Spacing details per component.
- Whether a row hover tint helps a given table.
- The exact wording of section labels in the sidebar (keep the existing names).
