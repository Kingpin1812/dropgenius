"use client";

import Link from "next/link";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { apiGet } from "@/lib/api";
import type { Candidate } from "@/lib/types";
import { CARD } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

const PART_LABELS: Record<string, string> = {
  trend_momentum: "Momentum",
  evidence_breadth: "Breadth",
  freshness: "Freshness",
  source_diversity: "Diversity",
};

export function breakdownText(breakdown: Record<string, number>): string {
  return Object.entries(breakdown)
    .map(([key, value]) => `${PART_LABELS[key] ?? key} ${value}`)
    .join(" · ");
}

const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function CandidatesTable({ runId }: { runId: string }) {
  const { data, error, retry } = useLoad(() =>
    apiGet<Candidate[]>(`research/runs/${runId}/candidates`),
  );

  if (error) return <ErrorPanel message={error.message} onRetry={retry} />;
  if (!data) return <p className="text-sm text-label-2">Loading candidates…</p>;
  if (data.length === 0) {
    return <p className={`${CARD} text-sm text-label-2`}>No product candidates found in this run.</p>;
  }

  return (
    <div className="overflow-x-auto rounded-[14px] border border-separator/60 bg-surface shadow-card">
      <table className="w-full min-w-[40rem] text-left text-sm">
        <thead className="border-b border-separator text-xs uppercase tracking-wide text-label-2">
          <tr>
            <th className="px-4 py-2 font-medium">Candidate</th>
            <th className="px-4 py-2 font-medium">Score (0–100)</th>
            <th className="px-4 py-2 font-medium">Confidence</th>
            <th className="px-4 py-2 font-medium">Origin</th>
            <th className="px-4 py-2 font-medium">Evidence</th>
            <th className="px-4 py-2 font-medium">Status</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-separator">
          {data.map((c) => (
            <tr key={c.id} className="align-top">
              <td className="max-w-[16rem] px-4 py-3">
                <Link
                  href={`/research/candidates/${c.id}`}
                  className="break-words font-medium text-label underline-offset-2 hover:underline"
                >
                  {c.name}
                </Link>
              </td>
              <td className="px-4 py-3">
                <span className="font-semibold tabular-nums">{c.score}</span>
                <span className="block text-xs text-label-2">{breakdownText(c.score_breakdown)}</span>
              </td>
              <td className="px-4 py-3">{capitalize(c.confidence)}</td>
              <td className="px-4 py-3">{c.origin === "trend" ? "Trend" : "Typed in"}</td>
              <td className="px-4 py-3 tabular-nums">{c.evidence_count}</td>
              <td className="px-4 py-3">
                <StatusBadge status={c.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
