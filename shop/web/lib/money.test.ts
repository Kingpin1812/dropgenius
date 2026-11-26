import { describe, expect, it } from "vitest";

import { formatPrice, sumPrices } from "./money";

describe("money", () => {
  it("formats a string amount in the shop currency", () => {
    expect(formatPrice("1998.00", "INR")).toContain("1,998.00");
  });

  it("adds prices in whole paise, never with float drift", () => {
    expect(sumPrices([{ price: "0.10", quantity: 1 }, { price: "0.20", quantity: 1 }])).toBe("0.30");
    expect(sumPrices([{ price: "999.00", quantity: 3 }])).toBe("2997.00");
    expect(sumPrices([])).toBe("0.00");
  });
});
