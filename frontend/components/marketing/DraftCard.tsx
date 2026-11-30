"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";

import { ApiError, apiGet, apiPost } from "@/lib/api";
import type { MarketingChannel, MarketingDraft } from "@/lib/types";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, CARD, INPUT } from "@/lib/ui";

export const CHANNEL_LABEL: Record<MarketingChannel, string> = {
  product_copy: "Product copy",
  social: "Social post",
  email: "Email",
  ad: "Ad",
};

const FIELDS: Record<MarketingChannel, { key: string; label: string; long?: boolean; max: number }[]> = {
  product_copy: [
    { key: "headline", label: "Headline", max: 80 },
    { key: "body", label: "Body", long: true, max: 1200 },
  ],
  social: [
    { key: "caption", label: "Caption", long: true, max: 500 },
    { key: "hashtags", label: "Hashtags", max: 300 },
  ],
  email: [
    { key: "subject", label: "Subject", max: 90 },
    { key: "body", label: "Body", long: true, max: 2000 },
  ],
  ad: [
    { key: "headline", label: "Headline", max: 40 },
    { key: "primary_text", label: "Primary text", long: true, max: 125 },
  ],
};

const STATUS: Record<MarketingDraft["status"], string> = {
  draft: "Draft",
  approved: "Approved",
  rejected: "Rejected",
};

function show(value: string | string[] | undefined): string {
  return Array.isArray(value) ? value.join(" ") : (value ?? "");
}

function ReviewDialog({
  decision,
  onConfirm,
  onCancel,
}: {
  decision: "approve" | "reject";
  onConfirm: (reason: string) => Promise<void>;
  onCancel: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (ref.current && !ref.current.open) ref.current.showModal();
  }, []);
  const trimmed = reason.trim();
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onCancel();
      }}
      className="m-auto w-[min(28rem,calc(100vw-2rem))] rounded-lg bg-white p-6 shadow-xl backdrop:bg-stone-950/40"
    >
      <h3 id={titleId} className="text-lg font-semibold">
        {decision === "approve" ? "Approve this version for use?" : "Reject this version?"}
      </h3>
      <p className="mt-2 text-sm text-stone-700">Nothing is posted: this only records your review.</p>
      <label className="mt-4 flex flex-col gap-1 text-sm font-medium">
        Reason (kept in the audit log)
        <textarea value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} rows={3} className={`${INPUT} font-normal`} />
      </label>
      <div className="mt-6 flex justify-end gap-3">
        <button type="button" className={BUTTON_SECONDARY} disabled={busy} onClick={onCancel}>Cancel</button>
        <button
          type="button"
          className={BUTTON_PRIMARY}
          disabled={busy || trimmed.length < 5}
          onClick={async () => {
            setBusy(true);
            await onConfirm(trimmed);
            setBusy(false);
          }}
        >
          Confirm
        </button>
      </div>
    </dialog>
  );
}

/** One channel's latest version: content, the rule findings, edit (a new version), history,
 * and an admin review. */
