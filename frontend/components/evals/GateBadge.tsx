import type { EvalRun } from "@/lib/types";

/** Replay runs are the release gate; a live run only shows what the gate *would* say. */
export function GateBadge({ run }: { run: Pick<EvalRun, "status" | "blocking" | "mode"> }) {
  if (run.status !== "completed" || run.blocking === null) {
    return <span className="text-callout text-label-2">—</span>;
  }
  return run.blocking ? (
    <span className="inline-flex shrink-0 items-center rounded-full bg-danger-tint px-2 py-0.5 text-caption text-danger">
      {run.mode === "live" ? "Would block release" : "Blocks release"}
    </span>
  ) : (
    <span className="inline-flex shrink-0 items-center rounded-full bg-success-tint px-2 py-0.5 text-caption text-success">
      Passed
    </span>
  );
}
