import Link from "next/link";

import { CartLink } from "@/components/store/CartLink";
import { FOCUS } from "@/lib/ui";

/** Shop frame: a sticky translucent header (content scrolls under it) and a test-mode footer
 * that is always visible, so nobody mistakes the test shop for a real one. */
export default function StoreLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="material sticky top-0 z-20 border-b border-separator/60">
        <nav className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <Link href="/" className={`rounded-sm text-headline text-label ${FOCUS}`}>
            DropShop
          </Link>
          <CartLink />
        </nav>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8">{children}</main>
      <footer className="border-t border-separator/60 px-4 py-4 text-center text-footnote text-label-2">
        Test shop: payments are in test mode and no money moves.
      </footer>
    </div>
  );
}
