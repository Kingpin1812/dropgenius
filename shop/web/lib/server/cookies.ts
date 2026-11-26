import "server-only";

import type { NextRequest } from "next/server";

export const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
export const MAX_BODY = 16 * 1024;
const ORDER_COOKIE_DAYS = 30;

/** The cookie that holds one order's token: httpOnly, so page scripts never see it. */
export function orderCookieName(orderId: string): string {
  return `ds_order_${orderId}`;
}

/** Was this request served over HTTPS (directly, or behind a TLS proxy)? */
export function isHttps(request: NextRequest): boolean {
  const forwarded = request.headers.get("x-forwarded-proto")?.split(",")[0]?.trim();
  return request.nextUrl.protocol === "https:" || forwarded === "https";
}

/** `secure` follows the real scheme: a Secure cookie is never sent back over plain
 * http://127.0.0.1, which would break the next request. */
export function cookieOptions(secure: boolean, maxAgeSeconds: number) {
  return { httpOnly: true, sameSite: "strict" as const, path: "/", secure, maxAge: maxAgeSeconds };
}

export const ORDER_COOKIE_SECONDS = ORDER_COOKIE_DAYS * 24 * 60 * 60;
