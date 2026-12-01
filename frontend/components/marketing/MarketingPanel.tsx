"use client";

import { useRef, useState, type FormEvent } from "react";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import type { MarketingChannel, MarketingDraft } from "@/lib/types";
import { BUTTON_PRIMARY, CARD, INPUT } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

import { CHANNEL_LABEL, DraftCard } from "./DraftCard";

const CHANNELS: MarketingChannel[] = ["product_copy", "social", "email", "ad"];

type View = { drafts: Partial<Record<MarketingChannel, MarketingDraft>> };
type Generated = { drafts: Record<string, MarketingDraft>; failed: Record<string, string> };

/** Marketing drafts for one product: written by the local AI or typed, checked by the
 * content rules, reviewed by an admin. Drafts only: nothing is posted anywhere. */
export function MarketingPanel({
  productId,
  canAct,
  isAdmin,
}: {
  productId: string;
  canAct: boolean;
  isAdmin: boolean;
}) {
  const view = useLoad(() => apiGet<View>(`products/${productId}/marketing`));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [failed, setFailed] = useState<Record<string, string>>({});
  const inFlight = useRef(false);

  async function onGenerate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const form = new FormData(event.currentTarget);
    const channels = CHANNELS.filter((c) => form.get(`channel-${c}`) === "on");
    if (channels.length === 0) {
      setError("Choose at least one channel");
      return;
    }
    const keyFacts = String(form.get("key_facts") ?? "")
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean)
      .slice(0, 10);
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      const result = await apiPost<Generated>(`products/${productId}/marketing/generate`, {
        channels,
        tone: String(form.get("tone") ?? "friendly"),
        key_facts: keyFacts,
      });
      setFailed(result.failed);
      view.retry();
    } catch (err) {
      if (err instanceof ApiError && err.status === 504) {
        setError("This is taking longer than usual: the AI may still be writing them. They will appear below; refresh in a minute.");
      } else {
        setError(err instanceof ApiError ? err.message : "Something went wrong");
      }
      view.retry(); // some channels may have been saved
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  const drafts = view.data ? CHANNELS.map((c) => view.data!.drafts[c]).filter(Boolean) as MarketingDraft[] : [];

  return (
    <section className={`${CARD} flex flex-col gap-4`} aria-labelledby="marketing-heading">
      <div>
        <h2 id="marketing-heading" className="text-lg font-semibold">Marketing drafts</h2>
        <p className="text-sm text-stone-600">Drafts only: nothing is posted anywhere.</p>
      </div>
      {error && <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
      {canAct && (
        <form onSubmit={onGenerate} className="flex flex-col gap-3">
          <fieldset className="flex flex-wrap gap-4 text-sm">
            <legend className="mb-1 font-medium">Channels</legend>
            {CHANNELS.map((c) => (
              <label key={c} className="flex items-center gap-2">
                <input type="checkbox" name={`channel-${c}`} defaultChecked />
                {CHANNEL_LABEL[c]}
              </label>
            ))}
          </fieldset>
          <div className="flex flex-wrap gap-4">
            <label className="flex flex-col gap-1 text-sm font-medium">
              Tone
              <select name="tone" defaultValue="friendly" className={INPUT}>
                <option value="friendly">Friendly</option>
                <option value="premium">Premium</option>
                <option value="simple">Simple</option>
              </select>
            </label>
            <label className="flex min-w-[16rem] flex-1 flex-col gap-1 text-sm font-medium">
              Key facts (one per line, optional)
              <textarea name="key_facts" rows={3} maxLength={2200} className={`${INPUT} font-normal`} />
            </label>
          </div>
          <div>
            <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
              {busy ? "Writing… (about 30 seconds per channel)" : "Write drafts with AI"}
            </button>
          </div>
        </form>
      )}
      {Object.entries(failed).map(([channel, message]) => (
        <p key={channel} className="text-sm text-amber-900">
          Could not write: {CHANNEL_LABEL[channel as MarketingChannel] ?? channel}. {message}
        </p>
      ))}
      {view.error && <ErrorPanel message={view.error.message} onRetry={view.retry} />}
      {view.data && drafts.length === 0 && <p className="text-sm text-stone-600">No drafts yet.</p>}
      {drafts.map((d) => (
        <DraftCard key={d.id} draft={d} canAct={canAct} isAdmin={isAdmin} onChanged={view.retry} />
      ))}
    </section>
  );
}
