import Link from "next/link";
import { notFound } from "next/navigation";

import { AddToCart } from "@/components/store/AddToCart";
import { ProductImage } from "@/components/store/ProductImage";
import { detailOf, UNREACHABLE } from "@/lib/detail";
import { formatPrice } from "@/lib/money";
import { callShop } from "@/lib/server/api";
import { UUID } from "@/lib/server/cookies";
import type { StoreProduct } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function ProductPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const result = await callShop(`store/products/${id}`);
  if (result.status === 404) notFound();
  if (result.status !== 200) {
    const message = result.status === 0 ? UNREACHABLE : detailOf(result.data);
    return <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{message}</p>;
  }
  const p = result.data as StoreProduct;
  return (
    <div className="flex flex-col gap-6">
      <Link href="/" className="text-sm text-stone-600 hover:text-stone-900">← All products</Link>
      <div className="grid gap-6 md:grid-cols-2">
        <ProductImage src={p.image_url} alt={p.name} />
        <div className="flex flex-col gap-4">
          <h1 className="text-2xl font-semibold tracking-tight [overflow-wrap:anywhere]">{p.name}</h1>
          <p className="text-xl">{formatPrice(p.price, p.currency)}</p>
          {p.description && (
            <p className="whitespace-pre-line text-stone-700 [overflow-wrap:anywhere]">{p.description}</p>
          )}
          <AddToCart productId={p.id} stock={p.stock} />
        </div>
      </div>
    </div>
  );
}
