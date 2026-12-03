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

function KeyFacts({ facts }: { facts: string[] }) {
  if (facts.length === 0) return null;
  return <p className="text-sm text-label-2 [overflow-wrap:anywhere]">Key facts you gave: {facts.join("; ")}</p>;
}

/** A version's text and its rule findings (used on the card, in history and when reviewing). */
function DraftBody({ draft, findings = true }: { draft: MarketingDraft; findings?: boolean }) {
  const blocks = draft.findings.filter((f) => f.severity === "block");
  const warns = draft.findings.filter((f) => f.severity === "warn");
  return (
    <>
      {FIELDS[draft.channel].map((f) => (
        <div key={f.key} className="text-sm">
          <p className="text-xs text-label-2">{f.label}</p>
          <p className="whitespace-pre-line [overflow-wrap:anywhere]">{show(draft.content[f.key])}</p>
        </div>
      ))}
      {findings && blocks.length > 0 && (
        <ul className="list-disc pl-5 text-sm text-danger">
          {blocks.map((f, i) => (
            <li key={`b${i}`}>Must fix: {f.message} — “{f.excerpt}”</li>
          ))}
        </ul>
      )}
      {findings && warns.length > 0 && (
        <ul className="list-disc pl-5 text-sm text-warning">
          {warns.map((f, i) => (
            <li key={`w${i}`}>Check: {f.message} — “{f.excerpt}”</li>
          ))}
        </ul>
      )}
    </>
  );
}

function ReviewDialog({
  draft,
  decision,
  onConfirm,
  onCancel,
}: {
  draft: MarketingDraft;
  decision: "approve" | "reject";
  /** Resolves to an error message to show here, or null when the review was saved. */
  onConfirm: (reason: string) => Promise<string | null>;
  onCancel: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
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
      className="m-auto w-[min(28rem,calc(100vw-2rem))] rounded-[18px] bg-surface p-6 text-label shadow-2xl backdrop:bg-[rgb(0_0_0/0.4)]"
    >
      <h3 id={titleId} className="text-headline">
        {decision === "approve" ? "Approve this version for use?" : "Reject this version?"}
      </h3>
      <p className="mt-2 text-sm text-label-2">Nothing is posted: this only records your review.</p>
      <div className="mt-3 flex max-h-64 flex-col gap-2 overflow-y-auto rounded-[10px] bg-surface-2 p-3">
        <DraftBody draft={draft} findings={false} />
        <KeyFacts facts={draft.key_facts} />
      </div>
      {error && <p role="alert" className="mt-3 rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">{error}</p>}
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
            setError(null);
            const problem = await onConfirm(trimmed);
            setBusy(false);
            if (problem) setError(problem);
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

  async function submitReview(decision: "approve" | "reject", reason: string): Promise<string | null> {
    if (inFlight.current) return null;
    inFlight.current = true;
    setBusy(true);
    try {
      await apiPost(`marketing/drafts/${draft.id}/review`, { decision, reason });
      setReviewing(null);
      setHistory(null);
      onChanged();
      return null;
    } catch (err) {
      onChanged(); // the version may have new findings (e.g. the price changed)
      return err instanceof ApiError ? err.message : "Something went wrong";
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <article aria-labelledby={headingId} className={`${CARD} flex flex-col gap-3`}>
      <header className="flex flex-wrap items-center gap-3">
        <h3 id={headingId} className="font-semibold">{CHANNEL_LABEL[draft.channel]}</h3>
        <span className="rounded bg-fill px-2 py-0.5 text-xs">{STATUS[draft.status]}</span>
        <span className="text-xs text-label-2">
          Version {draft.version} · {draft.source === "ai" ? `AI-written${draft.model ? ` (${draft.model})` : ""}` : "Typed"}
        </span>
      </header>
      {error && <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">{error}</p>}
      {!editing && <DraftBody draft={draft} />}
      <KeyFacts facts={draft.key_facts} />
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
        <p className="text-sm text-label-2">Fix the blocked findings first.</p>
      )}
      {history && (
        <ul className="flex flex-col gap-2 text-sm text-label-2">
          {history.map((h) => (
            <li key={h.id}>
              <details>
                <summary className="cursor-pointer">v{h.version} · {STATUS[h.status]}</summary>
                <div className="mt-2 flex flex-col gap-2 border-l-2 border-separator pl-3">
                  <DraftBody draft={h} />
                  <KeyFacts facts={h.key_facts} />
                </div>
              </details>
            </li>
          ))}
        </ul>
      )}
      {reviewing && (
        <ReviewDialog
          draft={draft}
          decision={reviewing}
          onCancel={() => setReviewing(null)}
          onConfirm={(reason) => submitReview(reviewing, reason)}
        />
      )}
    </article>
  );
}
