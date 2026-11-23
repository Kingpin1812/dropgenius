import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { detailOf, UNREACHABLE } from "@/lib/detail";
import type { User } from "@/lib/types";

import { callBackend } from "./backend";

/** httpOnly cookie holding the backend's opaque session token. */
export const SESSION_COOKIE = "dg_session";

export function sessionCookieOptions(expires: Date) {
  return {
    httpOnly: true,
    sameSite: "strict" as const,
    path: "/",
    secure: process.env.NODE_ENV === "production",
    expires,
  };
}

export async function getSessionToken(): Promise<string | null> {
  return (await cookies()).get(SESSION_COOKIE)?.value ?? null;
}

/** The logged-in user, or null when there is no valid session. Throws when the backend
 * cannot answer (the page's error boundary then offers a retry). */
export async function getCurrentUser(): Promise<User | null> {
  const token = await getSessionToken();
  if (!token) return null;
  const result = await callBackend("auth/me", { method: "GET", token });
  if (result.status === 200) return result.data as User;
  if (result.status === 401) return null;
  throw new Error(detailOf(result.data, UNREACHABLE));
}

export async function requireUser(): Promise<User> {
  const user = await getCurrentUser();
  if (!user) redirect("/login");
  return user;
}
