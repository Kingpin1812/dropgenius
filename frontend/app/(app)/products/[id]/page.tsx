import { ProductDetail } from "@/components/products/ProductDetail";

export const metadata = { title: "Product · DropGenius" };

export default async function ProductPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ProductDetail id={id} />;
}
