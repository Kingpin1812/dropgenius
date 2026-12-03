"use client";

import Link from "next/link";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Time } from "@/components/ui/Time";
import { apiGet } from "@/lib/api";
import type { Run } from "@/lib/types";
import { CARD } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

/** What a run looked for, in a few words ("Google Trends + 2 topics: Yoga Mat, …"). */
function describe(run: Run): string {
  const topics = Array.isArray(run.params.manual_topics)
    ? (run.params.manual_topics as unknown[]).filter((t): t is string => typeof t === "string")
    : [];
  const parts: string[] = [];
  if (run.params.use_trends) parts.push("Google Trends");
  if (topics.length) parts.push(`${topics.length === 1 ? "1 topic" : `${topics.length} topics`}: ${topics.join(", ")}`);
  return parts.join(" + ") || "Research run";
}

export function RunsList() {
  const { data, error, loading, retry } = useLoad(() => apiGet<Run[]>("research/runs?limit=20"));

  return (
    <section aria-labelledby="runs-heading" className="flex flex-col gap-3">
      <h2 id="runs-heading" className="text-headline">
        Recent runs
      </h2>
      {error && <ErrorPanel message={error.message} onRetry={retry} />}
      {!error && loading && !data && <p className="text-sm text-label-2">Loading runs…</p>}
      {!error && data && data.length === 0 && (
        <p className={`${CARD} text-sm text-label-2`}>No research runs yet.</p>
      )}
      {!error && data && data.length > 0 && (
        <ul className="flex flex-col divide-y divide-separator rounded-[14px] border border-separator/60 bg-surface shadow-card">
          {data.map((run) => (
            <li key={run.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3">
              <Link
                href={`/research/runs/${run.id}`}
                className="min-w-0 flex-1 truncate font-medium text-label underline-offset-2 hover:underline"
              >
                {describe(run)}
              </Link>
              <StatusBadge status={run.status} />
              <span className="text-sm text-label-2">
                {run.candidate_count === 1 ? "1 candidate" : `${run.candidate_count} candidates`}
              </span>
              <span className="text-sm text-label-2">
                <Time iso={run.created_at} />
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
