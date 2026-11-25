import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { GET, POST, PUT } from "./[...path]/route";

const ORIGIN = "http://127.0.0.1:3000";
const TOKEN = "cookie-token-xyz";

afterEach(() => vi.unstubAllGlobals());

function call(
  method: "GET" | "POST" | "PUT",
  path: string,
  opts: { origin?: string; cookie?: string | null; headers?: Record<string, string>; body?: string } = {},
) {
  const headers: Record<string, string> = { host: "127.0.0.1:3000", ...opts.headers };
  if (opts.origin) headers.origin = opts.origin;
  if (opts.cookie !== null) headers.cookie = opts.cookie ?? `dg_session=${TOKEN}`;
  const request = new NextRequest(`${ORIGIN}/api/backend/${path}`, {
    method,
    headers,
    body: opts.body,
  });
  const ctx = { params: Promise.resolve({ path: path.split("?")[0].split("/") }) };
  return ({ GET, POST, PUT }[method])(request, ctx);
}

function stubBackend(status = 200, data: unknown = { ok: true }) {
  const fetchMock = vi.fn(async () => Response.json(data, { status }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("backend proxy", () => {
  it("adds bearer from cookie, never forwards the browser's Cookie or Authorization", async () => {
    const fetchMock = stubBackend(200, [{ id: "p1" }]);
    const res = await call("GET", "products", {
      headers: { authorization: "Bearer attacker-token" },
      cookie: `dg_session=${TOKEN}; other=1`,
    });
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual([{ id: "p1" }]);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/\/api\/v1\/products$/);
    const headers = init.headers as Record<string, string>;
    expect(headers.Authorization).toBe(`Bearer ${TOKEN}`);
    expect(Object.keys(headers).map((h) => h.toLowerCase())).not.toContain("cookie");
  });

  it("returns 404 for a path outside the allowlist without calling the backend", async () => {
    const fetchMock = stubBackend();
    const res = await call("GET", "users");
    expect(res.status).toBe(404);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("returns 401 when there is no session cookie", async () => {
    const fetchMock = stubBackend();
    const res = await call("GET", "products", { cookie: null });
    expect(res.status).toBe(401);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refuses cross-origin POST with 403", async () => {
    const fetchMock = stubBackend();
    const res = await call("POST", "research/runs", {
      origin: "https://evil.example.com",
      body: "{}",
    });
    expect(res.status).toBe(403);
    expect(await res.json()).toEqual({ detail: "Cross-site request refused" });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("forwards a same-origin POST body", async () => {
    const fetchMock = stubBackend(202, { id: "r1" });
    const res = await call("POST", "research/runs", {
      origin: ORIGIN,
      body: JSON.stringify({ use_trends: true }),
    });
    expect(res.status).toBe(202);
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(init.method).toBe("POST");
    expect(init.body).toBe('{"use_trends":true}');
  });

  it("refuses a POST body over 16 KiB with 413", async () => {
    const fetchMock = stubBackend();
    const res = await call("POST", "research/runs", {
      origin: ORIGIN,
      body: JSON.stringify({ manual_topics: ["x".repeat(17 * 1024)] }),
    });
    expect(res.status).toBe(413);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("allows a CSV import body up to 240 KiB, but no more", async () => {
    const id = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
    const fetchMock = stubBackend(200, { rows: 1 });
    const ok = await call("POST", `products/${id}/offers/import`, {
      origin: ORIGIN,
      body: JSON.stringify({ csv: "x".repeat(150 * 1024), preview: true }),
    });
    expect(ok.status).toBe(200);
    const tooBig = await call("POST", `products/${id}/offers/import`, {
      origin: ORIGIN,
      body: JSON.stringify({ csv: "x".repeat(250 * 1024), preview: true }),
    });
    expect(tooBig.status).toBe(413);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("forwards a same-origin PUT for pricing settings and refuses a cross-site one", async () => {
    const fetchMock = stubBackend(200, { id: "a1" });
    const ok = await call("PUT", "pricing/assumptions", { origin: ORIGIN, body: '{"currency":"INR"}' });
    expect(ok.status).toBe(200);
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(init.method).toBe("PUT");
    const evil = await call("PUT", "pricing/assumptions", { origin: "https://evil.example.com", body: "{}" });
    expect(evil.status).toBe(403);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("forwards only well-formed product_id and status filters", async () => {
    const fetchMock = stubBackend(200, []);
    const id = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
    await call("GET", `workflows?product_id=${id}&limit=5`);
    await call("GET", "approvals?status=pending");
    await call("GET", "approvals?status=everything&product_id=not-a-uuid");
    const urls = fetchMock.mock.calls.map((c) => String((c as unknown as [string])[0]));
    expect(urls[0]).toMatch(new RegExp(`/workflows\\?limit=5&product_id=${id}$`));
    expect(urls[1]).toMatch(/\/approvals\?status=pending$/);
    expect(urls[2]).toMatch(/\/approvals$/);
  });

  it("clears cookie on backend 401", async () => {
    stubBackend(401, { detail: "Not authenticated" });
    const res = await call("GET", "auth/me");
    expect(res.status).toBe(401);
    expect(res.headers.get("set-cookie") ?? "").toMatch(/dg_session=;/);
  });

  it("drops unknown query params", async () => {
    const fetchMock = stubBackend(200, []);
    await call("GET", "research/runs?limit=5&offset=10&evil=1&role=admin");
    const [url] = fetchMock.mock.calls[0] as unknown as [string];
    expect(url).toMatch(/\/api\/v1\/research\/runs\?limit=5&offset=10$/);
  });
});
