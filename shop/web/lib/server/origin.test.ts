import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";

import { isSameOrigin } from "./origin";

function req(origin?: string) {
  const headers: Record<string, string> = { host: "127.0.0.1:3100" };
  if (origin) headers.origin = origin;
  return new NextRequest("http://127.0.0.1:3100/api/store/orders", { method: "POST", headers });
}

describe("isSameOrigin", () => {
  it("accepts this site only", () => {
    expect(isSameOrigin(req("http://127.0.0.1:3100"))).toBe(true);
    expect(isSameOrigin(req("https://evil.example"))).toBe(false);
    expect(isSameOrigin(req("not a url"))).toBe(false);
    expect(isSameOrigin(req())).toBe(false);
  });
});
