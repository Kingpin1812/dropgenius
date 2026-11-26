/** The cart lives in this browser only (localStorage): product ids and quantities, never
 * prices. The shop checks every product, price and stock when the order is placed. */

export type CartLine = { productId: string; quantity: number };

export const CART_KEY = "dropshop_cart";
export const CART_EVENT = "dropshop-cart";
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const MAX_QUANTITY = 10;

function clamp(quantity: number): number {
  return Math.min(MAX_QUANTITY, Math.max(1, Math.trunc(quantity) || 1));
}

export function addToCart(lines: CartLine[], productId: string, quantity: number): CartLine[] {
  const existing = lines.find((l) => l.productId === productId);
  if (!existing) return [...lines, { productId, quantity: clamp(quantity) }];
  return lines.map((l) =>
    l.productId === productId ? { productId, quantity: clamp(l.quantity + quantity) } : l,
  );
}

export function setQuantity(lines: CartLine[], productId: string, quantity: number): CartLine[] {
  return lines.map((l) => (l.productId === productId ? { productId, quantity: clamp(quantity) } : l));
}

export function removeLine(lines: CartLine[], productId: string): CartLine[] {
  return lines.filter((l) => l.productId !== productId);
}

export function cartCount(lines: CartLine[]): number {
  return lines.reduce((n, l) => n + l.quantity, 0);
}

export function loadCart(): CartLine[] {
  try {
    return parseCart(window.localStorage.getItem(CART_KEY) ?? "[]");
  } catch {
    return [];
  }
}

/** Saved cart text -> valid lines only (unknown ids dropped, quantities clamped). */
export function parseCart(raw: string): CartLine[] {
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter(
        (l): l is CartLine =>
          typeof l === "object" &&
          l !== null &&
          typeof (l as CartLine).productId === "string" &&
          UUID.test((l as CartLine).productId) &&
          typeof (l as CartLine).quantity === "number",
      )
      .map((l) => ({ productId: l.productId, quantity: clamp(l.quantity) }));
  } catch {
    return [];
  }
}

export function saveCart(lines: CartLine[]): void {
  try {
    window.localStorage.setItem(CART_KEY, JSON.stringify(lines));
    window.dispatchEvent(new Event(CART_EVENT));
  } catch {
    // Private mode or storage blocked: the cart simply is not kept.
  }
}
