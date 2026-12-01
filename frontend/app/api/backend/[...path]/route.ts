import { NextResponse, type NextRequest } from "next/server";

import { isAllowed } from "@/lib/server/allowlist";
import { callBackend } from "@/lib/server/backend";
import { isSameOrigin } from "@/lib/server/origin";
import { isHttps, SESSION_COOKIE, sessionCookieOptions } from "@/lib/server/session";

type Context = { params: Promise<{ path: string[] }> };
type Method = "GET" | "POST" | "PUT";

const MAX_BODY_BYTES = 16 * 1024;
// CSV import carries a file of up to 200 KiB (as JSON text); still below the backend cap.
const MAX_IMPORT_BODY_BYTES = 240 * 1024;
const IMPORT_PATH = /^products\/[0-9a-f-]{36}\/offers\/import$/;
// Only these query parameters pass, each only in its expected shape.
const FORWARDED_QUERY: Record<string, RegExp> = {
  limit: /^\d{1,4}$/,
  offset: /^\d{1,4}$/,
  product_id: /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/,
  status: /^(pending|approved|rejected|stale)$/,
  kind: /^(product_pipeline|publish_listing)$/,
  agent: /^(product_extraction|trend_candidates|marketing_copy)$/,
  days: /^(7|30|90)$/,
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

async function readBody(
  request: NextRequest,
  maxBytes: number,
): Promise<{ body?: unknown; error?: NextResponse }> {
  const declared = Number(request.headers.get("content-length") ?? 0);
  if (declared > maxBytes) return { error: reply({ detail: "Request too large" }, 413) };
  const text = await request.text();
  if (new TextEncoder().encode(text).length > maxBytes) {
    return { error: reply({ detail: "Request too large" }, 413) };
  }
  if (!text) return {};
  try {
    return { body: JSON.parse(text) as unknown };
  } catch {
    return { error: reply({ detail: "Invalid request" }, 400) };
  }
}

/** Forward one allow-listed call to the backend, adding the session token server-side. */
async function proxy(request: NextRequest, context: Context, method: Method) {
  const { path } = await context.params;
  const joined = path.join("/");
  if (!isAllowed(method, joined)) return reply({ detail: "Not found" }, 404);
  if (method !== "GET" && !isSameOrigin(request)) {
    return reply({ detail: "Cross-site request refused" }, 403);
  }
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  if (!token) return reply({ detail: "Not logged in" }, 401);

  let body: unknown;
  if (method !== "GET") {
    const read = await readBody(request, IMPORT_PATH.test(joined) ? MAX_IMPORT_BODY_BYTES : MAX_BODY_BYTES);
    if (read.error) return read.error;
    body = read.body;
  }

  const result = await callBackend(joined, { method, token, body, search: forwardedSearch(request) });
  const response = reply(result.data, result.status);
  if (result.status === 401) {
    // The backend no longer accepts this session: forget it here too.
    response.cookies.set(SESSION_COOKIE, "", { ...sessionCookieOptions(new Date(0), isHttps(request)), maxAge: 0 });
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
