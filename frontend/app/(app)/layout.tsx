import Link from "next/link";
import { redirect } from "next/navigation";

import { BackendDown } from "@/components/BackendDown";
import { LogoutButton } from "@/components/LogoutButton";
import { getSessionState } from "@/lib/server/session";

/** Every page inside (app) needs a logged-in user; others are sent to /login.
 * The layout handles "backend down" itself: (app)/error.tsx cannot catch errors
 * thrown by this layout (Next.js error boundaries wrap the segment's children only). */
export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const session = await getSessionState();
  if (session.kind === "down") return <BackendDown message={session.message} />;
  if (session.kind === "anonymous") redirect("/login");
  const { user } = session;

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
          <Link href="/suppliers" className="text-sm text-stone-700 hover:text-stone-950">
            Suppliers
          </Link>
          <Link href="/settings/pricing" className="text-sm text-stone-700 hover:text-stone-950">
            Pricing
          </Link>
          <Link href="/approvals" className="text-sm text-stone-700 hover:text-stone-950">
            Approvals
          </Link>
          <Link href="/analytics" className="text-sm text-stone-700 hover:text-stone-950">
            Analytics
          </Link>
          <Link href="/evaluations" className="text-sm text-stone-700 hover:text-stone-950">
            Evaluations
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
