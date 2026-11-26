import { describe, expect, it } from "vitest";

import { isAllowed } from "./allowlist";

const ID = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";

describe("admin allowlist", () => {
  it.each([
    ["GET", "me"],
    ["GET", "products"],
    ["GET", `products/${ID}`],
    ["GET", "orders"],
    ["GET", `orders/${ID}`],
    ["GET", "api-keys"],
    ["POST", "products"],
    ["POST", `orders/${ID}/ship`],
    ["POST", `orders/${ID}/cancel`],
    ["POST", "api-keys"],
    ["PUT", `products/${ID}`],
    ["DELETE", `products/${ID}`],
    ["DELETE", `api-keys/${ID}`],
  ])("allows %s %s", (method, path) => {
    expect(isAllowed(method, path)).toBe(true);
  });

  it.each([
    ["DELETE", `orders/${ID}`],
    ["GET", "admins"],
    ["POST", `products/${ID}`],
    ["GET", "products/../api-keys"],
    ["GET", `products/${ID.toUpperCase()}`],
    ["POST", "login"],
    ["PATCH", `products/${ID}`],
  ])("refuses %s %s", (method, path) => {
    expect(isAllowed(method, path)).toBe(false);
  });
});
