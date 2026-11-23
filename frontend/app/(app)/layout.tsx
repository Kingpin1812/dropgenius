import Link from "next/link";

import { LogoutButton } from "@/components/LogoutButton";
import { requireUser } from "@/lib/server/session";

/** Every page inside (app) needs a logged-in user; others are sent to /login. */
export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const user = await requireUser();

  return (
    <div className="min-h-screen">
      <header className="border-b border-stone-200 bg-white">
        <nav className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <span className="font-semibold tracking-tight">DropGenius</span>
          <Link href="/research" className="text-sm text-stone-700 hover:text-stone-950">
            Research
          </Link>
          <Link href="/products" className="text-sm text-stone-700 hover:text-stone-950">
            Products
          </Link>
          <span className="ml-auto truncate text-sm text-stone-500" title={user.email}>
            {user.email} · {user.role}
          </span>
          <LogoutButton />
        </nav>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">{children}</main>
    </div>
  );
}
