// Percent <-> rate conversion done on the digits, never with floating-point maths:
// "5.25" (%) becomes exactly "0.0525". Rates have at most 4 decimals (Numeric(6,4)).

const PERCENT = /^(\d{1,3})(?:\.(\d{1,2}))?$/;

function trimZeros(intPart: string, frac: string): string {
  const i = intPart.replace(/^0+(?=\d)/, "");
  const f = frac.replace(/0+$/, "");
  return f ? `${i}.${f}` : i;
}

/** "18" -> "0.18"; blank -> null (unknown). Throws for anything that is not a plain
 * percentage from 0 to 100 with at most 2 decimals. */
export function percentToRate(input: string): string | null {
  const text = input.trim();
  if (text === "") return null;
  const match = PERCENT.exec(text);
  if (!match) throw new Error("Use a percentage like 18 or 5.25");
  const digits = match[1] + (match[2] ?? "").padEnd(2, "0"); // percent x 100, as digits
  if (Number(match[1]) > 100 || (Number(match[1]) === 100 && /[1-9]/.test(match[2] ?? ""))) {
    throw new Error("Use a percentage from 0 to 100");
  }
  // rate = digits / 10000
  const padded = digits.padStart(5, "0");
  return trimZeros(padded.slice(0, -4), padded.slice(-4));
}

/** "0.1800" -> "18"; null -> "" (shown as an empty field). */
export function rateToPercent(rate: string | null): string {
  if (rate === null) return "";
  const [intPart, frac = ""] = rate.split(".");
  const digits = (intPart + frac.padEnd(4, "0").slice(0, 4)).replace(/^0+(?=\d)/, "");
  const padded = digits.padStart(3, "0"); // percent = digits / 100
  return trimZeros(padded.slice(0, -2), padded.slice(-2));
}
