import "server-only";

const DEFAULT_URL = "http://127.0.0.1:8020";
const TIMEOUT_MS = 10_000;

/** The DropShop API base URL (server-only; never sent to the browser). */
export function shopUrl(): string {
  const raw = process.env.DROPSHOP_API_URL || DEFAULT_URL;
  const url = new URL(raw);
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new Error("DROPSHOP_API_URL must be an http(s) URL");
  }
  return raw.replace(/\/+$/, "");
}

export type ShopResult = { status: number; data: unknown };

/** Call the API from the server. status 0 means it could not be reached. */
export async function callShop(
  path: string,
  opts: {
    method?: string;
    token?: string;
    orderToken?: string;
    body?: string;
    /** The shopper's address, so the shop's per-shopper limits see the real client. */
    forwardedFor?: string;
  } = {},
): Promise<ShopResult> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (opts.token) headers.Authorization = `Bearer ${opts.token}`;
  if (opts.orderToken) headers["X-Order-Token"] = opts.orderToken;
  if (opts.forwardedFor) headers["X-Forwarded-For"] = opts.forwardedFor;
  try {
    const res = await fetch(`${shopUrl()}/api/v1/${path}`, {
      method: opts.method ?? "GET",
      headers,
      body: opts.body,
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    const text = await res.text();
    let data: unknown = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = null;
    }
    return { status: res.status, data };
  } catch {
    return { status: 0, data: null };
  }
}
