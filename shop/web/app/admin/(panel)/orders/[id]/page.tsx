import Link from "next/link";
import { notFound } from "next/navigation";

import { OrderActions } from "@/components/admin/OrderActions";
import { formatPrice } from "@/lib/money";
import { STATUS_LABEL } from "@/lib/orderStatus";
import { loadAdmin } from "@/lib/server/adminData";
import { UUID } from "@/lib/server/cookies";
import type { Order } from "@/lib/types";
import { CARD, LINK } from "@/lib/ui";

export const metadata = { title: "Order · DropShop admin" };

export default async function AdminOrderPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const loaded = await loadAdmin<Order>(`orders/${id}`);
  if (!loaded.ok && loaded.status === 404) notFound();
  if (!loaded.ok) {
    return <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">{loaded.message}</p>;
  }
  const o = loaded.data;
  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <Link href="/admin/orders" className={`${LINK} self-start text-footnote`}>← Orders</Link>
      <h1 className="text-title1 [overflow-wrap:anywhere]">Order from {o.customer_name}</h1>
      <p className="font-medium">{STATUS_LABEL[o.status]}</p>
      <section className={`${CARD} flex flex-col gap-2`}>
        {o.items.map((line) => (
          <p key={line.sku} className="flex justify-between gap-3">
            <span className="[overflow-wrap:anywhere]">
              {line.name} <span className="font-mono text-label-2">({line.sku})</span> × {line.quantity}
            </span>
            <span>{formatPrice(line.line_total, o.currency)}</span>
          </p>
        ))}
        <p className="flex justify-between border-t border-separator pt-2 font-semibold">
          <span>Total</span>
          <span>{formatPrice(o.total, o.currency)}</span>
        </p>
      </section>
      <section className={`${CARD} text-sm`}>
        <p className="font-medium">Ship to</p>
        <p>{o.customer_name} · {o.email}</p>
        <p>{o.address_line}</p>
        <p>{o.city} {o.postal_code} {o.country}</p>
      </section>
      <OrderActions order={o} />
    </div>
  );
}
