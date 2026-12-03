import { ProductsList } from "@/components/products/ProductsList";

export const metadata = { title: "Products · DropGenius" };

export default function ProductsPage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-title1 text-label">Products</h1>
        <p className="mt-1 text-callout text-label-2">
          Shortlisted candidates. Nothing here is published to a store yet.
        </p>
      </div>
      <ProductsList />
    </div>
  );
}
