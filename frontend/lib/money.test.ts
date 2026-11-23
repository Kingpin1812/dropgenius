import { describe, expect, it } from "vitest";

import { formatMoney } from "./money";

describe("formatMoney", () => {
  it('says "Unknown" when the amount or currency is missing', () => {
    expect(formatMoney(null, "INR")).toBe("Unknown");
    expect(formatMoney("10.00", null)).toBe("Unknown");
  });

  it("formats with the currency", () => {
    expect(formatMoney("1299.50", "INR", "en-IN")).toMatch(/1,299\.50/);
    expect(formatMoney("2.00", "USD", "en-US")).toBe("$2.00");
  });

  it("falls back to plain text for a code the browser does not know", () => {
    expect(formatMoney("5.00", "ZZZ1")).toBe("5.00 ZZZ1");
  });
});
