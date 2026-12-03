import { redirect } from "next/navigation";

import { LoginForm } from "@/components/admin/LoginForm";
import { getAdminState } from "@/lib/server/session";
import { CARD } from "@/lib/ui";

export const metadata = { title: "Admin login · DropShop" };

export default async function AdminLoginPage({
  searchParams,
}: {
  searchParams: Promise<{ expired?: string }>;
}) {
  if ((await getAdminState()).kind === "admin") redirect("/admin/products");
  const { expired } = await searchParams;
  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center gap-6 px-4">
      <div className="text-center">
        <h1 className="text-title1 text-label">DropShop admin</h1>
        <p className="mt-1 text-callout text-label-2">Manage products, orders and API keys.</p>
      </div>
      <div className={CARD}>
        <LoginForm expired={expired === "1"} />
      </div>
    </main>
  );
}
