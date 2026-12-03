import Link from "next/link";

import { ProductForm } from "@/components/admin/ProductForm";
import { LINK } from "@/lib/ui";

export const metadata = { title: "Add a product · DropShop admin" };

export default function NewProductPage() {
  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <Link href="/admin/products" className={`${LINK} self-start text-footnote`}>← Products</Link>
      <h1 className="text-title1">Add a product</h1>
      <ProductForm />
    </div>
  );
}
