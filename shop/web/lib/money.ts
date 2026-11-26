/** Format a money string from the API ("1998.00") in the shop currency. */
export function formatPrice(amount: string, currency: string): string {
  const value = Number(amount);
  if (!Number.isFinite(value)) return amount;
  try {
    return new Intl.NumberFormat("en-IN", { style: "currency", currency }).format(value);
  } catch {
    return `${amount} ${currency}`;
  }
}

function toPaise(price: string): number {
  const [whole, fraction = ""] = price.split(".");
  return Number(whole) * 100 + Number((fraction + "00").slice(0, 2));
}

/** An estimated subtotal, added in whole paise (no float drift). The real total always
 * comes from the shop when the order is placed. */
export function sumPrices(lines: { price: string; quantity: number }[]): string {
  const paise = lines.reduce((sum, line) => sum + toPaise(line.price) * line.quantity, 0);
  return `${Math.floor(paise / 100)}.${String(paise % 100).padStart(2, "0")}`;
}
