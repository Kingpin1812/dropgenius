"use client";

import { useEffect, useId, useRef } from "react";

import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/lib/ui";

type Props = {
  open: boolean;
  title: string;
  body: string;
  confirmLabel: string;
  busy: boolean;
  onConfirm: () => void;
  onCancel: () => void;
};

/** Native modal dialog: the browser traps focus and Escape cancels (unless busy). */
export function ConfirmDialog({ open, title, body, confirmLabel, busy, onConfirm, onCancel }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  if (!open) return null;
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault(); // we decide: never close mid-request
        if (!busy) onCancel();
      }}
      className="m-auto w-[min(28rem,calc(100vw-2rem))] rounded-[18px] bg-surface p-6 text-label shadow-2xl backdrop:bg-[rgb(0_0_0/0.4)]"
    >
      <h2 id={titleId} className="text-headline">
        {title}
      </h2>
      <p className="mt-2 text-callout text-label-2 [overflow-wrap:anywhere]">{body}</p>
      <div className="mt-6 flex justify-end gap-3">
        <button type="button" onClick={onCancel} disabled={busy} className={BUTTON_SECONDARY}>
          Cancel
        </button>
        <button type="button" onClick={onConfirm} disabled={busy} className={BUTTON_PRIMARY}>
          {busy ? "Working…" : confirmLabel}
        </button>
      </div>
    </dialog>
  );
}
