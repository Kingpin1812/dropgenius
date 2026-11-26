// Browser-side admin client: every call goes to this site's proxy (/api/admin/...), which
// adds the session token on the server.

import { detailOf, UNREACHABLE } from "./detail";

export class AdminError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly data: unknown = null,
  ) {
    super(message);
    this.name = "AdminError";
  }
}

/** Indirection so tests can observe it (jsdom cannot navigate). */
export const navigation = {
  toLogin(): void {
    // A full page load on purpose: it drops every piece of client state from the ended
    // session (this runs outside React, so the router is not available here).
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign("/admin/login?expired=1");
  },
};

export async function adminCall<T>(
  method: "GET" | "POST" | "PUT" | "DELETE",
  path: string,
  body?: unknown,
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/admin/${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new AdminError(503, UNREACHABLE);
  }
  const data: unknown = res.status === 204 ? null : await res.json().catch(() => null);
  if (res.status === 401) {
    navigation.toLogin();
    throw new AdminError(401, "Your session ended. Please log in again.");
  }
  if (!res.ok) throw new AdminError(res.status, detailOf(data), data);
  return data as T;
}
