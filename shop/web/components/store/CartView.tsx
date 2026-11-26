"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { type CartLine, removeLine, saveCart, setQuantity } from "@/lib/cart";
import { detailOf, UNREACHABLE } from "@/lib/detail";
import { formatPrice, sumPrices } from "@/lib/money";
import type { StoreProduct } from "@/lib/types";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, CARD, INPUT } from "@/lib/ui";
import { useCart } from "@/lib/useCart";

/** The cart with current prices. Products no longer for sale are shown and left out of the
 * subtotal; the shop checks everything again when the order is placed. */
export function CartView() {
  const lines = useCart();
  const [products, setProducts] = useState<Map<string, StoreProduct> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/store/products")
      .then(async (res) => {
        const data: unknown = await res.json().catch(() => null);
        if (!res.ok) throw new Error(detailOf(data, UNREACHABLE));
        setProducts(new Map((data as StoreProduct[]).map((p) => [p.id, p])));
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : UNREACHABLE));
  }, []);

  function update(next: CartLine[]) {
    saveCart(next); // useCart picks up the change
  }

  if (lines === null) return null;
  if (lines.length === 0) {
    return (
      <p className={CARD}>
        Your cart is empty. <Link href="/" className="font-medium underline underline-offset-2">Browse products</Link>
      </p>
    );
  }
  if (error) return <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>;
  if (!products) return <p className="text-sm text-stone-500">Loading your cart…</p>;

  const available = lines.filter((l) => products.has(l.productId));
  const currency = available[0] ? products.get(available[0].productId)!.currency : "INR";
  const subtotal = sumPrices(
    available.map((l) => ({ price: products.get(l.productId)!.price, quantity: l.quantity })),
  );

  return (
    <div className="flex flex-col gap-4">
      <ul className="flex flex-col gap-3">
        {lines.map((line) => {
          const p = products.get(line.productId);
          return (
            <li key={line.productId} className={`${CARD} flex flex-wrap items-center justify-between gap-3`}>
              <div className="min-w-0">
                <p className="font-medium [overflow-wrap:anywhere]">{p ? p.name : "No longer available"}</p>
                {p && <p className="text-sm text-stone-600">{formatPrice(p.price, p.currency)} each</p>}
              </div>
              <div className="flex items-center gap-2">
                {p && (
                  <label className="text-sm">
                    <span className="sr-only">Quantity for {p.name}</span>
                    <select
                      value={line.quantity}
                      onChange={(e) => update(setQuantity(lines, line.productId, Number(e.target.value)))}
                      className={INPUT}
                    >
                      {Array.from({ length: Math.max(1, Math.min(10, p.stock)) }, (_, i) => i + 1).map((n) => (
                        <option key={n} value={n}>{n}</option>
                      ))}
                    </select>
                  </label>
                )}
                <button type="button" className={BUTTON_SECONDARY} onClick={() => update(removeLine(lines, line.productId))}>
                  Remove
                </button>
              </div>
            </li>
          );
        })}
      </ul>
      <p className="text-lg font-semibold">Estimated subtotal: {formatPrice(subtotal, currency)}</p>
      <p className="text-sm text-stone-600">The final total is confirmed when you place the order.</p>
      {available.length > 0 && (
        <div>
          <Link href="/checkout" className={BUTTON_PRIMARY}>Checkout</Link>
        </div>
      )}
    </div>
  );
}
