import Link from "next/link";
import { notFound } from "next/navigation";

import { AddToCart } from "@/components/store/AddToCart";
import { ProductImage } from "@/components/store/ProductImage";
import { detailOf, UNREACHABLE } from "@/lib/detail";
import { formatPrice } from "@/lib/money";
import { callShop } from "@/lib/server/api";
import { UUID } from "@/lib/server/cookies";
import type { StoreProduct } from "@/lib/types";
import { LINK } from "@/lib/ui";

export const dynamic = "force-dynamic";

export default async function ProductPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const result = await callShop(`store/products/${id}`);
  if (result.status === 404) notFound();
  if (result.status !== 200) {
    const message = result.status === 0 ? UNREACHABLE : detailOf(result.data);
    return <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">{message}</p>;
  }
  const p = result.data as StoreProduct;
  return (
    <div className="flex flex-col gap-6">
      <Link href="/" className={`${LINK} self-start text-footnote`}>← All products</Link>
      <div className="grid gap-6 md:grid-cols-2">
        <ProductImage src={p.image_url} alt={p.name} />
        <div className="flex flex-col gap-4">
          <h1 className="text-title1 [overflow-wrap:anywhere]">{p.name}</h1>
          <p className="text-title2 text-label">{formatPrice(p.price, p.currency)}</p>
          {p.description && (
            <p className="whitespace-pre-line text-label [overflow-wrap:anywhere]">{p.description}</p>
          )}
          <AddToCart productId={p.id} stock={p.stock} />
        </div>
      </div>
    </div>
  );
}
