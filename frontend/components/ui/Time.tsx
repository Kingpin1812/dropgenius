import { formatLocal } from "@/lib/format";

/** A timestamp in the viewer's local time; hovering shows the exact UTC value. */
export function Time({ iso }: { iso: string }) {
  return (
    <time dateTime={iso} title={iso}>
      {formatLocal(iso)}
    </time>
  );
}
