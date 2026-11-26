import { NextResponse, type NextRequest } from "next/server";

import { callShop } from "@/lib/server/api";
import { cookieOptions, isHttps } from "@/lib/server/cookies";
import { isSameOrigin } from "@/lib/server/origin";
import { ADMIN_COOKIE } from "@/lib/server/session";

/** End the session in the shop API too (a real revocation), then forget the cookie. */
export async function POST(request: NextRequest) {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Refused: request from another site" }, { status: 403 });
  }
  const token = request.cookies.get(ADMIN_COOKIE)?.value;
  if (token) await callShop("admin/logout", { method: "POST", token });
  const response = NextResponse.json({ ok: true });
  response.cookies.set(ADMIN_COOKIE, "", cookieOptions(isHttps(request), 0));
  return response;
}
