"use client";

import Link from "next/link";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Time } from "@/components/ui/Time";
import { apiGet } from "@/lib/api";
import { connectorLabel, connectorStatusLabel } from "@/lib/format";
import type { Run } from "@/lib/types";
import { CARD } from "@/lib/ui";
import { usePolling } from "@/lib/usePolling";

import { CandidatesTable } from "./CandidatesTable";

const POLL_MS = 3000;
const finished = (run: Run) => run.status === "completed" || run.status === "failed";

export function RunDetail({ id }: { id: string }) {
  const { data: run, error, retry } = usePolling(() => apiGet<Run>(`research/runs/${id}`), {
    intervalMs: POLL_MS,
    stopWhen: finished,
  });

  return (
    <div className="flex flex-col gap-6">
      <Link href="/research" className="text-sm text-stone-600 hover:text-stone-900">
        ← All runs
      </Link>
      {error && <ErrorPanel message={error.message} onRetry={retry} />}
      {!run && !error && <p className="text-sm text-stone-500">Loading run…</p>}
      {run && (
        <>
          <header className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight">Research run</h1>
            <StatusBadge status={run.status} />
          </header>

          {!finished(run) && (
            <p role="status" aria-live="polite" className={`${CARD} text-sm text-stone-700`}>
              Working… this page updates every few seconds. A run takes a few minutes.
            </p>
          )}
          {run.status === "failed" && run.error && (
            <p className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
              {run.error}
            </p>
          )}

          <dl className={`${CARD} grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[auto_1fr]`}>
            <dt className="text-stone-500">Created</dt>
            <dd>
              <Time iso={run.created_at} />
            </dd>
            <dt className="text-stone-500">Started</dt>
            <dd>{run.started_at ? <Time iso={run.started_at} /> : "Not yet"}</dd>
            <dt className="text-stone-500">Finished</dt>
            <dd>{run.finished_at ? <Time iso={run.finished_at} /> : "Not yet"}</dd>
            {run.trace_id && (
              <>
                <dt className="text-stone-500">Trace ID</dt>
                <dd className="break-all font-mono text-xs">{run.trace_id}</dd>
              </>
            )}
          </dl>

          {Object.keys(run.connector_status).length > 0 && (
            <section className={`${CARD} flex flex-col gap-2`}>
              <h2 className="font-semibold">Sources used</h2>
              <ul aria-label="Source results" className="flex flex-col gap-1 text-sm">
                {Object.entries(run.connector_status).map(([name, status]) => (
                  <li key={name} className="flex gap-2">
                    <span className="font-medium">{connectorLabel(name)}</span>
                    <span className="text-stone-600">{connectorStatusLabel(status)}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {run.warnings.length > 0 && (
            <section className="flex flex-col gap-2 rounded-lg border border-amber-200 bg-amber-50 p-4">
              <h2 className="font-semibold text-amber-950">Warnings</h2>
              <ul className="list-disc pl-5 text-sm text-amber-950">
                {run.warnings.map((w) => (
                  <li key={w} className="break-words">
                    {w}
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className="flex flex-col gap-3">
            <h2 className="text-lg font-semibold">Product candidates</h2>
            <p className="text-sm text-stone-600">
              Scores are calculated from the evidence, not by the AI. A trend is not proof of sales.
            </p>
            {run.status === "completed" ? (
              <CandidatesTable runId={run.id} />
            ) : (
              <p className="text-sm text-stone-500">
                {run.status === "failed" ? "This run produced no candidates." : "Candidates appear when the run completes."}
              </p>
            )}
          </section>
        </>
      )}
    </div>
  );
}
