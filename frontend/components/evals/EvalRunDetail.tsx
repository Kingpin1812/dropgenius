"use client";

import Link from "next/link";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Time } from "@/components/ui/Time";
import { apiGet } from "@/lib/api";
import type { EvalRunDetail as Detail } from "@/lib/types";
import { CARD } from "@/lib/ui";
import { usePolling } from "@/lib/usePolling";

import { GateBadge } from "./GateBadge";
import { AGENT_LABEL, MODE_LABEL, percent } from "./labels";

const POLL_MS = 5000;
const STATUS_TEXT = {
  ok: "ok",
  improved: "Improved",
  regressed: "Dropped",
  below_min: "Below minimum",
  missing: "Missing",
};

export function EvalRunDetail({ id }: { id: string }) {
  const { data: run, error, retry } = usePolling(() => apiGet<Detail>(`evals/runs/${id}`), {
    intervalMs: POLL_MS,
    stopWhen: (r) => r.status !== "running",
  });
  const failed = run ? run.cases.filter((c) => !c.passed) : [];

  return (
    <div className="flex flex-col gap-6">
      <Link href="/evaluations" className="text-sm text-stone-600 hover:text-stone-900">
        ← All evaluations
      </Link>
      {error && <ErrorPanel message={error.message} onRetry={retry} />}
      {!run && !error && <p className="text-sm text-stone-500">Loading evaluation…</p>}
      {run && (
        <>
          <header className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight">{AGENT_LABEL[run.agent]}</h1>
            <StatusBadge status={run.status} />
            <GateBadge run={run} />
          </header>
          <dl className={`${CARD} grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2`}>
            <div><dt className="inline text-stone-500">Mode: </dt><dd className="inline">{MODE_LABEL[run.mode]}</dd></div>
            <div><dt className="inline text-stone-500">Model: </dt><dd className="inline">{run.model || "—"}</dd></div>
            <div><dt className="inline text-stone-500">Prompt version: </dt><dd className="inline">{run.prompt_version}</dd></div>
            <div>
              <dt className="inline text-stone-500">Test cases: </dt>
              <dd className="inline">{run.dataset_version} ({run.case_count} cases, {run.dataset_sha256.slice(0, 12)})</dd>
            </div>
            <div><dt className="inline text-stone-500">Started: </dt><dd className="inline"><Time iso={run.started_at} /></dd></div>
          </dl>
          {run.status === "running" && (
            <p role="status" aria-live="polite" className={`${CARD} text-sm text-stone-700`}>
              Running with your local AI model. This page updates by itself.
            </p>
          )}
          {run.error && <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{run.error}</p>}
          {run.comparison && run.comparison.reasons.length > 0 && (
            <section className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
              <h2 className="font-semibold">Why release is blocked</h2>
              <ul className="mt-1 list-disc pl-5">
                {run.comparison.reasons.map((r) => <li key={r}>{r}</li>)}
              </ul>
            </section>
          )}
          {run.comparison && (
            <section aria-labelledby="metrics-heading" className="flex flex-col gap-2">
              <h2 id="metrics-heading" className="text-lg font-semibold">Scores</h2>
              <div className="overflow-x-auto rounded-lg border border-stone-200 bg-white">
                <table className="w-full text-left text-sm">
                  <thead className="bg-stone-50 text-stone-600">
                    <tr>
                      <th className="px-3 py-2 font-medium">Check</th>
                      <th className="px-3 py-2 font-medium">Critical</th>
                      <th className="px-3 py-2 font-medium">Minimum</th>
                      <th className="px-3 py-2 font-medium">Baseline</th>
                      <th className="px-3 py-2 font-medium">Now</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-200">
                    {run.comparison.rows.map((row) => {
                      const now = run.metrics[row.metric];
                      return (
                        <tr key={row.metric}>
                          <td className="px-3 py-2 font-mono text-xs">{row.metric}</td>
                          <td className="px-3 py-2">{row.critical ? "Yes" : "No"}</td>
                          <td className="px-3 py-2">{percent(row.min_rate)}</td>
                          <td className="px-3 py-2">{percent(row.baseline_rate)}</td>
                          <td className="px-3 py-2">{now ? `${now.passed}/${now.total}` : "—"}</td>
                          <td className="px-3 py-2">{STATUS_TEXT[row.status]}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          )}
          {run.status === "completed" && (
            <section aria-labelledby="failed-heading" className="flex flex-col gap-2">
              <h2 id="failed-heading" className="text-lg font-semibold">Failed cases ({failed.length})</h2>
              {failed.length === 0 && <p className={`${CARD} text-sm text-stone-600`}>Every case passed.</p>}
              {failed.map((c) => (
                <article key={c.case_id} className={`${CARD} flex flex-col gap-2 text-sm`}>
                  <h3 className="font-mono text-sm font-semibold">
                    {c.case_id}
                    {c.critical && <span className="ml-2 rounded bg-red-100 px-1.5 py-0.5 font-sans text-xs text-red-800">critical</span>}
                  </h3>
                  <ul className="list-disc pl-5 text-stone-800">
                    {c.metrics.filter((m) => !m.passed).map((m) => (
                      <li key={m.name}>
                        {m.name}
                        {m.detail ? `: ${m.detail}` : ""}
                      </li>
                    ))}
                  </ul>
                  <p className="whitespace-pre-wrap rounded bg-stone-50 p-2 font-mono text-xs text-stone-700 [overflow-wrap:anywhere]">
                    {c.output_excerpt || c.error || "(no output)"}
                  </p>
                </article>
              ))}
            </section>
          )}
        </>
      )}
    </div>
  );
}
