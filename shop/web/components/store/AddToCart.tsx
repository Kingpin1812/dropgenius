"use client";

import Link from "next/link";
import { useState } from "react";

import { addToCart, loadCart, saveCart } from "@/lib/cart";
import { BUTTON_PRIMARY, INPUT } from "@/lib/ui";

export function AddToCart({ productId, stock }: { productId: string; stock: number }) {
  const [quantity, setQuantity] = useState(1);
  const [added, setAdded] = useState(false);
  if (stock <= 0) return <p className="font-medium text-stone-600">Sold out</p>;
  const max = Math.min(10, stock);

  return (
    <div className="flex flex-wrap items-end gap-3">
      <label className="flex flex-col gap-1 text-sm font-medium">
        Quantity
        <select
          value={quantity}
          onChange={(e) => setQuantity(Number(e.target.value))}
          className={INPUT}
        >
          {Array.from({ length: max }, (_, i) => i + 1).map((n) => (
            <option key={n} value={n}>
              {n}
            </option>
          ))}
        </select>
      </label>
      <button
        type="button"
        className={BUTTON_PRIMARY}
        onClick={() => {
          saveCart(addToCart(loadCart(), productId, quantity));
          setAdded(true);
        }}
      >
        Add to cart
      </button>
      {added && (
        <p role="status" className="text-sm">
          Added. <Link href="/cart" className="font-medium underline underline-offset-2">View cart</Link>
        </p>
      )}
    </div>
  );
}
