// Browser-side API client. Every call goes to this site's own proxy
// (/api/backend/...), which adds the session token on the server.

import { detailOf, UNREACHABLE } from "./detail";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Indirection so tests can observe the redirect (jsdom cannot navigate). */
export const navigation = {
  toLogin(): void {
    // A full page load on purpose: it drops every piece of client state from the ended
    // session. (This runs outside React, so the router is not available here.)
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign("/login?expired=1");
  },
};

async function request<T>(method: "GET" | "POST" | "PUT", path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/backend/${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new ApiError(503, UNREACHABLE);
  }
  const data: unknown = response.status === 204 ? null : await response.json().catch(() => null);
  if (response.status === 401) {
    navigation.toLogin();
    throw new ApiError(401, "Your session ended. Please log in again.");
  }
  if (!response.ok) {
    throw new ApiError(
      response.status,
      detailOf(data, `Something went wrong (HTTP ${response.status})`),
    );
  }
  return data as T;
}

export function apiGet<T>(path: string): Promise<T> {
  return request<T>("GET", path);
}

export function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return request<T>("POST", path, body);
}

export function apiPut<T>(path: string, body: unknown): Promise<T> {
  return request<T>("PUT", path, body);
}
