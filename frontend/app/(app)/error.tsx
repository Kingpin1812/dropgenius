"use client";

import { UNREACHABLE } from "@/lib/detail";
import { BUTTON_PRIMARY, CARD } from "@/lib/ui";

/** Shown when a page could not load (in practice: the backend did not answer).
 * Production hides server error details, so the message is fixed text. */
export default function AppError({ retry }: { error: unknown; retry: () => void }) {
  return (
    <div role="alert" className={`${CARD} mx-auto mt-16 max-w-md text-center`}>
      <p className="text-headline text-label">{UNREACHABLE}</p>
      <p className="mt-1 text-callout text-label-2">Start the backend, then try again.</p>
      <button type="button" onClick={retry} className={`${BUTTON_PRIMARY} mt-4`}>
        Retry
      </button>
    </div>
  );
}
