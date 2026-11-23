"use client";

import { UNREACHABLE } from "@/lib/detail";

/** Shown when a page could not load (in practice: the backend did not answer).
 * Production hides server error details, so the message is fixed text. */
export default function AppError({ retry }: { error: unknown; retry: () => void }) {
  return (
    <div role="alert" className="mx-auto mt-16 max-w-md rounded-lg bg-white p-6 text-center shadow-sm">
      <p className="font-medium">{UNREACHABLE}</p>
      <p className="mt-1 text-sm text-stone-600">Start the backend, then try again.</p>
      <button
        type="button"
        onClick={retry}
        className="mt-4 rounded-md bg-stone-900 px-4 py-2 text-sm font-medium text-white hover:bg-stone-700"
      >
        Retry
      </button>
    </div>
  );
}
