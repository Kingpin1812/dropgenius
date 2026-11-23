"use client";

import { useState } from "react";

import { VerificationBadge } from "@/components/products/ComparisonTable";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { ExternalLink } from "@/components/ui/ExternalLink";
import { apiGet } from "@/lib/api";
import type { Supplier } from "@/lib/types";
import { BUTTON_SECONDARY, CARD } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

import { VerificationDialog } from "./VerificationDialog";

export function SuppliersList({ isAdmin }: { isAdmin: boolean }) {
  const { data, error, retry } = useLoad(() => apiGet<Supplier[]>("suppliers?limit=100"));
  const [editing, setEditing] = useState<Supplier | null>(null);

  if (error) return <ErrorPanel message={error.message} onRetry={retry} />;
  if (!data) return <p className="text-sm text-stone-500">Loading suppliers…</p>;
  if (data.length === 0) {
    return (
      <p className={`${CARD} text-sm text-stone-600`}>
        No suppliers yet. They are added with offers on a product page.
      </p>
    );
  }

  return (
    <>
      <ul className="flex flex-col divide-y divide-stone-200 rounded-lg border border-stone-200 bg-white">
        {data.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
            <span className="min-w-0 flex-1">
              <span className="block font-medium [overflow-wrap:anywhere]">{s.name}</span>
              <span className="flex flex-wrap gap-x-3 text-sm text-stone-500">
                {s.website && <ExternalLink href={s.website}>{s.website}</ExternalLink>}
                {s.country && <span>{s.country}</span>}
              </span>
            </span>
            <VerificationBadge status={s.verification_status} />
            {isAdmin && (
              <button type="button" className={BUTTON_SECONDARY} onClick={() => setEditing(s)}>
                Change verification
              </button>
            )}
          </li>
        ))}
      </ul>
      {editing && (
        <VerificationDialog
          supplier={editing}
          onCancel={() => setEditing(null)}
          onDone={() => {
            setEditing(null);
            retry();
          }}
        />
      )}
    </>
  );
}
