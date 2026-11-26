"use client";

import { useMemo, useSyncExternalStore } from "react";

import { CART_EVENT, CART_KEY, type CartLine, parseCart } from "./cart";

function subscribe(onChange: () => void): () => void {
  window.addEventListener(CART_EVENT, onChange);
  window.addEventListener("storage", onChange); // another tab changed it
  return () => {
    window.removeEventListener(CART_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

function snapshot(): string {
  try {
    return window.localStorage.getItem(CART_KEY) ?? "[]";
  } catch {
    return "[]";
  }
}

/** The cart, kept in sync with localStorage. null while rendering on the server (the cart
 * exists only in the browser), so the first server HTML never shows a wrong cart. */
export function useCart(): CartLine[] | null {
  const raw = useSyncExternalStore(subscribe, snapshot, () => null);
  return useMemo(() => (raw === null ? null : parseCart(raw)), [raw]);
}
