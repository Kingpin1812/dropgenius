import { redirect } from "next/navigation";

import { LoginForm } from "@/components/admin/LoginForm";
import { getAdminState } from "@/lib/server/session";

export const metadata = { title: "Admin login · DropShop" };

export default async function AdminLoginPage({
  searchParams,
}: {
  searchParams: Promise<{ expired?: string }>;
}) {
  if ((await getAdminState()).kind === "admin") redirect("/admin/products");
  const { expired } = await searchParams;
  return (
    <main className="mx-auto flex max-w-sm flex-col gap-6 px-4 py-16">
      <h1 className="text-2xl font-semibold tracking-tight">DropShop admin</h1>
      <LoginForm expired={expired === "1"} />
    </main>
  );
}
