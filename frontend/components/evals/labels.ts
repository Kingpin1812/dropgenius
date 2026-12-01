import type { EvalAgent, EvalRun } from "@/lib/types";

export const AGENT_LABEL: Record<EvalAgent, string> = {
  product_extraction: "Product extraction",
  trend_candidates: "Trend products",
  marketing_copy: "Marketing copy",
};

export const MODE_LABEL: Record<EvalRun["mode"], string> = {
  replay: "Replay (recorded answers)",
  live: "Live (local AI model)",
};

export function percent(rate: number | null): string {
  return rate === null ? "—" : `${Math.round(rate * 100)}%`;
}
