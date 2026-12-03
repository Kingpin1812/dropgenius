import { ExternalLink } from "@/components/ui/ExternalLink";
import { Time } from "@/components/ui/Time";
import { connectorLabel } from "@/lib/format";
import type { Evidence } from "@/lib/types";

/** Evidence from outside sources. All text is untrusted and rendered as plain text. */
export function EvidenceList({ items }: { items: Evidence[] }) {
  if (items.length === 0) {
    return <p className="text-sm text-label-2">No evidence was found for this candidate.</p>;
  }
  return (
    <ul className="flex flex-col divide-y divide-separator rounded-[14px] border border-separator/60 bg-surface shadow-card">
      {items.map((e, index) => (
        <li key={`${e.url}-${index}`} className="flex flex-col gap-1 px-4 py-3 text-sm">
          <span className="text-xs font-medium uppercase tracking-wide text-label-2">
            {connectorLabel(e.connector)}
          </span>
          <span className="line-clamp-3">
            <ExternalLink href={e.url}>{e.title}</ExternalLink>
          </span>
          {e.snippet && (
            <p className="line-clamp-3 text-label-2 [overflow-wrap:anywhere]">{e.snippet}</p>
          )}
          <span className="flex flex-wrap gap-x-4 text-xs text-label-2">
            <span>Published {e.published_at ? <Time iso={e.published_at} /> : "date unknown"}</span>
            <span>
              Retrieved <Time iso={e.retrieved_at} />
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}
