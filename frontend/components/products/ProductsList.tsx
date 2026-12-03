"use client";

import Link from "next/link";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Time } from "@/components/ui/Time";
import { apiGet } from "@/lib/api";
import type { Product } from "@/lib/types";
import { CARD } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

export function ProductsList() {
  const { data, error, retry } = useLoad(() => apiGet<Product[]>("products?limit=100"));

  if (error) return <ErrorPanel message={error.message} onRetry={retry} />;
  if (!data) return <p className="text-sm text-label-2">Loading products…</p>;
  if (data.length === 0) {
    return (
      <p className={`${CARD} text-sm text-label-2`}>
        No products yet. Shortlist a research candidate to add one.
      </p>
    );
  }
  return (
    <ul className="flex flex-col divide-y divide-separator rounded-[14px] border border-separator/60 bg-surface shadow-card">
      {data.map((p) => (
        <li key={p.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3">
          <Link
            href={`/products/${p.id}`}
            className="min-w-0 flex-1 font-medium underline-offset-2 [overflow-wrap:anywhere] hover:underline"
          >
            {p.name}
          </Link>
          <StatusBadge status={p.status} />
          <span className="text-sm text-label-2">
            <Time iso={p.created_at} />
          </span>
        </li>
      ))}
    </ul>
  );
}