export function DraftCard({
  draft,
  canAct,
  isAdmin,
  onChanged,
}: {
  draft: MarketingDraft;
  canAct: boolean;
  isAdmin: boolean;
  onChanged: () => void;
}) {
  const headingId = useId();
  const [editing, setEditing] = useState(false);
  const [reviewing, setReviewing] = useState<"approve" | "reject" | null>(null);
  const [history, setHistory] = useState<MarketingDraft[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const fields = FIELDS[draft.channel];

  async function guarded(call: () => Promise<unknown>, after?: () => void) {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      await call();
      after?.();
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  function onSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const content: Record<string, string | string[]> = {};
    for (const f of fields) {
      const value = String(form.get(f.key) ?? "").trim();
      content[f.key] = f.key === "hashtags" ? value.split(/\s+/).filter(Boolean) : value;
    }
    void guarded(
      () => apiPost(`products/${draft.product_id}/marketing/drafts`, { channel: draft.channel, content, key_facts: draft.key_facts }),
      () => setEditing(false),
    );
  }

  const blocks = draft.findings.filter((f) => f.severity === "block");
  const warns = draft.findings.filter((f) => f.severity === "warn");

  return (
    <article aria-labelledby={headingId} className={`${CARD} flex flex-col gap-3`}>
      <header className="flex flex-wrap items-center gap-3">
        <h3 id={headingId} className="font-semibold">{CHANNEL_LABEL[draft.channel]}</h3>
        <span className="rounded bg-stone-100 px-2 py-0.5 text-xs">{STATUS[draft.status]}</span>
        <span className="text-xs text-stone-500">
          Version {draft.version} · {draft.source === "ai" ? `AI-written${draft.model ? ` (${draft.model})` : ""}` : "Typed"}
        </span>
      </header>
      {error && <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
      {!editing &&
        fields.map((f) => (
          <div key={f.key} className="text-sm">
            <p className="text-xs text-stone-500">{f.label}</p>
            <p className="whitespace-pre-line [overflow-wrap:anywhere]">{show(draft.content[f.key])}</p>
          </div>
        ))}
      {editing && (
        <form onSubmit={onSave} className="flex flex-col gap-3">
          {fields.map((f) => (
            <label key={f.key} className="flex flex-col gap-1 text-sm font-medium">
              {f.label}
              {f.long ? (
                <textarea name={f.key} defaultValue={show(draft.content[f.key])} maxLength={f.max} rows={3} className={`${INPUT} font-normal`} />
              ) : (
                <input name={f.key} defaultValue={show(draft.content[f.key])} maxLength={f.max} className={`${INPUT} font-normal`} />
              )}
            </label>
          ))}
          <div className="flex gap-3">
            <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>Save as new version</button>
            <button type="button" className={BUTTON_SECONDARY} onClick={() => setEditing(false)}>Cancel</button>
          </div>
        </form>
      )}
      {blocks.length > 0 && (
        <ul className="list-disc pl-5 text-sm text-red-800">
          {blocks.map((f, i) => (
            <li key={`b${i}`}>Must fix: {f.message} — “{f.excerpt}”</li>
          ))}
        </ul>
      )}
      {warns.length > 0 && (
        <ul className="list-disc pl-5 text-sm text-amber-900">
          {warns.map((f, i) => (
            <li key={`w${i}`}>Check: {f.message} — “{f.excerpt}”</li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap gap-3">
        {canAct && !editing && (
          <button type="button" className={BUTTON_SECONDARY} onClick={() => setEditing(true)}>Edit</button>
        )}
        <button
          type="button"
          className={BUTTON_SECONDARY}
          onClick={async () => {
            if (history) return setHistory(null);
            try {
              setHistory(await apiGet<MarketingDraft[]>(`products/${draft.product_id}/marketing/${draft.channel}/history`));
            } catch (err) {
              setError(err instanceof ApiError ? err.message : "Something went wrong");
            }
          }}
        >
          History
        </button>
        {isAdmin && draft.status === "draft" && (
          <>
            <button type="button" className={BUTTON_PRIMARY} disabled={draft.blocked || busy} onClick={() => setReviewing("approve")}>
              Approve
            </button>
            <button type="button" className={BUTTON_SECONDARY} disabled={busy} onClick={() => setReviewing("reject")}>
              Reject
            </button>
          </>
        )}
      </div>
      {isAdmin && draft.status === "draft" && draft.blocked && (
        <p className="text-sm text-stone-600">Fix the blocked findings first.</p>
      )}
      {history && (
        <ul className="text-sm text-stone-700">
          {history.map((h) => (
            <li key={h.id}>v{h.version} · {STATUS[h.status]}</li>
          ))}
        </ul>
      )}
      {reviewing && (
        <ReviewDialog
          decision={reviewing}
          onCancel={() => setReviewing(null)}
          onConfirm={(reason) =>
            guarded(
              () => apiPost(`marketing/drafts/${draft.id}/review`, { decision: reviewing, reason }),
              () => setReviewing(null),
            )
          }
        />
      )}
    </article>
  );
}
