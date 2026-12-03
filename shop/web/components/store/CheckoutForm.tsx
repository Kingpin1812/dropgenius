"use client";

import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";

import { saveCart } from "@/lib/cart";
import { detailOf, UNREACHABLE } from "@/lib/detail";
import { BUTTON_PRIMARY, CARD, INPUT } from "@/lib/ui";
import { useCart } from "@/lib/useCart";

const FIELDS = [
  { name: "name", label: "Full name", error: "Enter your full name", type: "text", autoComplete: "name" },
  { name: "email", label: "Email", error: "Enter a valid email", type: "email", autoComplete: "email" },
  { name: "address_line", label: "Address", error: "Enter your address", type: "text", autoComplete: "street-address" },
  { name: "city", label: "City", error: "Enter your city", type: "text", autoComplete: "address-level2" },
  { name: "postal_code", label: "PIN / postal code", error: "Use 3 to 10 letters or digits", type: "text", autoComplete: "postal-code" },
] as const;

type FieldName = (typeof FIELDS)[number]["name"];

function check(name: FieldName, value: string): boolean {
  if (name === "email") return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
  if (name === "postal_code") return /^[A-Za-z0-9 -]{3,10}$/.test(value);
  return value.length > 0;
}

/** Collects the delivery details and places the order. Only product ids and quantities
 * are sent: the shop sets every price. */
export function CheckoutForm() {
  const router = useRouter();
  const lines = useCart();
  const [errors, setErrors] = useState<Partial<Record<FieldName, string>>>({});
  const [failure, setFailure] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);

  if (lines === null) return null;
  if (lines.length === 0) return <p className={CARD}>Your cart is empty.</p>;

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const form = new FormData(event.currentTarget);
    const values = Object.fromEntries(
      FIELDS.map((f) => [f.name, String(form.get(f.name) ?? "").trim()]),
    ) as Record<FieldName, string>;
    const found: Partial<Record<FieldName, string>> = {};
    for (const f of FIELDS) if (!check(f.name, values[f.name])) found[f.name] = f.error;
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    inFlight.current = true;
    setBusy(true);
    setFailure(null);
    try {
      const res = await fetch("/api/store/orders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          items: (lines ?? []).map((l) => ({ product_id: l.productId, quantity: l.quantity })),
          customer: { ...values, country: "IN" },
        }),
      });
      const data: unknown = await res.json().catch(() => null);
      if (res.status !== 201) {
        setFailure(detailOf(data));
        return;
      }
      saveCart([]);
      router.push(`/orders/${(data as { orderId: string }).orderId}`);
    } catch {
      setFailure(UNREACHABLE);
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate className={`${CARD} flex flex-col gap-4`}>
      {failure && (
        <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">
          {failure}
        </p>
      )}
      {FIELDS.map((f) => (
        <div key={f.name} className="flex flex-col gap-1 text-sm">
          <label htmlFor={`checkout-${f.name}`} className="font-medium">
            {f.label}
          </label>
          <input
            id={`checkout-${f.name}`}
            name={f.name}
            type={f.type}
            autoComplete={f.autoComplete}
            maxLength={f.name === "address_line" ? 300 : 120}
            aria-invalid={Boolean(errors[f.name])}
            aria-describedby={errors[f.name] ? `checkout-${f.name}-error` : undefined}
            className={INPUT}
          />
          {errors[f.name] && (
            <span id={`checkout-${f.name}-error`} className="text-danger">
              {errors[f.name]}
            </span>
          )}
        </div>
      ))}
      <p className="text-sm text-label-2">Delivery in India. You pay on the next page (test mode).</p>
      <div>
        <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
          {busy ? "Placing order…" : "Place order"}
        </button>
      </div>
    </form>
  );
}
