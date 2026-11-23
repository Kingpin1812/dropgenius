import { NextResponse, type NextRequest } from "next/server";

import { callBackend } from "@/lib/server/backend";
import { isSameOrigin } from "@/lib/server/origin";
import { isHttps, SESSION_COOKIE, sessionCookieOptions } from "@/lib/server/session";

/** Revoke the session on the backend (best effort) and always clear the cookie. */
export async function POST(request: NextRequest) {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Cross-site request refused" }, { status: 403 });
  }
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  if (token) await callBackend("auth/logout", { method: "POST", token }); // never throws
  const response = new NextResponse(null, { status: 204 });
  response.cookies.set(SESSION_COOKIE, "", { ...sessionCookieOptions(new Date(0), isHttps(request)), maxAge: 0 });
  return response;
}
