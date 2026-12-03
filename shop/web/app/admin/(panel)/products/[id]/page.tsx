import Link from "next/link";
import { notFound } from "next/navigation";

import { DeleteProduct } from "@/components/admin/DeleteProduct";
import { ProductForm } from "@/components/admin/ProductForm";
import { loadAdmin } from "@/lib/server/adminData";
import { UUID } from "@/lib/server/cookies";
import type { AdminProduct } from "@/lib/types";
import { LINK } from "@/lib/ui";

export const metadata = { title: "Edit product · DropShop admin" };

export default async function EditProductPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const loaded = await loadAdmin<AdminProduct>(`products/${id}`);
  if (!loaded.ok && loaded.status === 404) notFound();
  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <Link href="/admin/products" className={`${LINK} self-start text-footnote`}>← Products</Link>
      {!loaded.ok ? (
        <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">{loaded.message}</p>
      ) : (
        <>
          <h1 className="text-title1 [overflow-wrap:anywhere]">{loaded.data.name}</h1>
          {loaded.data.source === "integration" && (
            <p className="text-sm text-label-2">Added through the API (for example by DropGenius). It stays a draft until you publish it here.</p>
          )}
          <ProductForm key={loaded.data.updated_at} product={loaded.data} />
          <DeleteProduct id={loaded.data.id} name={loaded.data.name} />
        </>
      )}
    </div>
  );
}
