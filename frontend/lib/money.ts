/** Display only: format an exact decimal string with its currency. The frontend never
 * calculates with money; the backend does (Decimal). "Unknown" when either is missing. */
export function formatMoney(amount: string | null, currency: string | null, locale?: string): string {
  if (amount === null || currency === null) return "Unknown";
  try {
    return new Intl.NumberFormat(locale, { style: "currency", currency }).format(Number(amount));
  } catch {
    return `${amount} ${currency}`;
  }
}
