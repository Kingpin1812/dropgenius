"use client";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { apiGet } from "@/lib/api";
import { connectorLabel, connectorStatusLabel } from "@/lib/format";
import type { ConnectorHealth } from "@/lib/types";
import { CARD } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

const READY = new Set(["configured", "available"]);

export function SourcesPanel() {
  const { data, error, retry } = useLoad(() => apiGet<ConnectorHealth[]>("research/connectors"));

  return (
    <section aria-labelledby="sources-heading" className={`${CARD} flex flex-col gap-3`}>
      <h2 id="sources-heading" className="text-lg font-semibold">
        Data sources
      </h2>
      {error && <ErrorPanel message={error.message} onRetry={retry} />}
      {!error && !data && <p className="text-sm text-stone-500">Checking sources…</p>}
      {data && (
        <ul className="flex flex-col gap-2">
          {data.map((c) => (
            <li key={c.name} className="flex flex-col text-sm">
              <span className="flex items-center gap-2">
                <span
                  aria-hidden
                  className={`size-2 rounded-full ${READY.has(c.status) ? "bg-emerald-500" : "bg-amber-500"}`}
                />
                <span className="font-medium">{connectorLabel(c.name)}</span>
                <span className="text-stone-600">{connectorStatusLabel(c.status)}</span>
              </span>
              <span className="pl-4 text-xs text-stone-500">{c.detail}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
