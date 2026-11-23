"use client";

import { useRef, useState, type FormEvent } from "react";

import { ApiError, apiGet, apiPost } from "@/lib/api";
import type { Supplier } from "@/lib/types";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

const INVALID =
  "Some values are not valid. Use prices like 1299.50, a 3-letter currency like INR, whole " +
  "numbers for MOQ and days, and web addresses starting with https://.";

/** Blank stays unknown: an empty field is sent as null, never 0. */
function text(form: FormData, name: string): string | null {
  const value = String(form.get(name) ?? "").trim();
  return value === "" ? null : value;
}
function whole(form: FormData, name: string): number | null {
  const value = text(form, name);
  return value === null ? null : Number(value);
}

/** The label names the field; the hint is a separate description, so screen readers
 * announce "Unit price" (then the hint), not one long run-on name. */
function Field({ label, name, type = "text", hint }: { label: string; name: string; type?: string; hint?: string }) {
  const id = `offer-${name}`;
  return (
    <div className="flex flex-col gap-1 text-sm">
      <label htmlFor={id} className="font-medium">
        {label}
      </label>
      <input
        id={id}
        name={name}
        type={type}
        aria-describedby={hint ? `${id}-hint` : undefined}
        className={INPUT}
      />
      {hint && (
        <span id={`${id}-hint`} className="text-xs text-stone-500">
          {hint}
        </span>
      )}
    </div>
  );
}

export function AddOfferForm({ productId, onSaved, onCancel }: { productId: string; onSaved: () => void; onCancel: () => void }) {
  const suppliers = useLoad(() => apiGet<Supplier[]>("suppliers?limit=100"));
  const inFlight = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const form = new FormData(event.currentTarget);
    const existing = text(form, "supplier_id");
    const newName = text(form, "supplier_name");
    if (!existing && !newName) {
      setError("Pick a supplier or type a new supplier name.");
      return;
    }
    const currency = text(form, "currency");
    const quoted = text(form, "quoted_at");
    const body = {
      ...(existing
        ? { supplier_id: existing }
        : { supplier: { name: newName, website: text(form, "supplier_website"), country: text(form, "supplier_country") } }),
      product_match: text(form, "product_match"),
      unit_price: text(form, "unit_price"),
      currency: currency ? currency.toUpperCase() : null,
      shipping_cost: text(form, "shipping_cost"),
      moq: whole(form, "moq"),
      delivery_min_days: whole(form, "delivery_min_days"),
      delivery_max_days: whole(form, "delivery_max_days"),
      return_policy: text(form, "return_policy"),
      rating: text(form, "rating"),
      source_url: text(form, "source_url"),
      quoted_at: quoted ? `${quoted}T00:00:00Z` : null,
      notes: text(form, "notes"),
    };
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      await apiPost(`products/${productId}/offers`, body);
      onSaved();
    } catch (err) {
      setError(err instanceof ApiError && err.status === 422 ? INVALID : err instanceof ApiError ? err.message : "Something went wrong");
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4 rounded-lg border border-stone-200 bg-white p-4">
      <h3 className="font-semibold">Add an offer</h3>
      <p className="text-xs text-stone-500">Leave anything you don&apos;t know empty. It is saved as &quot;Unknown&quot;, never guessed.</p>
      {error && (
        <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-sm font-medium">
          Existing supplier
          <select name="supplier_id" defaultValue="" className={`${INPUT} font-normal`}>
            <option value="">— new supplier —</option>
            {(suppliers.data ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <Field label="New supplier name" name="supplier_name" />
        <Field label="Supplier website" name="supplier_website" type="url" />
        <Field label="Supplier country" name="supplier_country" hint="2 letters, like CN or IN" />
        <Field label="What they sell" name="product_match" hint="Their product name or variant" />
        <Field label="Unit price" name="unit_price" hint="Like 1299.50" />
        <Field label="Currency" name="currency" hint="3 letters, like INR or USD" />
        <Field label="Shipping cost" name="shipping_cost" hint="Per unit, same currency" />
        <Field label="MOQ" name="moq" type="number" hint="Minimum order quantity" />
        <Field label="Delivery min days" name="delivery_min_days" type="number" />
        <Field label="Delivery max days" name="delivery_max_days" type="number" />
        <Field label="Rating" name="rating" hint="0 to 5" />
        <Field label="Return policy" name="return_policy" />
        <Field label="Source link" name="source_url" type="url" hint="Where you saw this offer" />
        <Field label="Quote date" name="quoted_at" type="date" />
        <Field label="Notes" name="notes" />
      </div>
      <div className="flex gap-3">
        <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
          {busy ? "Saving…" : "Save offer"}
        </button>
        <button type="button" onClick={onCancel} disabled={busy} className={BUTTON_SECONDARY}>
          Cancel
        </button>
      </div>
    </form>
  );
}
