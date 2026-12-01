import { describe, expect, it } from "vitest";

import { isAllowed } from "./allowlist";

const ID = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";

describe("isAllowed", () => {
  it.each([
    ["GET", "auth/me"],
    ["GET", "research/connectors"],
    ["GET", "research/runs"],
    ["GET", `research/runs/${ID}`],
    ["GET", `research/runs/${ID}/candidates`],
    ["GET", `research/candidates/${ID}`],
    ["GET", "products"],
    ["POST", "research/runs"],
    ["POST", `research/candidates/${ID}/shortlist`],
    ["POST", `research/candidates/${ID}/dismiss`],
    ["GET", `products/${ID}`],
    ["GET", `products/${ID}/offers`],
    ["GET", `products/${ID}/comparison`],
    ["GET", `products/${ID}/supplier-leads`],
    ["GET", "suppliers"],
    ["POST", `products/${ID}/offers`],
    ["POST", `products/${ID}/offers/import`],
    ["POST", `offers/${ID}/prefer`],
    ["POST", `suppliers/${ID}/verification`],
    ["GET", "pricing/assumptions"],
    ["PUT", "pricing/assumptions"],
    ["GET", `products/${ID}/validations`],
    ["POST", `products/${ID}/validations`],
    ["POST", `products/${ID}/decision`],
    ["GET", "workflows"],
    ["GET", `workflows/${ID}`],
    ["POST", "workflows/product-pipeline"],
    ["POST", `workflows/${ID}/resume`],
    ["GET", "approvals"],
    ["GET", `approvals/${ID}`],
    ["POST", `approvals/${ID}/decision`],
    ["GET", "store/status"],
    ["GET", `products/${ID}/listing`],
    ["PUT", `products/${ID}/listing`],
    ["POST", `products/${ID}/listing/publish`],
    ["GET", `products/${ID}/marketing`],
    ["GET", `products/${ID}/marketing/ad/history`],
    ["POST", `products/${ID}/marketing/drafts`],
    ["POST", `products/${ID}/marketing/generate`],
    ["POST", `marketing/drafts/${ID}/review`],
  ])("allows %s %s", (method, path) => {
    expect(isAllowed(method, path)).toBe(true);
  });

  it.each([
    ["POST", "auth/login"],
    ["GET", "users"],
    ["POST", "users"],
    ["GET", "research/runs/../users"],
    ["GET", "research/runs/not-a-uuid"],
    ["GET", `research/runs/${ID.toUpperCase()}`],
    ["POST", `research/runs/${ID}`],
    ["GET", `research/candidates/${ID}/shortlist`],
    ["DELETE", "research/runs"],
    ["GET", "research/runs?x=1"],
    ["GET", "/research/runs"],
    ["POST", "products"],
    ["POST", "suppliers"],
    ["GET", `offers/${ID}/prefer`],
    ["POST", `suppliers/${ID}`],
    ["PUT", "products"],
    ["PUT", `suppliers/${ID}/verification`],
    ["POST", "pricing/assumptions"],
    ["GET", `products/${ID}/decision`],
    ["POST", `approvals/${ID}`],
    ["GET", `approvals/${ID}/decision`],
    ["POST", "workflows"],
    ["POST", `products/${ID}/listing`],
    ["PUT", `products/${ID}/listing/publish`],
    ["GET", "store"],
    ["GET", `products/${ID}/marketing/billboard/history`],
    ["POST", `marketing/drafts/${ID}`],
    ["PUT", `products/${ID}/marketing`],
  ])("refuses %s %s", (method, path) => {
    expect(isAllowed(method, path)).toBe(false);
  });
});
