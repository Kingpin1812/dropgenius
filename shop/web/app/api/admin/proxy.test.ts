import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DELETE, GET, POST } from "./[...path]/route";

const SITE = "http://127.0.0.1:3100";

afterEach(() => vi.unstubAllGlobals());

function call(
  method: "GET" | "POST" | "DELETE",
  path: string,
  opts: { origin?: string; cookie?: string | null; body?: string } = {},
) {
  const headers: Record<string, string> = { host: "127.0.0.1:3100" };
  if (opts.origin) headers.origin = opts.origin;
  if (opts.cookie !== null) headers.cookie = opts.cookie ?? "ds_admin=admin-token";
  const request = new NextRequest(`${SITE}/api/admin/${path}`, { method, headers, body: opts.body });
  const ctx = { params: Promise.resolve({ path: path.split("?")[0].split("/") }) };
  return { GET, POST, DELETE }[method](request, ctx);
}

function stubShop(status = 200, data: unknown = []) {
  const fetchMock = vi.fn(async () =>
    status === 204 ? new Response(null, { status }) : Response.json(data, { status }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("admin proxy", () => {
  it("adds the admin token from the cookie", async () => {
    const fetchMock = stubShop(200, [{ id: "p1" }]);
    const res = await call("GET", "products");
    expect(res.status).toBe(200);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8020/api/v1/admin/products");
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer admin-token");
  });

  it("without the cookie it is 401 and the shop is not called", async () => {
    const fetchMock = stubShop();
    expect((await call("GET", "products", { cookie: null })).status).toBe(401);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refuses a write from another site", async () => {
    const fetchMock = stubShop();
    const res = await call("POST", "products", { origin: "https://evil.example", body: "{}" });
    expect(res.status).toBe(403);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refuses paths outside the allowlist", async () => {
    const fetchMock = stubShop();
    expect((await call("GET", "admins")).status).toBe(404);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("forwards only well-formed filters", async () => {
    const fetchMock = stubShop();
    await call("GET", "products?status=published&q=fan&limit=5");
    await call("GET", "orders?status=everything&q=" + "x".repeat(101));
    const urls = fetchMock.mock.calls.map((c) => String((c as unknown as [string])[0]));
    expect(urls[0]).toBe("http://127.0.0.1:8020/api/v1/admin/products?limit=5&status=published&q=fan");
    expect(urls[1]).toBe("http://127.0.0.1:8020/api/v1/admin/orders");
  });

  it("a shop 401 clears the admin cookie", async () => {
    stubShop(401, { detail: "Not authenticated" });
    const res = await call("GET", "products");
    expect(res.status).toBe(401);
    expect(res.headers.get("set-cookie") ?? "").toMatch(/ds_admin=;/);
  });

  it("passes 204 through for a delete", async () => {
    stubShop(204);
    const res = await call("DELETE", "products/0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f", {
      origin: SITE,
    });
    expect(res.status).toBe(204);
  });
});
