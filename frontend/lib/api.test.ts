// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiGet, apiPost, navigation } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("browser API client", () => {
  it("calls the same-origin proxy and returns the JSON", async () => {
    const fetchMock = vi.fn(async () => Response.json([{ id: "r1" }]));
    vi.stubGlobal("fetch", fetchMock);
    await expect(apiGet("research/runs")).resolves.toEqual([{ id: "r1" }]);
    const [url] = fetchMock.mock.calls[0] as unknown as [string];
    expect(url).toBe("/api/backend/research/runs");
  });

  it("redirects to /login?expired=1 on 401", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Response.json({ detail: "x" }, { status: 401 })));
    const toLogin = vi.spyOn(navigation, "toLogin").mockImplementation(() => {});
    await expect(apiGet("auth/me")).rejects.toMatchObject({ status: 401 });
    expect(toLogin).toHaveBeenCalledOnce();
  });

  it("uses backend detail as message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json({ detail: "A research run is already in progress." }, { status: 409 }),
      ),
    );
    const error = await apiPost("research/runs", {}).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 409, message: "A research run is already in progress." });
  });

  it("falls back to a generic message when detail is not text", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json({ detail: [{ msg: "bad" }] }, { status: 422 })),
    );
    await expect(apiPost("research/runs", {})).rejects.toMatchObject({
      message: "Something went wrong (HTTP 422)",
    });
  });

  it("maps a network failure to the can't-reach message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }),
    );
    await expect(apiGet("products")).rejects.toMatchObject({
      status: 503,
      message: "Can't reach the DropGenius server. Is it running?",
    });
  });
});
