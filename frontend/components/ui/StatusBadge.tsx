import { statusLabel } from "@/lib/format";

const TONES: Record<string, string> = {
  // Neutral pills use `label`, not `label-2`: grey on grey would be below AA contrast.
  queued: "bg-fill text-label",
  running: "bg-accent-tint text-accent",
  completed: "bg-success-tint text-success",
  failed: "bg-danger-tint text-danger",
  shortlisted: "bg-success-tint text-success",
  dismissed: "bg-fill text-label",
  approved: "bg-success-tint text-success",
  needs_review: "bg-warning-tint text-warning",
  rejected: "bg-danger-tint text-danger",
};

export function StatusBadge({ status }: { status: string }) {
  return (
    <span
      className={`inline-flex shrink-0 items-center rounded-full px-2 py-0.5 text-caption ${
        TONES[status] ?? "bg-fill text-label"
      }`}
    >
      {statusLabel(status)}
    </span>
  );
}
