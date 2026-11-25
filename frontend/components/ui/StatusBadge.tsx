import { statusLabel } from "@/lib/format";

const TONES: Record<string, string> = {
  queued: "bg-stone-100 text-stone-700",
  running: "bg-sky-50 text-sky-800",
  completed: "bg-emerald-50 text-emerald-800",
  failed: "bg-red-50 text-red-800",
  shortlisted: "bg-emerald-50 text-emerald-800",
  dismissed: "bg-stone-100 text-stone-500",
  approved: "bg-emerald-50 text-emerald-800",
  needs_review: "bg-amber-50 text-amber-900",
  rejected: "bg-red-50 text-red-800",
};

export function StatusBadge({ status }: { status: string }) {
  return (
    <span
      className={`inline-flex shrink-0 items-center rounded-full px-2 py-0.5 text-xs font-medium ${
        TONES[status] ?? "bg-stone-100 text-stone-700"
      }`}
    >
      {statusLabel(status)}
    </span>
  );
}
