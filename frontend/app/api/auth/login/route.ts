import { NextResponse, type NextRequest } from "next/server";

import { detailOf } from "@/lib/detail";
import { callBackend } from "@/lib/server/backend";
import { isSameOrigin } from "@/lib/server/origin";
import { isHttps, SESSION_COOKIE, sessionCookieOptions } from "@/lib/server/session";

type LoginOk = { access_token: string; expires_at: string; user: unknown };

function isLoginOk(data: unknown): data is LoginOk {
  const d = data as Partial<LoginOk> | null;
  return !!d && typeof d.access_token === "string" && typeof d.expires_at === "string";
}

/** Log in through the backend; keep the token in an httpOnly cookie, never in the body. */
export async function POST(request: NextRequest) {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Cross-site request refused" }, { status: 403 });
  }
  const body = (await request.json().catch(() => null)) as Record<string, unknown> | null;
  const email = body?.email;
  const password = body?.password;
  if (typeof email !== "string" || typeof password !== "string") {
    return NextResponse.json({ detail: "Enter your email and password." }, { status: 422 });
  }

  const result = await callBackend("auth/login", { method: "POST", body: { email, password } });
  if (result.status !== 200 || !isLoginOk(result.data)) {
    const status = result.status === 200 ? 502 : result.status;
    const detail = detailOf(result.data, "Enter a valid email address and password.");
    return NextResponse.json({ detail }, { status });
  }

  const response = NextResponse.json({ user: result.data.user });
  response.cookies.set(
    SESSION_COOKIE,
    result.data.access_token,
    sessionCookieOptions(new Date(result.data.expires_at), isHttps(request)),
  );
  return response;
}
