import Link from "next/link";
import { notFound } from "next/navigation";

import { DeleteProduct } from "@/components/admin/DeleteProduct";
import { ProductForm } from "@/components/admin/ProductForm";
import { loadAdmin } from "@/lib/server/adminData";
import { UUID } from "@/lib/server/cookies";
import type { AdminProduct } from "@/lib/types";

export const metadata = { title: "Edit product · DropShop admin" };

export default async function EditProductPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const loaded = await loadAdmin<AdminProduct>(`products/${id}`);
  if (!loaded.ok && loaded.status === 404) notFound();
  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <Link href="/admin/products" className="text-sm text-stone-600 hover:text-stone-900">← Products</Link>
      {!loaded.ok ? (
        <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{loaded.message}</p>
      ) : (
        <>
          <h1 className="text-2xl font-semibold tracking-tight [overflow-wrap:anywhere]">{loaded.data.name}</h1>
          {loaded.data.source === "integration" && (
            <p className="text-sm text-stone-600">Added through the API (for example by DropGenius). It stays a draft until you publish it here.</p>
          )}
          <ProductForm key={loaded.data.updated_at} product={loaded.data} />
          <DeleteProduct id={loaded.data.id} name={loaded.data.name} />
        </>
      )}
    </div>
  );
}
