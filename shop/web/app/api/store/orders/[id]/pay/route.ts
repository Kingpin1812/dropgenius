import { NextResponse, type NextRequest } from "next/server";

import { detailOf, UNREACHABLE } from "@/lib/detail";
import { callShop } from "@/lib/server/api";
import { orderCookieName, UUID } from "@/lib/server/cookies";
import { isSameOrigin } from "@/lib/server/origin";

const NOT_FOUND = { detail: "Order not found" };

/** Pay (test mode). The order token comes from this order's httpOnly cookie. */
export async function POST(request: NextRequest, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  if (!UUID.test(id)) return NextResponse.json(NOT_FOUND, { status: 404 });
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Refused: request from another site" }, { status: 403 });
  }
  const token = request.cookies.get(orderCookieName(id))?.value;
  if (!token) return NextResponse.json(NOT_FOUND, { status: 404 });
  const result = await callShop(`store/orders/${id}/pay`, { method: "POST", orderToken: token });
  if (result.status === 0) return NextResponse.json({ detail: UNREACHABLE }, { status: 503 });
  if (result.status !== 200) {
    return NextResponse.json({ detail: detailOf(result.data) }, { status: result.status });
  }
  return NextResponse.json(result.data, { status: 200 });
}
