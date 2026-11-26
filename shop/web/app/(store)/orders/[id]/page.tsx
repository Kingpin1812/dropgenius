import { cookies } from "next/headers";
import { notFound } from "next/navigation";

import { PayButton } from "@/components/store/PayButton";
import { detailOf, UNREACHABLE } from "@/lib/detail";
import { formatPrice } from "@/lib/money";
import { callShop } from "@/lib/server/api";
import { orderCookieName, UUID } from "@/lib/server/cookies";
import type { Order } from "@/lib/types";
import { CARD } from "@/lib/ui";

export const dynamic = "force-dynamic";
export const metadata = { title: "Your order · DropShop" };

const STATUS: Record<Order["status"], string> = {
  pending: "Waiting for payment",
  paid: "Paid (test mode). We will ship it soon.",
  shipped: "Shipped",
  cancelled: "Cancelled",
};

export default async function OrderPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  // Only this browser holds the order's token (httpOnly cookie set at checkout).
  const token = (await cookies()).get(orderCookieName(id))?.value;
  if (!token) notFound();
  const result = await callShop(`store/orders/${id}`, { orderToken: token });
  if (result.status === 404) notFound();
  if (result.status !== 200) {
    const message = result.status === 0 ? UNREACHABLE : detailOf(result.data);
    return <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{message}</p>;
  }
  const order = result.data as Order;
  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <h1 className="text-2xl font-semibold tracking-tight">Your order</h1>
      <p className="font-medium">{STATUS[order.status]}</p>
      <section className={`${CARD} flex flex-col gap-3`}>
        <ul className="flex flex-col gap-2">
          {order.items.map((line) => (
            <li key={line.sku} className="flex justify-between gap-3">
              <span className="[overflow-wrap:anywhere]">
                {line.name} × {line.quantity}
              </span>
              <span>{formatPrice(line.line_total, order.currency)}</span>
            </li>
          ))}
        </ul>
        <p className="flex justify-between border-t border-stone-200 pt-2 font-semibold">
          <span>Total</span>
          <span>{formatPrice(order.total, order.currency)}</span>
        </p>
      </section>
      <section className={`${CARD} text-sm text-stone-700`}>
        <p className="font-medium">Delivery to</p>
        <p>{order.customer_name}</p>
        <p>{order.address_line}</p>
        <p>
          {order.city} {order.postal_code}
        </p>
      </section>
      {order.status === "pending" && <PayButton orderId={order.id} />}
    </div>
  );
}
