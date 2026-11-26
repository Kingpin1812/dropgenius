import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";

import { callShop } from "./api";

/** httpOnly cookie holding the shop admin session token. */
export const ADMIN_COOKIE = "ds_admin";

export type AdminState = { kind: "admin"; email: string } | { kind: "anonymous" } | { kind: "down" };

/** Who is logged in (one API call per request). */
export const getAdminState = cache(async (): Promise<AdminState> => {
  const token = (await cookies()).get(ADMIN_COOKIE)?.value;
  if (!token) return { kind: "anonymous" };
  const result = await callShop("admin/me", { token });
  if (result.status === 200) return { kind: "admin", email: String((result.data as { email: string }).email) };
  if (result.status === 401) return { kind: "anonymous" };
  return { kind: "down" };
});

export async function requireAdmin(): Promise<AdminState> {
  const state = await getAdminState();
  if (state.kind === "anonymous") redirect("/admin/login");
  return state;
}

export async function adminToken(): Promise<string> {
  return (await cookies()).get(ADMIN_COOKIE)?.value ?? "";
}
