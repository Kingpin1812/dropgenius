"use client";

import Link from "next/link";
import { useRef, useState } from "react";

import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Time } from "@/components/ui/Time";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import type { Comparison, Offer, Product } from "@/lib/types";
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

import { AddOfferForm } from "./AddOfferForm";
import { ComparisonTable } from "./ComparisonTable";
import { CsvImport } from "./CsvImport";
import { LeadsPanel } from "./LeadsPanel";
import { ValidationPanel } from "@/components/validation/ValidationPanel";
import { WorkflowPanel } from "@/components/workflows/WorkflowPanel";
import { ListingPanel } from "@/components/listings/ListingPanel";
import { MarketingPanel } from "@/components/marketing/MarketingPanel";

export function ProductDetail({
  id,
  canAct,
  isAdmin = false,
}: {
  id: string;
  canAct: boolean;
  isAdmin?: boolean;
}) {
  const product = useLoad(() => apiGet<Product>(`products/${id}`));
  const comparison = useLoad(() => apiGet<Comparison>(`products/${id}/comparison`));
  const [adding, setAdding] = useState(false);
  const [preferring, setPreferring] = useState<Offer | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const inFlight = useRef(false);

  if (product.error) return <ErrorPanel message={product.error.message} onRetry={product.retry} />;
  if (!product.data) return <p className="text-sm text-stone-500">Loading product…</p>;

  async function prefer() {
    if (!preferring || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setActionError(null);
    try {
      await apiPost(`offers/${preferring.id}/prefer`);
      comparison.retry();
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      inFlight.current = false;
      setBusy(false);
      setPreferring(null);
    }
  }

  const preferButton = (offer: Offer) =>
    offer.is_preferred ? null : (
      <button type="button" className={BUTTON_SECONDARY} onClick={() => setPreferring(offer)}>
        Mark preferred
      </button>
    );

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
        {product.data.ready_for_listing_at && (
          <span className="text-sm text-emerald-800">
            Ready for listing (approved by an admin, <Time iso={product.data.ready_for_listing_at} />)
          </span>
        )}
      </header>

      <section className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">Supplier offers</h2>
          {canAct && !adding && (
            <button type="button" className={BUTTON_PRIMARY} onClick={() => setAdding(true)}>
              Add an offer
            </button>
          )}
        </div>
        {actionError && (
          <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
            {actionError}
          </p>
        )}
        {canAct && adding && (
          <AddOfferForm
            productId={id}
            onCancel={() => setAdding(false)}
            onSaved={() => {
              setAdding(false);
              comparison.retry();
            }}
          />
        )}
        {comparison.error && <ErrorPanel message={comparison.error.message} onRetry={comparison.retry} />}
        {!comparison.error && !comparison.data && <p className="text-sm text-stone-500">Loading offers…</p>}
        {comparison.data && (
          <ComparisonTable comparison={comparison.data} actions={canAct ? preferButton : undefined} />
        )}
      </section>

      <WorkflowPanel productId={id} canAct={canAct} onChanged={product.retry} />

      <ListingPanel productId={id} canAct={canAct} ready={Boolean(product.data.ready_for_listing_at)} />

      <MarketingPanel productId={id} canAct={canAct} isAdmin={isAdmin} />

      <ValidationPanel
        productId={id}
        canAct={canAct}
        isAdmin={isAdmin}
        productStatus={product.data.status}
        onChanged={product.retry}
      />

      {canAct && (
        <div className="grid gap-6 lg:grid-cols-2">
          <CsvImport productId={id} onImported={comparison.retry} />
          <LeadsPanel productId={id} />
        </div>
      )}

      <ConfirmDialog
        open={preferring !== null}
        title="Mark as preferred?"
        body={
          preferring
            ? `Mark the offer from "${preferring.supplier.name}" as preferred? Nothing is ordered or paid.`
            : ""
        }
        confirmLabel="Mark preferred"
        busy={busy}
        onConfirm={prefer}
        onCancel={() => setPreferring(null)}
      />
    </div>
  );
}
