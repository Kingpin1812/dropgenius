"use client";

import { useEffect, useId, useRef, useState } from "react";

import { ApiError, apiPost } from "@/lib/api";
import { statusLabel } from "@/lib/format";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from "@/lib/ui";

const MIN_REASON = 5;
const MAX_REASON = 500;
type Decision = "approved" | "needs_review" | "rejected";

/** Admin-only: set the product status yourself. The reason is kept in the audit log. */
export function OverrideDialog({
  productId,
  current,
  onDone,
  onCancel,
}: {
  productId: string;
  current: Decision;
  onDone: (status: Decision) => void;
  onCancel: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [status, setStatus] = useState<Decision>(current);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  const trimmed = reason.trim();
  const valid = trimmed.length >= MIN_REASON && trimmed.length <= MAX_REASON;

  async function save() {
    if (!valid || busy) return;
    setBusy(true);
    setError(null);
    try {
      await apiPost(`products/${productId}/decision`, { status, reason: trimmed });
      onDone(status);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onCancel();
      }}
      className="m-auto w-[min(32rem,calc(100vw-2rem))] rounded-[18px] bg-surface p-6 text-label shadow-2xl backdrop:bg-[rgb(0_0_0/0.4)]"
    >
      <h2 id={titleId} className="text-headline">
        Override the decision
      </h2>
      <p className="mt-2 text-sm text-label-2">
        This replaces the calculated recommendation. Say why: it is kept in the audit log.
      </p>
      {error && (
        <p role="alert" className="mt-3 rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}
      <div className="mt-4 flex flex-col gap-3">
        <label className="flex flex-col gap-1 text-sm font-medium">
          New status
          <select value={status} onChange={(e) => setStatus(e.target.value as Decision)} className={`${INPUT} font-normal`}>
            {(["approved", "needs_review", "rejected"] as const).map((s) => (
              <option key={s} value={s}>
                {statusLabel(s)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          Reason (why you decided this)
          <textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            maxLength={MAX_REASON}
            rows={3}
            className={`${INPUT} font-normal`}
          />
          <span className="text-xs font-normal text-label-2">
            {trimmed.length}/{MAX_REASON} · at least {MIN_REASON} characters
          </span>
        </label>
      </div>
      <div className="mt-6 flex justify-end gap-3">
        <button type="button" onClick={onCancel} disabled={busy} className={BUTTON_SECONDARY}>
          Cancel
        </button>
        <button type="button" onClick={save} disabled={!valid || busy} className={BUTTON_PRIMARY}>
          {busy ? "Saving…" : "Save"}
        </button>
      </div>
    </dialog>
  );
}
