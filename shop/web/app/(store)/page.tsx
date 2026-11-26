import Link from "next/link";

import { ProductImage } from "@/components/store/ProductImage";
import { detailOf, UNREACHABLE } from "@/lib/detail";
import { formatPrice } from "@/lib/money";
import { callShop } from "@/lib/server/api";
import type { StoreProduct } from "@/lib/types";
import { CARD } from "@/lib/ui";

export const dynamic = "force-dynamic";

export default async function ShopPage() {
  const result = await callShop("store/products?limit=48");
  if (result.status !== 200) {
    const message = result.status === 0 ? UNREACHABLE : detailOf(result.data);
    return <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{message}</p>;
  }
  const products = result.data as StoreProduct[];
  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold tracking-tight">Products</h1>
      {products.length === 0 ? (
        <p className={CARD}>Nothing for sale yet. Check back soon.</p>
      ) : (
        <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {products.map((p) => (
            <li key={p.id}>
              <Link href={`/products/${p.id}`} className={`${CARD} flex h-full flex-col gap-3 hover:border-stone-400`}>
                <ProductImage src={p.image_url} alt={p.name} />
                <span className="font-medium [overflow-wrap:anywhere]">{p.name}</span>
                <span className="text-stone-700">{formatPrice(p.price, p.currency)}</span>
                {p.stock === 0 && <span className="text-sm text-stone-500">Sold out</span>}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
