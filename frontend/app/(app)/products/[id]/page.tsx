import { ProductDetail } from "@/components/products/ProductDetail";
import { requireUser } from "@/lib/server/session";

export const metadata = { title: "Product · DropGenius" };

export default async function ProductPage({ params }: { params: Promise<{ id: string }> }) {
  const [{ id }, user] = await Promise.all([params, requireUser()]);
  return <ProductDetail id={id} canAct={user.role !== "viewer"} isAdmin={user.role === "admin"} />;
}
