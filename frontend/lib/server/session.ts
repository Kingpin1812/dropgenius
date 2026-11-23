import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import type { NextRequest } from "next/server";
import { cache } from "react";

import { detailOf, UNREACHABLE } from "@/lib/detail";
import type { User } from "@/lib/types";

import { callBackend } from "./backend";

/** httpOnly cookie holding the backend's opaque session token. */
export const SESSION_COOKIE = "dg_session";

/** Was this request served over HTTPS (directly, or behind a TLS proxy)? */
export function isHttps(request: NextRequest): boolean {
  const forwarded = request.headers.get("x-forwarded-proto")?.split(",")[0]?.trim();
  return request.nextUrl.protocol === "https:" || forwarded === "https";
}

/** `secure` follows the real scheme, not the build mode: a Secure cookie is never sent
 * back over plain http://127.0.0.1, which would break every request after login. */
export function sessionCookieOptions(expires: Date, secure: boolean) {
  return { httpOnly: true, sameSite: "strict" as const, path: "/", secure, expires };
}

export async function getSessionToken(): Promise<string | null> {
  return (await cookies()).get(SESSION_COOKIE)?.value ?? null;
}

/** The logged-in user, or null when there is no valid session. Throws when the backend
 * cannot answer (the page's error boundary then offers a retry). */
// `cache`: the layout and the page both ask; one backend call per request is enough.
export const getCurrentUser = cache(async (): Promise<User | null> => {
  const token = await getSessionToken();
  if (!token) return null;
  const result = await callBackend("auth/me", { method: "GET", token });
  if (result.status === 200) return result.data as User;
  if (result.status === 401) return null;
  throw new Error(detailOf(result.data, UNREACHABLE));
});

export async function requireUser(): Promise<User> {
  const user = await getCurrentUser();
  if (!user) redirect("/login");
  return user;
}
