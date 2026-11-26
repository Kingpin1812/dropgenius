import Link from "next/link";

import { LogoutButton } from "@/components/admin/LogoutButton";
import { UNREACHABLE } from "@/lib/detail";
import { requireAdmin } from "@/lib/server/session";

export const dynamic = "force-dynamic";

export default async function AdminLayout({ children }: { children: React.ReactNode }) {
  const state = await requireAdmin();
  if (state.kind === "down") {
    return (
      <main className="mx-auto max-w-xl px-4 py-16">
        <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{UNREACHABLE}</p>
      </main>
    );
  }
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-stone-200 bg-white">
        <nav className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <span className="font-semibold">DropShop admin</span>
          <Link href="/admin/products" className="text-sm text-stone-700 hover:text-stone-950">Products</Link>
          <Link href="/admin/orders" className="text-sm text-stone-700 hover:text-stone-950">Orders</Link>
          <Link href="/admin/api-keys" className="text-sm text-stone-700 hover:text-stone-950">API keys</Link>
          <Link href="/" className="text-sm text-stone-700 hover:text-stone-950">View shop</Link>
          <span className="ml-auto flex items-center gap-4 text-sm text-stone-600">
            {state.kind === "admin" ? state.email : ""}
            <LogoutButton />
          </span>
        </nav>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8">{children}</main>
    </div>
  );
}
