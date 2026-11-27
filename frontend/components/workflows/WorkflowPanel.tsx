"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Time } from "@/components/ui/Time";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import type { WorkflowRun } from "@/lib/types";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, CARD, INPUT } from "@/lib/ui";
import { usePolling } from "@/lib/usePolling";

const PRICE = /^\d{1,10}(\.\d{1,2})?$/;

const OUTCOMES: Record<string, string> = {
  ready_for_listing: "Approved and marked ready for listing",
  rejected: "Rejected by the calculation (loses money)",
  rejected_by_admin: "Rejected by an admin",
  stale: "Stopped: the details changed after approval",
  failed: "Stopped",
};

const STEPS: Record<string, string> = {
  running: "Working… (supplier leads, preferred offer, costs and margin)",
  waiting_input: "Waiting for you",
  waiting_approval: "Waiting for an admin",
  completed: "Finished",
  failed: "Stopped",
};

/** Stop polling only when the latest run has ended (or there is none). A waiting run keeps
 * refreshing: an admin may decide on the Approvals page, or a Continue may still be
 * starting, and the panel must not keep showing the old step. */
export function runSettled(list: WorkflowRun[]): boolean {
  const latest = list[0];
  return !latest || latest.status === "completed" || latest.status === "failed";
}

/** The supervised pipeline for one product: leads → preferred offer → costs and margin →
 * human approval. Nothing outside your database is changed. */
export function WorkflowPanel({
  productId,
  canAct,
  onChanged,
}: {
  productId: string;
  canAct: boolean;
  onChanged?: () => void;
}) {
  const runs = usePolling(() => apiGet<WorkflowRun[]>(`workflows?product_id=${productId}&kind=product_pipeline&limit=5`), {
    intervalMs: 3000,
    stopWhen: runSettled,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inFlight = useRef(false);
  const latest = runs.data?.[0] ?? null;
  const active = latest && ["running", "waiting_input", "waiting_approval"].includes(latest.status);

  async function act(call: () => Promise<unknown>) {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      await call();
      runs.retry();
      onChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  function onStart(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const price = String(new FormData(event.currentTarget).get("workflow_price") ?? "").trim();
    if (!PRICE.test(price) || Number(price) === 0) {
      setError("Use a price like 999.00");
      return;
    }
    void act(() => apiPost("workflows/product-pipeline", { product_id: productId, selling_price: price }));
  }

  return (
    <section className={`${CARD} flex flex-col gap-3`} aria-labelledby="workflow-heading">
      <h2 id="workflow-heading" className="text-lg font-semibold">
        Workflow
      </h2>
      <p className="text-sm text-stone-600">
        Runs the steps for you and stops for a human approval before marking the product ready.
      </p>
      {runs.error && <ErrorPanel message={runs.error.message} onRetry={runs.retry} />}
      {error && (
        <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      {latest && (
        <div className="flex flex-col gap-2 text-sm">
          <p>
            <span className="font-medium">{STEPS[latest.status] ?? latest.status}</span>
            {" · started "}
            <Time iso={latest.created_at} />
            {latest.selling_price && ` · price ${latest.selling_price}`}
          </p>
          {latest.message && <p className="text-stone-700">{latest.message}</p>}
          {latest.status === "waiting_input" && canAct && (
            <div>
              <button type="button" disabled={busy} className={BUTTON_SECONDARY} onClick={() => act(() => apiPost(`workflows/${latest.id}/resume`))}>
                {busy ? "Continuing…" : "Continue"}
              </button>
            </div>
          )}
          {latest.status === "waiting_approval" && (
            <p>
              <Link href="/approvals" className="font-medium underline underline-offset-2">
                Open Approvals
              </Link>
            </p>
          )}
          {latest.outcome && <p className="font-medium">{OUTCOMES[latest.outcome] ?? latest.outcome}</p>}
          {latest.error && <p className="text-red-800">{latest.error}</p>}
        </div>
      )}
      {canAct && !active && (
        <form onSubmit={onStart} noValidate className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1 text-sm">
            <label htmlFor="workflow-price" className="font-medium">
              Selling price for the workflow
            </label>
            <input id="workflow-price" name="workflow_price" inputMode="decimal" className={INPUT} />
          </div>
          <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
            {busy ? "Starting…" : "Start workflow"}
          </button>
        </form>
      )}
    </section>
  );
}
