"use client";

import { useRouter } from "next/navigation";

import { BUTTON_PRIMARY, CARD } from "@/lib/ui";

/** Full-page notice when the backend cannot be reached. Retry re-runs the server
 * render (layout and page) without a full browser reload. */
export function BackendDown({ message }: { message: string }) {
  const router = useRouter();
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4">
      <div role="alert" className={`${CARD} text-center`}>
        <p className="text-headline text-label">{message}</p>
        <p className="mt-1 text-callout text-label-2">Start the backend, then try again.</p>
        <button type="button" onClick={() => router.refresh()} className={`${BUTTON_PRIMARY} mt-4`}>
          Retry
        </button>
      </div>
    </main>
  );
}
