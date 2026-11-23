"use client";

import { useRouter } from "next/navigation";

import { BUTTON_PRIMARY } from "@/lib/ui";

/** Full-page notice when the backend cannot be reached. Retry re-runs the server
 * render (layout and page) without a full browser reload. */
export function BackendDown({ message }: { message: string }) {
  const router = useRouter();
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4">
      <div role="alert" className="rounded-lg bg-white p-6 text-center shadow-sm">
        <p className="font-medium">{message}</p>
        <p className="mt-1 text-sm text-stone-600">Start the backend, then try again.</p>
        <button type="button" onClick={() => router.refresh()} className={`${BUTTON_PRIMARY} mt-4`}>
          Retry
        </button>
      </div>
    </main>
  );
}
