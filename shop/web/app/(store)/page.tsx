import Link from "next/link";

import { ProductImage } from "@/components/store/ProductImage";
import { detailOf, UNREACHABLE } from "@/lib/detail";
import { formatPrice } from "@/lib/money";
import { callShop } from "@/lib/server/api";
import type { StoreProduct } from "@/lib/types";
import { CARD, FOCUS, PAGE_TITLE } from "@/lib/ui";

export const dynamic = "force-dynamic";

export default async function ShopPage() {
  const result = await callShop("store/products?limit=48");
  if (result.status !== 200) {
    const message = result.status === 0 ? UNREACHABLE : detailOf(result.data);
    return <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">{message}</p>;
  }
  const products = result.data as StoreProduct[];
  return (
    <div className="flex flex-col gap-6">
      <h1 className={PAGE_TITLE}>Products</h1>
      {products.length === 0 ? (
        <p className={CARD}>Nothing for sale yet. Check back soon.</p>
      ) : (
        <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {products.map((p) => (
            <li key={p.id}>
              <Link
                href={`/products/${p.id}`}
                className={`${CARD} ${FOCUS} flex h-full flex-col gap-3 transition-colors duration-[120ms] motion-reduce:transition-none [@media(hover:hover)]:hover:border-accent/40`}
              >
                <ProductImage src={p.image_url} alt={p.name} />
                <span className="text-headline text-label [overflow-wrap:anywhere]">{p.name}</span>
                <span className="text-callout text-label">{formatPrice(p.price, p.currency)}</span>
                {p.stock === 0 && <span className="text-footnote text-label-2">Sold out</span>}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
