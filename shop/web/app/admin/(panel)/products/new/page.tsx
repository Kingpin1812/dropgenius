import Link from "next/link";

import { ProductForm } from "@/components/admin/ProductForm";

export const metadata = { title: "Add a product · DropShop admin" };

export default function NewProductPage() {
  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <Link href="/admin/products" className="text-sm text-stone-600 hover:text-stone-900">← Products</Link>
      <h1 className="text-2xl font-semibold tracking-tight">Add a product</h1>
      <ProductForm />
    </div>
  );
}
