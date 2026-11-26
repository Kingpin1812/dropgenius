import { NextResponse, type NextRequest } from "next/server";

import { callShop } from "@/lib/server/api";
import { isAllowed } from "@/lib/server/allowlist";
import { cookieOptions, isHttps, MAX_BODY } from "@/lib/server/cookies";
import { isSameOrigin } from "@/lib/server/origin";
import { ADMIN_COOKIE } from "@/lib/server/session";

type Context = { params: Promise<{ path: string[] }> };
type Method = "GET" | "POST" | "PUT" | "DELETE";

// Only these query parameters pass, each only in its expected shape.
const FORWARDED_QUERY: Record<string, RegExp> = {
  limit: /^\d{1,4}$/,
  offset: /^\d{1,6}$/,
  status: /^(draft|published|pending|paid|shipped|cancelled)$/,
  q: /^.{1,100}$/,
};

function reply(data: unknown, status: number): NextResponse {
  const response =
    status === 204 ? new NextResponse(null, { status }) : NextResponse.json(data, { status });
  response.headers.set("Cache-Control", "no-store");
  return response;
}

function forwardedSearch(request: NextRequest): string {
  const params = new URLSearchParams();
  for (const [key, shape] of Object.entries(FORWARDED_QUERY)) {
    const value = request.nextUrl.searchParams.get(key);
    if (value !== null && shape.test(value)) params.set(key, value);
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

/** Forward one allow-listed admin call, adding the session token on the server. */
async function proxy(request: NextRequest, context: Context, method: Method) {
  const path = (await context.params).path.join("/");
  if (!isAllowed(method, path)) return reply({ detail: "Not found" }, 404);
  if (method !== "GET" && !isSameOrigin(request)) {
    return reply({ detail: "Refused: request from another site" }, 403);
  }
  const token = request.cookies.get(ADMIN_COOKIE)?.value;
  if (!token) return reply({ detail: "Not logged in" }, 401);
  let body: string | undefined;
  if (method === "POST" || method === "PUT") {
    body = await request.text();
    if (new TextEncoder().encode(body).length > MAX_BODY) {
      return reply({ detail: "Request too large" }, 413);
    }
    if (!body) body = undefined;
  }
  const result = await callShop(`admin/${path}${forwardedSearch(request)}`, { method, token, body });
  if (result.status === 0) return reply({ detail: "Can't reach the shop. Try again in a moment." }, 503);
  const response = reply(result.data, result.status);
  if (result.status === 401) {
    response.cookies.set(ADMIN_COOKIE, "", { ...cookieOptions(isHttps(request), 0) });
  }
  return response;
}

export function GET(request: NextRequest, context: Context) {
  return proxy(request, context, "GET");
}
export function POST(request: NextRequest, context: Context) {
  return proxy(request, context, "POST");
}
export function PUT(request: NextRequest, context: Context) {
  return proxy(request, context, "PUT");
}
export function DELETE(request: NextRequest, context: Context) {
  return proxy(request, context, "DELETE");
}
