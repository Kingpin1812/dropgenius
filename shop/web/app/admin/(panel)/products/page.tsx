import Link from "next/link";

import { formatPrice } from "@/lib/money";
import { loadAdmin } from "@/lib/server/adminData";
import type { AdminProduct } from "@/lib/types";
import { BUTTON_PRIMARY, CARD } from "@/lib/ui";

export const metadata = { title: "Products · DropShop admin" };

const SOURCE: Record<AdminProduct["source"], string> = { admin: "Added here", integration: "From DropGenius" };

export default async function AdminProductsPage() {
  const loaded = await loadAdmin<AdminProduct[]>("products?limit=200");
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">Products</h1>
        <Link href="/admin/products/new" className={BUTTON_PRIMARY}>Add a product</Link>
      </div>
      {!loaded.ok && <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{loaded.message}</p>}
      {loaded.ok && loaded.data.length === 0 && <p className={CARD}>No products yet.</p>}
      {loaded.ok && loaded.data.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[36rem] text-left text-sm">
            <thead className="text-stone-500">
              <tr>
                <th className="py-2 pr-4 font-medium">Name</th>
                <th className="py-2 pr-4 font-medium">SKU</th>
                <th className="py-2 pr-4 font-medium">Price</th>
                <th className="py-2 pr-4 font-medium">Stock</th>
                <th className="py-2 pr-4 font-medium">Status</th>
                <th className="py-2 font-medium">Source</th>
              </tr>
            </thead>
            <tbody>
              {loaded.data.map((p) => (
                <tr key={p.id} className="border-t border-stone-200">
                  <td className="py-2 pr-4">
                    <Link href={`/admin/products/${p.id}`} className="font-medium underline underline-offset-2 [overflow-wrap:anywhere]">{p.name}</Link>
                  </td>
                  <td className="py-2 pr-4 font-mono">{p.sku}</td>
                  <td className="py-2 pr-4">{formatPrice(p.price, p.currency)}</td>
                  <td className="py-2 pr-4">{p.stock}</td>
                  <td className="py-2 pr-4">{p.status === "published" ? "Published" : "Draft"}</td>
                  <td className="py-2">{SOURCE[p.source]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
