"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { ApiError, apiGet, apiPost, apiPut } from "@/lib/api";
import { formatMoney } from "@/lib/money";
import type { Listing, ListingFields, ListingView, StoreStatus } from "@/lib/types";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, CARD, INPUT } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

const PRICE = /^\d{1,10}(\.\d{1,2})?$/;
const SKU = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;
const EDITABLE: Listing["status"][] = ["draft", "failed", "dry_run"];

type Field = "sku" | "title" | "price" | "stock" | "image_url";

function check(v: Record<string, string>): Partial<Record<Field, string>> {
  const errors: Partial<Record<Field, string>> = {};
  if (!SKU.test(v.sku)) errors.sku = "Use letters, digits, dot, dash or underscore (up to 64)";
  if (!v.title) errors.title = "Enter a title";
  if (!PRICE.test(v.price) || Number(v.price) <= 0) errors.price = "Use a price like 999.00";
  if (!/^\d{1,7}$/.test(v.stock) || Number(v.stock) > 1_000_000) errors.stock = "Use a whole number from 0";
  if (v.image_url && !/^https?:\/\//i.test(v.image_url)) errors.image_url = "Use an http(s) link";
  return errors;
}

function StoreLine({ store }: { store: StoreStatus }) {
  let text = store.message;
  if (store.configured && store.reachable && store.message === "Connected") {
    text =
      store.writes === "live"
        ? "DropShop connected · Live: an approved listing is created as a draft in DropShop."
        : "DropShop connected · Dry run: approved listings are not sent (to send them, set EXTERNAL_WRITES_ENABLED=true and DRY_RUN=false).";
  }
  return <p className="text-sm text-stone-600">{text}</p>;
}

function StatusLine({ listing }: { listing: Listing }) {
  switch (listing.status) {
    case "pending_approval":
      return (
        <p className="text-sm">
          Waiting for an admin to approve sending it.{" "}
          <Link href="/approvals" className="font-medium underline underline-offset-2">Open Approvals</Link>
        </p>
      );
    case "published":
      return (
        <p className="text-sm">
          In DropShop as a draft (publish it there when you are ready).{" "}
          {listing.store_url && (
            <a href={listing.store_url} target="_blank" rel="noopener noreferrer" className="font-medium underline underline-offset-2">
              Open it in DropShop
            </a>
          )}
        </p>
      );
    case "dry_run":
      return <p className="text-sm">Approved (dry run): DropShop was not called.</p>;
    case "failed":
      // "DropShop did not answer…" may have been created: never call that "not sent".
      return (
        <p className="text-sm text-red-800">
          {listing.error?.startsWith("DropShop did not answer")
            ? listing.error
            : `Not sent: ${listing.error ?? "unknown error"}`}
        </p>
      );
    default:
      return null;
  }
}

function Preview({ fields, currency }: { fields: ListingFields; currency: string }) {
  return (
    <section aria-label="Preview" className="flex flex-col gap-1 rounded-md border border-dashed border-stone-300 p-3">
      <p className="text-xs uppercase tracking-wide text-stone-500">Preview · Draft in DropShop</p>
      <p className="font-medium [overflow-wrap:anywhere]">{fields.title || "Untitled"}</p>
      <p>{fields.price ? formatMoney(fields.price, currency) : "No price yet"}</p>
      {fields.description && <p className="whitespace-pre-line text-sm text-stone-700 [overflow-wrap:anywhere]">{fields.description}</p>}
      <p className="text-sm text-stone-600">Stock: {fields.stock}</p>
    </section>
  );
}

/** How this product will look in DropShop, and the request to send it there. Nothing is
 * sent until an admin approves the exact listing; with writes off it is a dry run. */
export function ListingPanel({
  productId,
  canAct,
  ready,
}: {
  productId: string;
  canAct: boolean;
  ready: boolean;
}) {
  const view = useLoad(() => apiGet<ListingView>(`products/${productId}/listing`));
  const store = useLoad(() => apiGet<StoreStatus>("store/status"));
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const [failure, setFailure] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // After a successful request the button stays disabled until the reloaded listing
  // shows its new status (a fast answer must not allow a second request).
  const [requestedFor, setRequestedFor] = useState<string | null>(null);
  const inFlight = useRef(false);

  if (view.error) return <ErrorPanel message={view.error.message} onRetry={view.retry} />;
  if (!view.data) return <p className="text-sm text-stone-500">Loading the listing…</p>;
  const listing = view.data.listing;
  const fields: ListingFields | null = listing ?? view.data.suggestion;
  const currency = store.data?.currency ?? "INR";
  const editable = canAct && (!listing || EDITABLE.includes(listing.status));

  async function guarded(call: () => Promise<unknown>, onDone?: () => void) {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setFailure(null);
    try {
      await call();
      onDone?.();
      view.retry();
    } catch (err) {
      setFailure(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  function onSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const v = Object.fromEntries(
      ["sku", "title", "description", "price", "stock", "image_url"].map((k) => [k, String(form.get(k) ?? "").trim()]),
    );
    const found = check(v);
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    void guarded(() =>
      apiPut(`products/${productId}/listing`, {
        sku: v.sku,
        title: v.title,
        description: v.description,
        price: v.price,
        stock: Number(v.stock),
        image_url: v.image_url || null,
      }),
    );
  }

  const canRequest =
    ready && listing !== null && EDITABLE.includes(listing.status) && requestedFor !== listing.updated_at;
  const field = (name: Field | "description", label: string, input: React.ReactNode) => (
    <div className="flex flex-col gap-1 text-sm">
      <label htmlFor={`listing-${name}`} className="font-medium">{label}</label>
      {input}
      {name !== "description" && errors[name] && (
        <span id={`listing-${name}-error`} className="text-red-700">{errors[name]}</span>
      )}
    </div>
  );
  const invalid = (name: Field) => ({
    "aria-invalid": Boolean(errors[name]),
    "aria-describedby": errors[name] ? `listing-${name}-error` : undefined,
  });

  return (
    <section className={`${CARD} flex flex-col gap-4`} aria-labelledby="listing-heading">
      <h2 id="listing-heading" className="text-lg font-semibold">Listing in DropShop</h2>
      {store.data && <StoreLine store={store.data} />}
      {failure && <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{failure}</p>}
      {listing && <StatusLine listing={listing} />}
      {fields && editable && (
        <form key={listing?.updated_at ?? "new"} onSubmit={onSave} noValidate className="grid gap-4 sm:grid-cols-2">
          {field("sku", "SKU", <input id="listing-sku" name="sku" defaultValue={fields.sku} maxLength={64} className={INPUT} {...invalid("sku")} />)}
          {field("title", "Title", <input id="listing-title" name="title" defaultValue={fields.title} maxLength={200} className={INPUT} {...invalid("title")} />)}
          {field("price", "Price", <input id="listing-price" name="price" inputMode="decimal" defaultValue={fields.price ?? ""} className={INPUT} {...invalid("price")} />)}
          {field("stock", "Stock", <input id="listing-stock" name="stock" inputMode="numeric" defaultValue={String(fields.stock)} className={INPUT} {...invalid("stock")} />)}
          <div className="sm:col-span-2">
            {field("description", "Description", <textarea id="listing-description" name="description" defaultValue={fields.description} maxLength={5000} rows={3} className={INPUT} />)}
          </div>
          <div className="sm:col-span-2">
            {field("image_url", "Image link (optional)", <input id="listing-image_url" name="image_url" type="url" defaultValue={fields.image_url ?? ""} maxLength={1000} className={INPUT} {...invalid("image_url")} />)}
          </div>
          <div className="sm:col-span-2">
            <button type="submit" disabled={busy} className={BUTTON_SECONDARY}>
              {busy ? "Saving…" : "Save listing"}
            </button>
          </div>
        </form>
      )}
      {fields && <Preview fields={fields} currency={currency} />}
      {canAct && listing?.status !== "published" && listing?.status !== "pending_approval" && (
        <div className="flex flex-col gap-1">
          <div>
            <button
              type="button"
              disabled={!canRequest || busy}
              className={BUTTON_PRIMARY}
              onClick={() =>
                void guarded(
                  () => apiPost(`products/${productId}/listing/publish`),
                  () => setRequestedFor(listing?.updated_at ?? null),
                )
              }
            >
              Request approval to publish
            </button>
          </div>
          {!ready && <p className="text-sm text-stone-600">Approve the product for listing first (Workflow above).</p>}
          {ready && !listing && <p className="text-sm text-stone-600">Save the listing first.</p>}
        </div>
      )}
    </section>
  );
}
