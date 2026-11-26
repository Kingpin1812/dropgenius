import { NextResponse, type NextRequest } from "next/server";

import { detailOf, UNREACHABLE } from "@/lib/detail";
import { callShop } from "@/lib/server/api";
import { cookieOptions, isHttps, MAX_BODY, ORDER_COOKIE_SECONDS, orderCookieName, UUID } from "@/lib/server/cookies";
import { isSameOrigin } from "@/lib/server/origin";

/** Place an order. The shop's order token goes into an httpOnly cookie for this order;
 * the browser only learns the order id. */
export async function POST(request: NextRequest) {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Refused: request from another site" }, { status: 403 });
  }
  const body = await request.text();
  if (body.length > MAX_BODY) {
    return NextResponse.json({ detail: "Request too large" }, { status: 413 });
  }
  const result = await callShop("store/orders", { method: "POST", body });
  if (result.status === 0) {
    return NextResponse.json({ detail: UNREACHABLE }, { status: 503 });
  }
  if (result.status !== 201) {
    return NextResponse.json({ detail: detailOf(result.data) }, { status: result.status });
  }
  const placed = result.data as { order?: { id?: unknown }; token?: unknown } | null;
  const orderId = String(placed?.order?.id ?? "");
  const token = typeof placed?.token === "string" ? placed.token : "";
  if (!UUID.test(orderId) || !token) {
    return NextResponse.json({ detail: "Unexpected answer from the shop" }, { status: 502 });
  }
  const response = NextResponse.json({ orderId }, { status: 201 });
  response.cookies.set(
    orderCookieName(orderId),
    token,
    cookieOptions(isHttps(request), ORDER_COOKIE_SECONDS),
  );
  return response;
}
