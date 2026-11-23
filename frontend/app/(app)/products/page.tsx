import { ProductsList } from "@/components/products/ProductsList";

export const metadata = { title: "Products · DropGenius" };

export default function ProductsPage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Products</h1>
        <p className="text-sm text-stone-600">
          Shortlisted candidates. Nothing here is published to a store yet.
        </p>
      </div>
      <ProductsList />
    </div>
  );
}
