import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { POST as payPOST } from "./[id]/pay/route";
import { POST } from "./route";

const SITE = "http://127.0.0.1:3100";
const OID = "22222222-3333-4444-8555-666666666666";
const BODY = JSON.stringify({ items: [{ product_id: OID, quantity: 1 }], customer: {} });

afterEach(() => vi.unstubAllGlobals());

function request(url: string, opts: { origin?: string | null; cookie?: string; body?: string } = {}) {
  const headers: Record<string, string> = { host: "127.0.0.1:3100" };
  if (opts.origin !== null) headers.origin = opts.origin ?? SITE;
  if (opts.cookie) headers.cookie = opts.cookie;
  return new NextRequest(url, { method: "POST", headers, body: opts.body ?? BODY });
}

function stubShop(status: number, data: unknown) {
  const fetchMock = vi.fn(async () => Response.json(data, { status }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("POST /api/store/orders", () => {
  it("refuses a missing or foreign Origin without calling the shop", async () => {
    const fetchMock = stubShop(201, {});
    for (const origin of [null, "https://evil.example"]) {
      const res = await POST(request(`${SITE}/api/store/orders`, { origin }));
      expect(res.status).toBe(403);
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("keeps the order token in an httpOnly cookie, never in the response", async () => {
    stubShop(201, { order: { id: OID, status: "pending" }, token: "secret-order-token" });
    const res = await POST(request(`${SITE}/api/store/orders`));
    expect(res.status).toBe(201);
    const body = await res.json();
    expect(body).toEqual({ orderId: OID });
    expect(JSON.stringify(body)).not.toContain("secret-order-token");
    const cookie = res.headers.get("set-cookie") ?? "";
    expect(cookie).toContain(`ds_order_${OID}=secret-order-token`);
    expect(cookie.toLowerCase()).toContain("httponly");
    expect(cookie.toLowerCase()).toContain("samesite=strict");
  });

  it("forwards the shopper's address, so the shop limits each shopper, not everyone", async () => {
    const fetchMock = stubShop(201, { order: { id: OID }, token: "t" });
    const req = request(`${SITE}/api/store/orders`);
    req.headers.set("x-forwarded-for", "203.0.113.7");
    await POST(req);
    const init = (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1];
    expect((init.headers as Record<string, string>)["X-Forwarded-For"]).toBe("203.0.113.7");
  });

  it("passes the shop's message through on 409", async () => {
    const detail = { code: "out_of_stock", message: "Only 1 left of Neck fan" };
    stubShop(409, { detail });
    const res = await POST(request(`${SITE}/api/store/orders`));
    expect(res.status).toBe(409);
    expect(await res.json()).toEqual({ detail: "Only 1 left of Neck fan" });
  });

  it("refuses a body over 16 KiB", async () => {
    const fetchMock = stubShop(201, {});
    const res = await POST(request(`${SITE}/api/store/orders`, { body: "x".repeat(17 * 1024) }));
    expect(res.status).toBe(413);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("says when the shop is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("fetch failed"); }));
    const res = await POST(request(`${SITE}/api/store/orders`));
    expect(res.status).toBe(503);
  });
});

describe("POST /api/store/orders/[id]/pay", () => {
  const ctx = { params: Promise.resolve({ id: OID }) };

  it("sends the token from the cookie as X-Order-Token", async () => {
    const fetchMock = stubShop(200, { id: OID, status: "paid" });
    const res = await payPOST(
      request(`${SITE}/api/store/orders/${OID}/pay`, { cookie: `ds_order_${OID}=tok-123` }),
      ctx,
    );
    expect(res.status).toBe(200);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe(`http://127.0.0.1:8020/api/v1/store/orders/${OID}/pay`);
    expect((init.headers as Record<string, string>)["X-Order-Token"]).toBe("tok-123");
  });

  it("without the cookie it is 404 and the shop is not called", async () => {
    const fetchMock = stubShop(200, {});
    const res = await payPOST(request(`${SITE}/api/store/orders/${OID}/pay`), ctx);
    expect(res.status).toBe(404);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refuses a bad order id", async () => {
    const res = await payPOST(request(`${SITE}/api/store/orders/x/pay`), {
      params: Promise.resolve({ id: "../admin" }),
    });
    expect(res.status).toBe(404);
  });
});
