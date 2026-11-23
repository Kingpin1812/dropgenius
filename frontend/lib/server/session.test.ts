import { afterEach, describe, expect, it, vi } from "vitest";

const jar = vi.hoisted(() => ({ token: "tok" as string | null }));
vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) => (name === "dg_session" && jar.token ? { value: jar.token } : undefined),
  }),
}));

import { getSessionState } from "./session";

afterEach(() => {
  vi.unstubAllGlobals();
  jar.token = "tok";
});

describe("getSessionState", () => {
  it("is 'down' when the backend cannot be reached (layout shows retry, not a crash)", async () => {
    // Review finding: the (app) layout threw on a full page load with the backend off,
    // and (app)/error.tsx does not wrap its own layout, so Next's generic page showed.
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("fetch failed");
      }),
    );
    expect(await getSessionState()).toEqual({
      kind: "down",
      message: "Can't reach the DropGenius server. Is it running?",
    });
  });

  it("is 'anonymous' without a cookie, without calling the backend", async () => {
    jar.token = null;
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    expect(await getSessionState()).toEqual({ kind: "anonymous" });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("is 'anonymous' when the backend rejects the token", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Response.json({ detail: "x" }, { status: 401 })));
    expect(await getSessionState()).toEqual({ kind: "anonymous" });
  });

  it("is 'user' for a valid session", async () => {
    const user = { id: "u1", email: "a@example.com", role: "admin", is_active: true };
    vi.stubGlobal("fetch", vi.fn(async () => Response.json(user)));
    expect(await getSessionState()).toEqual({ kind: "user", user });
  });
});
