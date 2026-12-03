// Shared class names (Phase 12b: the same Apple-style tokens and values as the DropGenius
// dashboard's frontend/lib/ui.ts; keep the two in step). Buttons press in (scale 0.97, 120 ms
// ease-out) and do nothing else. Reduced-motion users get no scale. Every control shows a
// focus ring for keyboards.
// `outline-hidden` (not `outline-none`): Windows contrast themes drop the box-shadow ring but
// paint this transparent outline, so keyboard focus stays visible there too.
export const FOCUS =
  "outline-hidden focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg";

const PRESS = `transition-[transform,background-color,color,filter] duration-[120ms] ease-out active:scale-[0.97] motion-reduce:transition-none motion-reduce:active:scale-100 disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS}`;

const BUTTON = "rounded-[10px] px-4 py-2 text-callout font-medium";

// White on #0071e3 is 4.6:1 in both themes (the fill does not change in dark mode).
export const BUTTON_PRIMARY = `${BUTTON} bg-accent-fill text-[#fff] [@media(hover:hover)]:hover:brightness-110 ${PRESS}`;

export const BUTTON_SECONDARY = `${BUTTON} bg-fill text-label [@media(hover:hover)]:hover:brightness-95 dark:[@media(hover:hover)]:hover:brightness-125 ${PRESS}`;

export const BUTTON_DANGER = `${BUTTON} bg-danger-tint text-danger [@media(hover:hover)]:hover:brightness-95 dark:[@media(hover:hover)]:hover:brightness-125 ${PRESS}`;

export const CARD = "rounded-[14px] border border-separator/60 bg-surface p-5 shadow-card";

export const INPUT = `rounded-[10px] border border-separator bg-surface px-3 py-2 text-base text-label placeholder:text-label-2 ${FOCUS}`;

export const LINK = `rounded-sm text-accent underline-offset-2 [@media(hover:hover)]:hover:underline ${FOCUS}`;

export const PAGE_TITLE = "text-title1 text-label";

export const SECTION_TITLE = "text-headline text-label";

export const MUTED = "text-footnote text-label-2";
