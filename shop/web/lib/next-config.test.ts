import { describe, expect, it } from "vitest";

import nextConfig from "../next.config";

describe("next.config", () => {
  it("keeps the dev-only indicator away from the admin sidebar's Log out link (bottom-left)", () => {
    expect(nextConfig.devIndicators).toEqual({ position: "bottom-right" });
  });

  it("still sends the security headers on every page", async () => {
    const rules = await nextConfig.headers!();
    const keys = rules[0].headers.map((h) => h.key);
    expect(rules[0].source).toBe("/(.*)");
    expect(keys).toEqual(["X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy"]);
  });
});
