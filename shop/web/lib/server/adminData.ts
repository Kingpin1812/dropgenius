import "server-only";

import { detailOf, UNREACHABLE } from "@/lib/detail";

import { callShop } from "./api";
import { adminToken } from "./session";

export type Loaded<T> = { ok: true; data: T } | { ok: false; status: number; message: string };

/** Read admin data for a server page (the token comes from the httpOnly cookie). */
export async function loadAdmin<T>(path: string): Promise<Loaded<T>> {
  const result = await callShop(`admin/${path}`, { token: await adminToken() });
  if (result.status === 200) return { ok: true, data: result.data as T };
  return {
    ok: false,
    status: result.status,
    message: result.status === 0 ? UNREACHABLE : detailOf(result.data),
  };
}
