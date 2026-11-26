// Shared class names. Buttons get press feedback (scale 0.97, 150 ms ease-out) and no
// other motion: this dashboard is used many times a day. Reduced-motion users get none.
const PRESS =
  "transition-[transform,background-color,color] duration-150 ease-out active:scale-[0.97] motion-reduce:transition-none motion-reduce:active:scale-100 disabled:cursor-not-allowed disabled:opacity-60";

export const BUTTON_PRIMARY = `rounded-md bg-stone-900 px-4 py-2 text-sm font-medium text-white [@media(hover:hover)]:hover:bg-stone-700 ${PRESS}`;

export const BUTTON_SECONDARY = `rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-800 [@media(hover:hover)]:hover:bg-stone-100 ${PRESS}`;

export const BUTTON_DANGER = `rounded-md border border-red-200 bg-white px-4 py-2 text-sm font-medium text-red-700 [@media(hover:hover)]:hover:bg-red-50 ${PRESS}`;

export const CARD = "rounded-lg border border-stone-200 bg-white p-4";

export const INPUT =
  "rounded-md border border-stone-300 bg-white px-3 py-2 text-base outline-none focus-visible:ring-2 focus-visible:ring-stone-900";
