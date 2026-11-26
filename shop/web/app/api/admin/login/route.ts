import { NextResponse, type NextRequest } from "next/server";

import { detailOf, UNREACHABLE } from "@/lib/detail";
import { callShop } from "@/lib/server/api";
import { cookieOptions, isHttps } from "@/lib/server/cookies";
import { isSameOrigin } from "@/lib/server/origin";
import { ADMIN_COOKIE } from "@/lib/server/session";

/** Log in; the token goes into an httpOnly cookie, never into the page. */
export async function POST(request: NextRequest) {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Refused: request from another site" }, { status: 403 });
  }
  const body = (await request.json().catch(() => null)) as Record<string, unknown> | null;
  const email = body?.email;
  const password = body?.password;
  if (typeof email !== "string" || typeof password !== "string") {
    return NextResponse.json({ detail: "Enter your email and password." }, { status: 422 });
  }
  const result = await callShop("admin/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  if (result.status === 0) return NextResponse.json({ detail: UNREACHABLE }, { status: 503 });
  const data = result.data as { token?: unknown; expires_at?: unknown } | null;
  if (result.status !== 200 || typeof data?.token !== "string" || typeof data.expires_at !== "string") {
    return NextResponse.json({ detail: detailOf(result.data, "Wrong email or password") }, { status: result.status === 200 ? 502 : result.status });
  }
  const seconds = Math.max(0, Math.floor((Date.parse(data.expires_at) - Date.now()) / 1000));
  const response = NextResponse.json({ ok: true });
  response.cookies.set(ADMIN_COOKIE, data.token, cookieOptions(isHttps(request), seconds));
  return response;
}
