import Link from "next/link";

import { CartLink } from "@/components/store/CartLink";

export default function StoreLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-stone-200 bg-white">
        <nav className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <Link href="/" className="text-lg font-semibold tracking-tight">
            DropShop
          </Link>
          <CartLink />
        </nav>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8">{children}</main>
      <footer className="border-t border-stone-200 px-4 py-4 text-center text-sm text-stone-500">
        Test shop: payments are in test mode and no money moves.
      </footer>
    </div>
  );
}
