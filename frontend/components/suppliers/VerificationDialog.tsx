"use client";

import { useEffect, useId, useRef, useState } from "react";

import { ApiError, apiPost } from "@/lib/api";
import type { Supplier, VerificationStatus } from "@/lib/types";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from "@/lib/ui";

const MIN_REASON = 5;
const MAX_REASON = 500;

/** Admin-only: change a supplier's verification status. The reason is kept in the
 * audit log, so it should say what evidence you checked. */
export function VerificationDialog({
  supplier,
  onDone,
  onCancel,
}: {
  supplier: Supplier;
  onDone: () => void;
  onCancel: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [status, setStatus] = useState<VerificationStatus>(supplier.verification_status);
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
      await apiPost(`suppliers/${supplier.id}/verification`, { status, reason: trimmed });
      onDone();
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
      <h2 id={titleId} className="text-headline [overflow-wrap:anywhere]">
        Verification of {supplier.name}
      </h2>
      <p className="mt-2 text-sm text-label-2">
        Only mark Verified with real evidence: provider identity data, direct contact, a sample
        order, or your own check. The AI can never change this.
      </p>
      {error && (
        <p role="alert" className="mt-3 rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}
      <div className="mt-4 flex flex-col gap-3">
        <label className="flex flex-col gap-1 text-sm font-medium">
          New status
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value as VerificationStatus)}
            className={`${INPUT} font-normal`}
          >
            <option value="unverified">Unverified</option>
            <option value="partially_verified">Partly verified</option>
            <option value="verified">Verified</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          Reason (what you checked)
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
