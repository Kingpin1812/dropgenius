import { NextResponse } from "next/server";

import { detailOf, UNREACHABLE } from "@/lib/detail";
import { callShop } from "@/lib/server/api";

/** Published products, for the cart page (read-only, nothing private). */
export async function GET() {
  const result = await callShop("store/products?limit=100");
  if (result.status === 0) return NextResponse.json({ detail: UNREACHABLE }, { status: 503 });
  if (result.status !== 200) {
    return NextResponse.json({ detail: detailOf(result.data) }, { status: result.status });
  }
  return NextResponse.json(result.data);
}
