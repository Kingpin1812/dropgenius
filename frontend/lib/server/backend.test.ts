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
