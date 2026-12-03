"use client";

import { useState } from "react";

import { EvidenceList } from "@/components/research/EvidenceList";
import { ApiError, apiGet } from "@/lib/api";
import { connectorStatusLabel } from "@/lib/format";
import type { Leads } from "@/lib/types";
import { BUTTON_SECONDARY, CARD } from "@/lib/ui";

export function LeadsPanel({ productId }: { productId: string }) {
  const [busy, setBusy] = useState(false);
  const [leads, setLeads] = useState<Leads | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function search() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      setLeads(await apiGet<Leads>(`products/${productId}/supplier-leads`));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={`${CARD} flex flex-col gap-3`} aria-labelledby="leads-heading">
      <h3 id="leads-heading" className="font-semibold">
        Supplier leads
      </h3>
      <p className="text-xs text-label-2">
        Search results to check, not offers. Add an offer only after you confirm the details with the supplier.
      </p>
      <div>
        <button type="button" onClick={search} disabled={busy} className={BUTTON_SECONDARY}>
          {busy ? "Searching…" : "Find supplier leads"}
        </button>
      </div>
      {error && (
        <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}
      {leads && (
        <div className="flex flex-col gap-2">
          <p className="text-sm">
            Web search: <span className="font-medium">{connectorStatusLabel(leads.status)}</span>
          </p>
          {leads.warnings.length > 0 && (
            <ul className="list-disc pl-5 text-sm text-warning">
              {leads.warnings.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          )}
          {leads.leads.length === 0 ? (
            <p className="text-sm text-label-2">No leads found.</p>
          ) : (
            <EvidenceList items={leads.leads} />
          )}
        </div>
      )}
    </section>
  );
}
