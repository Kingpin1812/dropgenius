import { afterEach, describe, expect, it, vi } from "vitest";

import { callBackend } from "./backend";
import { backendUrl } from "./config";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

function stubFetch(response: Response | Error) {
  const fetchMock = vi.fn(async () => {
    if (response instanceof Error) throw response;
    return response;
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("callBackend", () => {
  it("sends bearer token and JSON body to DROPGENIUS_API_URL + /api/v1 + path", async () => {
    vi.stubEnv("DROPGENIUS_API_URL", "http://127.0.0.1:8010/");
    const fetchMock = stubFetch(Response.json({ id: "r1" }, { status: 202 }));

    const result = await callBackend("research/runs", {
      method: "POST",
      token: "tok-123",
      body: { use_trends: true },
      search: "?limit=5",
    });

    expect(result).toEqual({ status: 202, data: { id: "r1" } });
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8010/api/v1/research/runs?limit=5");
    const headers = init.headers as Record<string, string>;
    expect(headers.Authorization).toBe("Bearer tok-123");
    expect(headers["Content-Type"]).toBe("application/json; charset=utf-8");
    expect(init.body).toBe('{"use_trends":true}');
  });

  it("maps a network error to 503 with the can't-reach message", async () => {
    stubFetch(new TypeError("fetch failed"));
    const result = await callBackend("auth/me", { method: "GET", token: "t" });
    expect(result).toEqual({
      status: 503,
      data: { detail: "Can't reach the DropGenius server. Is it running?" },
    });
  });

  it("tells a slow server apart from one that is not running", async () => {
    // Review finding: while the CPU-only model is busy the API can take tens of seconds;
    // a timeout must not say "Is it running?".
    const timeout = Object.assign(new Error("The operation timed out."), { name: "TimeoutError" });
    stubFetch(timeout);
    expect(await callBackend("research/runs", { method: "GET", token: "t" })).toEqual({
      status: 504,
      data: { detail: "The server is busy and did not answer in time. Still trying…" },
    });
    stubFetch(timeout);
    expect(await callBackend("research/runs", { method: "POST", token: "t", body: {} })).toEqual({
      status: 504,
      data: {
        detail:
          "The server took too long to answer. It may still have done it: check before trying again.",
      },
    });
  });

  it("waits up to 10 minutes for AI drafting, 15 seconds for everything else", async () => {
    // Review finding: the CPU-only model needs about 30 s per channel, so a 15 s limit made
    // "Write drafts with AI" fail every time from the dashboard.
    const spy = vi.spyOn(AbortSignal, "timeout");
    stubFetch(Response.json({ drafts: {}, failed: {} }));
    await callBackend("products/0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f/marketing/generate", {
      method: "POST",
      token: "t",
      body: {},
    });
    stubFetch(Response.json({}));
    await callBackend("products/0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f/marketing/drafts", {
      method: "POST",
      token: "t",
      body: {},
    });
    expect(spy.mock.calls.map((c) => c[0])).toEqual([600_000, 15_000]);
    spy.mockRestore();
  });

  it('maps a non-JSON body to "Unexpected response from the server"', async () => {
    stubFetch(new Response("<html>oops</html>", { status: 502 }));
    const result = await callBackend("auth/me", { method: "GET" });
    expect(result).toEqual({ status: 502, data: { detail: "Unexpected response from the server" } });
  });

  it("rejects a non-http DROPGENIUS_API_URL", () => {
    vi.stubEnv("DROPGENIUS_API_URL", "file:///etc/passwd");
    expect(() => backendUrl()).toThrow("DROPGENIUS_API_URL must be an http(s) URL");
  });
});
