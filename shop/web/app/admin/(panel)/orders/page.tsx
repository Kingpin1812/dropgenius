import Link from "next/link";

import { formatPrice } from "@/lib/money";
import { STATUS_LABEL } from "@/lib/orderStatus";
import { loadAdmin } from "@/lib/server/adminData";
import type { Order } from "@/lib/types";
import { CARD, FOCUS, PAGE_TITLE } from "@/lib/ui";

export const metadata = { title: "Orders · DropShop admin" };

const FILTERS = ["all", "pending", "paid", "shipped", "cancelled"] as const;

export default async function AdminOrdersPage({
  searchParams,
}: {
  searchParams: Promise<{ status?: string }>;
}) {
  const { status } = await searchParams;
  const filter = FILTERS.includes(status as (typeof FILTERS)[number]) && status !== "all" ? status : undefined;
  const loaded = await loadAdmin<Order[]>(`orders?limit=200${filter ? `&status=${filter}` : ""}`);
  return (
    <div className="flex flex-col gap-6">
      <h1 className={PAGE_TITLE}>Orders</h1>
      <nav aria-label="Filter by status" className="flex flex-wrap gap-3 text-sm">
        {FILTERS.map((f) => (
          <Link
            key={f}
            href={f === "all" ? "/admin/orders" : `/admin/orders?status=${f}`}
            aria-current={(filter ?? "all") === f ? "page" : undefined}
            className={`rounded-full border border-separator/60 px-3 py-1 text-footnote ${FOCUS} aria-[current=page]:border-transparent aria-[current=page]:bg-accent-tint aria-[current=page]:font-medium aria-[current=page]:text-accent`}
          >
            {f === "all" ? "All" : STATUS_LABEL[f]}
          </Link>
        ))}
      </nav>
      {!loaded.ok && <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">{loaded.message}</p>}
      {loaded.ok && loaded.data.length === 0 && <p className={CARD}>No orders here.</p>}
      {loaded.ok && loaded.data.length > 0 && (
        <ul className="flex flex-col gap-2">
          {loaded.data.map((o) => (
            <li key={o.id}>
              <Link href={`/admin/orders/${o.id}`} className={`${CARD} ${FOCUS} flex flex-wrap justify-between gap-3 [@media(hover:hover)]:hover:border-accent/40`}>
                <span className="font-medium [overflow-wrap:anywhere]">{o.customer_name}</span>
                <span>{formatPrice(o.total, o.currency)}</span>
                <span className="text-label-2">{STATUS_LABEL[o.status]}</span>
                <span className="text-label-2">{new Date(o.created_at).toLocaleString("en-IN")}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
