"use client";

import { useEffect, useId, useRef, useState } from "react";

import { StatusBadge } from "@/components/ui/StatusBadge";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Time } from "@/components/ui/Time";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import { formatMoney } from "@/lib/money";
import { rateToPercent } from "@/lib/percent";
import type { ApprovalRow } from "@/lib/types";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, CARD, INPUT } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

const VERIFICATION: Record<string, string> = {
  verified: "Verified",
  partially_verified: "Partly verified",
  unverified: "Unverified",
};

type Decision = "approve" | "reject";

function text(value: unknown): string {
  return value === null || value === undefined || value === "" ? "Unknown" : String(value);
}

function DecisionDialog({
  approval,
  decision,
  onDone,
  onCancel,
  onRefused,
}: {
  approval: ApprovalRow;
  decision: Decision;
  onDone: () => void;
  onCancel: () => void;
  onRefused: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  const trimmed = reason.trim();
  const valid = trimmed.length >= 5 && trimmed.length <= 500;
  const label = decision === "approve" ? "Confirm approval" : "Confirm rejection";

  async function confirm() {
    if (!valid || busy) return;
    setBusy(true);
    setError(null);
    try {
      // The hash of exactly what was shown: if anything changed, the server refuses.
      await apiPost(`approvals/${approval.id}/decision`, {
        decision,
        reason: trimmed,
        payload_hash: approval.payload_hash,
      });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
      setBusy(false);
      // Refused (changed or already decided): reload the list behind the dialog.
      if (err instanceof ApiError && err.status === 409) onRefused();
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
      className="m-auto w-[min(32rem,calc(100vw-2rem))] rounded-lg bg-white p-6 shadow-xl backdrop:bg-stone-950/40"
    >
      <h2 id={titleId} className="text-lg font-semibold">
        {decision === "approve" ? "Approve this action?" : "Reject this action?"}
      </h2>
      <p className="mt-2 text-sm text-stone-700">
        You decide exactly what is shown (version {approval.payload_hash.slice(0, 12)}). If anything
        changes before it runs, it stops and asks again.
      </p>
      {error && (
        <p role="alert" className="mt-3 rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      <label className="mt-4 flex flex-col gap-1 text-sm font-medium">
        Reason (kept in the audit log)
        <textarea value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} rows={3} className={`${INPUT} font-normal`} />
        <span className="text-xs font-normal text-stone-500">{trimmed.length}/500 · at least 5 characters</span>
      </label>
      <div className="mt-6 flex justify-end gap-3">
        <button type="button" onClick={onCancel} disabled={busy} className={BUTTON_SECONDARY}>
          Cancel
        </button>
        <button type="button" onClick={confirm} disabled={!valid || busy} className={BUTTON_PRIMARY}>
          {busy ? "Saving…" : label}
        </button>
      </div>
    </dialog>
  );
}

export function ApprovalsList({ isAdmin }: { isAdmin: boolean }) {
  const { data, error, retry } = useLoad(() => apiGet<ApprovalRow[]>("approvals?status=pending"));
  const [deciding, setDeciding] = useState<{ approval: ApprovalRow; decision: Decision } | null>(null);

  if (error) return <ErrorPanel message={error.message} onRetry={retry} />;
  if (!data) return <p className="text-sm text-stone-500">Loading approvals…</p>;
  if (data.length === 0) return <p className={`${CARD} text-sm text-stone-600`}>No approvals waiting.</p>;

  return (
    <div className="flex flex-col gap-4">
      {data.map((a) => {
        const p = a.payload as Record<string, unknown>;
        const currency = typeof p.currency === "string" ? p.currency : null;
        const reasons = Array.isArray(p.reasons) ? (p.reasons as unknown[]).map(String) : [];
        return (
          <article key={a.id} className={`${CARD} flex flex-col gap-3`}>
            <header className="flex flex-wrap items-center gap-3">
              <h2 className="text-lg font-semibold [overflow-wrap:anywhere]">{text(p.product_name)}</h2>
              <span className="text-sm text-stone-600">
                {a.action_type === "publish_listing" ? "Send listing to DropShop" : "Mark ready for listing"}
              </span>
            </header>
            {a.action_type === "publish_listing" ? (
              <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-[auto_1fr]">
                <dt className="text-stone-500">Title</dt>
                <dd className="[overflow-wrap:anywhere]">{text(p.title)}</dd>
                <dt className="text-stone-500">SKU</dt>
                <dd className="font-mono">{text(p.sku)}</dd>
                <dt className="text-stone-500">Price</dt>
                <dd>
                  {formatMoney(p.price as string | null, currency)}
                  {typeof p.validated_price === "string" && p.validated_price !== p.price && (
                    <span className="block text-amber-900">
                      This differs from the calculated price ({formatMoney(p.validated_price, currency)}).
                    </span>
                  )}
                </dd>
                <dt className="text-stone-500">Stock</dt>
                <dd>{text(p.stock)}</dd>
                <dt className="text-stone-500">Description</dt>
                <dd className="whitespace-pre-line [overflow-wrap:anywhere]">{text(p.description)}</dd>
                <dt className="text-stone-500">Image</dt>
                <dd className="[overflow-wrap:anywhere]">
                  {typeof p.image_url === "string" && /^https?:\/\//i.test(p.image_url) ? (
                    <a href={p.image_url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">
                      {p.image_url}
                    </a>
                  ) : (
                    "None"
                  )}
                </dd>
                <dt className="text-stone-500">What happens</dt>
                <dd>
                  {p.writes === "live"
                    ? "Live: creates a draft in DropShop"
                    : "Dry run: DropShop is not called"}
                </dd>
                <dt className="text-stone-500">Version</dt>
                <dd className="font-mono text-xs">{a.payload_hash.slice(0, 12)}</dd>
              </dl>
            ) : (
            <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-[auto_1fr]">
              <dt className="text-stone-500">Supplier</dt>
              <dd>
                {text(p.supplier_name)} · {VERIFICATION[String(p.supplier_verification)] ?? "Unknown"}
              </dd>
              <dt className="text-stone-500">Selling price</dt>
              <dd>{formatMoney(p.selling_price as string | null, currency)}</dd>
              <dt className="text-stone-500">Landed cost</dt>
              <dd>{formatMoney(p.landed_cost as string | null, currency)}</dd>
              <dt className="text-stone-500">Contribution per order</dt>
              <dd>
                {formatMoney(p.contribution as string | null, currency)}
                {typeof p.contribution_rate === "string" && ` (${rateToPercent(p.contribution_rate)}%)`}
              </dd>
              <dt className="text-stone-500">Break-even price</dt>
              <dd>{formatMoney(p.break_even_price as string | null, currency)}</dd>
              <dt className="text-stone-500">Calculation says</dt>
              <dd>
                <StatusBadge status={String(p.recommendation)} />
              </dd>
              <dt className="text-stone-500">Requested</dt>
              <dd>
                <Time iso={a.created_at} />
              </dd>
              <dt className="text-stone-500">Version</dt>
              <dd className="font-mono text-xs">{a.payload_hash.slice(0, 12)}</dd>
            </dl>
            )}
            {reasons.length > 0 && (
              <ul className="list-disc pl-5 text-sm text-amber-900">
                {reasons.map((r, i) => (
                  <li key={`${i}-${r}`}>{r}</li>
                ))}
              </ul>
            )}
            {isAdmin && (
              <div className="flex gap-3">
                <button type="button" className={BUTTON_PRIMARY} onClick={() => setDeciding({ approval: a, decision: "approve" })}>
                  Approve
                </button>
                <button type="button" className={BUTTON_SECONDARY} onClick={() => setDeciding({ approval: a, decision: "reject" })}>
                  Reject
                </button>
              </div>
            )}
          </article>
        );
      })}
      {deciding && (
        <DecisionDialog
          approval={deciding.approval}
          decision={deciding.decision}
          onCancel={() => setDeciding(null)}
          onRefused={retry}
          onDone={() => {
            setDeciding(null);
            retry();
          }}
        />
      )}
    </div>
  );
}
