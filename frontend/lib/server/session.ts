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

export type SessionState =
  | { kind: "user"; user: User }
  | { kind: "anonymous" }
  | { kind: "down"; message: string };

/** Who is logged in, without throwing: "down" means the backend could not answer.
 * `cache`: the layout and the page both ask; one backend call per request is enough. */
export const getSessionState = cache(async (): Promise<SessionState> => {
  const token = await getSessionToken();
  if (!token) return { kind: "anonymous" };
  const result = await callBackend("auth/me", { method: "GET", token });
  if (result.status === 200) return { kind: "user", user: result.data as User };
  if (result.status === 401) return { kind: "anonymous" };
  return { kind: "down", message: detailOf(result.data, UNREACHABLE) };
});

/** The logged-in user, or null. Throws when the backend cannot answer. */
export async function getCurrentUser(): Promise<User | null> {
  const state = await getSessionState();
  if (state.kind === "down") throw new Error(state.message);
  return state.kind === "user" ? state.user : null;
}

export async function requireUser(): Promise<User> {
  const user = await getCurrentUser();
  if (!user) redirect("/login");
  return user;
}
