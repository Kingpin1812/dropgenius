import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { POST as login } from "./login/route";
import { POST as logout } from "./logout/route";

const ORIGIN = "http://127.0.0.1:3000";
const TOKEN = "secret-session-token-abc";

afterEach(() => vi.unstubAllGlobals());

function request(path: string, init: { body?: unknown; origin?: string; cookie?: string } = {}) {
  const headers: Record<string, string> = {
    host: "127.0.0.1:3000",
    "content-type": "application/json",
  };
  if (init.origin !== undefined) headers.origin = init.origin;
  if (init.cookie) headers.cookie = init.cookie;
  return new NextRequest(`${ORIGIN}${path}`, {
    method: "POST",
    headers,
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
  });
}

function stubBackend(status: number, data: unknown) {
  const fetchMock = vi.fn(async () => Response.json(data, { status }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("POST /api/auth/login", () => {
  it("sets an httpOnly strict cookie and never returns the token", async () => {
    stubBackend(200, {
      access_token: TOKEN,
      token_type: "bearer",
      expires_at: "2030-01-01T00:00:00Z",
      user: { id: "u1", email: "op@example.com", role: "operator", is_active: true },
    });
    const res = await login(
      request("/api/auth/login", { origin: ORIGIN, body: { email: "op@example.com", password: "pw" } }),
    );

    expect(res.status).toBe(200);
    const cookie = res.headers.get("set-cookie") ?? "";
    expect(cookie).toContain(`dg_session=${TOKEN}`);
    expect(cookie).toContain("HttpOnly");
    expect(cookie.toLowerCase()).toContain("samesite=strict");
    expect(cookie).toContain("Path=/");
    const text = await res.text();
    expect(text).not.toContain(TOKEN);
    expect(JSON.parse(text)).toEqual({
      user: { id: "u1", email: "op@example.com", role: "operator", is_active: true },
    });
  });

  it("marks the cookie Secure only when the site is served over HTTPS", async () => {
    // Live-check finding: a production build over http://127.0.0.1 set Secure, so the
    // cookie was never sent back and every request after login got 401.
    vi.stubEnv("NODE_ENV", "production");
    const ok = {
      access_token: TOKEN,
      expires_at: "2030-01-01T00:00:00Z",
      user: { id: "u1", email: "op@example.com", role: "operator", is_active: true },
    };
    stubBackend(200, ok);
    const overHttp = await login(
      request("/api/auth/login", { origin: ORIGIN, body: { email: "op@example.com", password: "pw" } }),
    );
    expect(overHttp.headers.get("set-cookie")).not.toMatch(/Secure/i);

    stubBackend(200, ok);
    const overHttps = await login(
      new NextRequest("https://dash.example.com/api/auth/login", {
        method: "POST",
        headers: {
          host: "dash.example.com",
          origin: "https://dash.example.com",
          "content-type": "application/json",
        },
        body: JSON.stringify({ email: "op@example.com", password: "pw" }),
      }),
    );
    expect(overHttps.headers.get("set-cookie")).toMatch(/Secure/);
    vi.unstubAllEnvs();
  });

  it.each([
    [401, "Invalid email or password"],
    [429, "Too many login attempts. Try again later."],
  ])("passes through %i details", async (status, detail) => {
    stubBackend(status, { detail });
    const res = await login(
      request("/api/auth/login", { origin: ORIGIN, body: { email: "a@example.com", password: "x" } }),
    );
    expect(res.status).toBe(status);
    expect(await res.json()).toEqual({ detail });
    expect(res.headers.get("set-cookie")).toBeNull();
  });

  it("refuses a cross-site POST without calling the backend", async () => {
    const fetchMock = stubBackend(200, {});
    const res = await login(
      request("/api/auth/login", {
        origin: "https://evil.example.com",
        body: { email: "a@example.com", password: "x" },
      }),
    );
    expect(res.status).toBe(403);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("POST /api/auth/logout", () => {
  it("clears the cookie even when the backend is down", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("fetch failed");
      }),
    );
    const res = await logout(
      request("/api/auth/logout", { origin: ORIGIN, cookie: `dg_session=${TOKEN}` }),
    );
    expect(res.status).toBe(204);
    const cookie = res.headers.get("set-cookie") ?? "";
    expect(cookie).toMatch(/dg_session=;/);
    expect(cookie).toMatch(/Max-Age=0|Expires=Thu, 01 Jan 1970/);
  });

  it("revokes the session on the backend", async () => {
    const fetchMock = stubBackend(204, null);
    await logout(request("/api/auth/logout", { origin: ORIGIN, cookie: `dg_session=${TOKEN}` }));
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/\/api\/v1\/auth\/logout$/);
    expect((init.headers as Record<string, string>).Authorization).toBe(`Bearer ${TOKEN}`);
  });
});
