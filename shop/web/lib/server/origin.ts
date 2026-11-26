import "server-only";

import type { NextRequest } from "next/server";

/**
 * CSRF defence for state-changing requests, on top of the SameSite=Strict cookie:
 * the browser's Origin header must name this same site. A missing Origin is refused
 * (fail closed); browsers always send it on POST.
 */
export function isSameOrigin(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return false;
  const host = request.headers.get("host") ?? request.nextUrl.host;
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}
