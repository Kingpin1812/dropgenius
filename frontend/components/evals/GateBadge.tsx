import type { EvalRun } from "@/lib/types";

/** Replay runs are the release gate; a live run only shows what the gate *would* say. */
export function GateBadge({ run }: { run: Pick<EvalRun, "status" | "blocking" | "mode"> }) {
  if (run.status !== "completed" || run.blocking === null) {
    return <span className="text-sm text-stone-500">—</span>;
  }
  return run.blocking ? (
    <span className="inline-flex shrink-0 items-center rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800">
      {run.mode === "live" ? "Would block release" : "Blocks release"}
    </span>
  ) : (
    <span className="inline-flex shrink-0 items-center rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-800">
      Passed
    </span>
  );
}
