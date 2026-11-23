"use client";

import Link from "next/link";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { apiGet } from "@/lib/api";
import type { Comparison, Product } from "@/lib/types";
import { useLoad } from "@/lib/useLoad";

import { ComparisonTable } from "./ComparisonTable";

export function ProductDetail({ id }: { id: string }) {
  const product = useLoad(() => apiGet<Product>(`products/${id}`));
  const comparison = useLoad(() => apiGet<Comparison>(`products/${id}/comparison`));

  if (product.error) return <ErrorPanel message={product.error.message} onRetry={product.retry} />;
  if (!product.data) return <p className="text-sm text-stone-500">Loading product…</p>;

  return (
    <div className="flex flex-col gap-6">
      <Link href="/products" className="text-sm text-stone-600 hover:text-stone-900">
        ← All products
      </Link>
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="min-w-0 text-2xl font-semibold tracking-tight [overflow-wrap:anywhere]">
          {product.data.name}
        </h1>
        <StatusBadge status={product.data.status} />
      </header>

      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">Supplier offers</h2>
        {comparison.error && (
          <ErrorPanel message={comparison.error.message} onRetry={comparison.retry} />
        )}
        {!comparison.error && !comparison.data && (
          <p className="text-sm text-stone-500">Loading offers…</p>
        )}
        {comparison.data && <ComparisonTable comparison={comparison.data} />}
      </section>
    </div>
  );
}
