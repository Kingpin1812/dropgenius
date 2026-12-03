"use client";

import { useState } from "react";

import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import { BUTTON_SECONDARY, CARD } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

type CacheStatus = { enabled: boolean; reachable: boolean; ttl_seconds: Record<string, number> };

function duration(seconds: number | undefined): string {
  if (!seconds) return "—";
  return seconds >= 3600 ? `${Math.round(seconds / 3600)} h` : `${Math.round(seconds / 60)} min`;
}

/** Research answers are cached for a while to spare the sources; admins can clear them so
 * the next run fetches fresh data. Products, prices and offers are never cached. */
export function CachePanel() {
  const { data, error, retry } = useLoad(() => apiGet<CacheStatus>("cache/status"));
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  async function clear() {
    setBusy(true);
    try {
      setFailure(null);
      const result = await apiPost<{ removed: number }>("cache/research/clear");
      setMessage(`Removed ${result.removed} cached ${result.removed === 1 ? "answer" : "answers"}.`);
      retry();
    } catch (err) {
      setMessage(null);
      setFailure(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
      setConfirming(false);
    }
  }

  return (
    <section aria-labelledby="cache-heading" className={`${CARD} flex flex-col gap-2 text-sm`}>
      <h2 id="cache-heading" className="font-semibold">Cached research answers</h2>
      {error && <ErrorPanel message={error.message} onRetry={retry} />}
      {data && !data.enabled && <p className="text-label-2">The cache is turned off.</p>}
      {data && data.enabled && (
        <>
          <p className="text-label-2">
            Kept for a while so repeated runs don&apos;t ask the sources again: Google Trends for{" "}
            {duration(data.ttl_seconds.trends)}, searches for {duration(data.ttl_seconds.searxng)}, YouTube for{" "}
            {duration(data.ttl_seconds.youtube)}. Each item
            still shows when it was fetched.
            {!data.reachable && " The cache is not reachable right now, so every run asks the sources."}
          </p>
          <div>
            <button type="button" className={BUTTON_SECONDARY} disabled={busy} onClick={() => setConfirming(true)}>
              Clear cached results
            </button>
          </div>
        </>
      )}
      {message && <p role="status">{message}</p>}
      {failure && <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-danger">{failure}</p>}
      <ConfirmDialog
        open={confirming}
        title="Clear cached research answers?"
        body="The next research run will fetch fresh data from every source. Products and prices are not affected."
        confirmLabel="Clear"
        busy={busy}
        onConfirm={() => void clear()}
        onCancel={() => setConfirming(false)}
      />
    </section>
  );
}
