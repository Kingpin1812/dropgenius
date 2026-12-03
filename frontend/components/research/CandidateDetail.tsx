"use client";

import Link from "next/link";
import { useRef, useState } from "react";

import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import type { Candidate, CandidateDetail as Detail } from "@/lib/types";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, CARD } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

import { breakdownText } from "./CandidatesTable";
import { EvidenceList } from "./EvidenceList";

type Action = "shortlist" | "dismiss";

const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function confirmText(action: Action, name: string): string {
  return action === "shortlist"
    ? `Shortlist "${name}"? This creates a product record. Nothing is published or bought.`
    : `Dismiss "${name}"? You can still see it in this run.`;
}

export function CandidateDetail({ id, canAct }: { id: string; canAct: boolean }) {
  const { data, error, retry } = useLoad(() => apiGet<Detail>(`research/candidates/${id}`));
  const [updated, setUpdated] = useState<Candidate | null>(null);
  const [pending, setPending] = useState<Action | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const inFlight = useRef(false); // a double click must send one request, not two

  if (error) return <ErrorPanel message={error.message} onRetry={retry} />;
  if (!data) return <p className="text-sm text-label-2">Loading candidate…</p>;
  const candidate: Detail = updated ? { ...data, ...updated, evidence: data.evidence } : data;

  async function confirm() {
    if (!pending || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setActionError(null);
    try {
      setUpdated(await apiPost<Candidate>(`research/candidates/${id}/${pending}`));
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      inFlight.current = false;
      setBusy(false);
      setPending(null);
    }
  }

  const shortlisted = candidate.status === "shortlisted";
  return (
    <div className="flex flex-col gap-6">
      <Link
        href={`/research/runs/${candidate.run_id}`}
        className="text-sm text-label-2 hover:text-label"
      >
        ← Back to the run
      </Link>

      <header className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="min-w-0 text-title1 [overflow-wrap:anywhere]">
            {candidate.name}
          </h1>
          <StatusBadge status={candidate.status} />
        </div>
        <p className="text-sm text-label-2">
          Score <span className="font-semibold text-label">{candidate.score}</span>/100 (
          {breakdownText(candidate.score_breakdown)}) · {capitalize(candidate.confidence)} confidence ·{" "}
          {candidate.origin === "trend" ? "From Google Trends" : "Typed in by a user"}
        </p>
        <p className="text-sm text-label-2">A trend is not proof of sales. Check the sources below.</p>
      </header>

      {actionError && (
        <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">
          {actionError}
        </p>
      )}

      {canAct && !shortlisted && (
        <div className="flex flex-wrap gap-3">
          <button type="button" className={BUTTON_PRIMARY} onClick={() => setPending("shortlist")}>
            Shortlist
          </button>
          {candidate.status !== "dismissed" && (
            <button type="button" className={BUTTON_SECONDARY} onClick={() => setPending("dismiss")}>
              Dismiss
            </button>
          )}
        </div>
      )}
      {shortlisted && (
        <p className={`${CARD} text-sm`}>
          This candidate is now a product.{" "}
          <Link href="/products" className="font-medium underline underline-offset-2">
            View in Products
          </Link>
        </p>
      )}

      {candidate.warnings.length > 0 && (
        <section className="flex flex-col gap-2 rounded-[14px] border border-warning/40 bg-warning-tint p-4">
          <h2 className="font-semibold text-warning">Warnings</h2>
          <ul className="list-disc pl-5 text-sm text-warning">
            {candidate.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </section>
      )}

      <section className="flex flex-col gap-3">
        <h2 className="text-headline">Evidence ({candidate.evidence.length})</h2>
        <EvidenceList items={candidate.evidence} />
      </section>

      <ConfirmDialog
        open={pending !== null}
        title={pending === "shortlist" ? "Shortlist this candidate?" : "Dismiss this candidate?"}
        body={pending ? confirmText(pending, candidate.name) : ""}
        confirmLabel={pending === "shortlist" ? "Shortlist" : "Dismiss"}
        busy={busy}
        onConfirm={confirm}
        onCancel={() => setPending(null)}
      />
    </div>
  );
}
