import type { EvalRun } from "@/lib/types";

/** The release gate result: a critical drop blocks release. */
export function GateBadge({ run }: { run: Pick<EvalRun, "status" | "blocking"> }) {
  if (run.status !== "completed" || run.blocking === null) {
    return <span className="text-sm text-stone-500">—</span>;
  }
  return run.blocking ? (
    <span className="inline-flex shrink-0 items-center rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800">
      Blocks release
    </span>
  ) : (
    <span className="inline-flex shrink-0 items-center rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-800">
      Passed
    </span>
  );
}
