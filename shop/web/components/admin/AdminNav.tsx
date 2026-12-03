"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { LogoutButton } from "@/components/admin/LogoutButton";
import { FOCUS } from "@/lib/ui";

/** `section: false` links leave the admin (View shop), so they are never "current". */
export const ADMIN_NAV_ITEMS: { href: string; label: string; section: boolean }[] = [
  { href: "/admin/products", label: "Products", section: true },
  { href: "/admin/orders", label: "Orders", section: true },
  { href: "/admin/api-keys", label: "API keys", section: true },
  { href: "/", label: "View shop", section: false },
];

function isCurrent(pathname: string, item: { href: string; section: boolean }): boolean {
  return item.section && (pathname === item.href || pathname.startsWith(`${item.href}/`));
}

/** Same shell as the DropGenius dashboard (frontend/components/AppNav.tsx): a translucent
 * sidebar on wide screens, a top bar with scrollable tabs on phones. */
export function AdminNav({ email }: { email: string }) {
  const pathname = usePathname() ?? "";

  const rowClass = (current: boolean) =>
    `flex items-center rounded-[8px] px-3 py-1.5 text-callout ${FOCUS} ${
      current
        ? "bg-accent-tint font-medium text-accent"
        : "text-label [@media(hover:hover)]:hover:bg-fill"
    }`;

  const tabClass = (current: boolean) =>
    `inline-flex shrink-0 items-center rounded-full px-3 py-1 text-footnote ${FOCUS} ${
      current ? "bg-accent-tint font-medium text-accent" : "text-label-2"
    }`;

  const links = (className: (current: boolean) => string) =>
    ADMIN_NAV_ITEMS.map((item) => {
      const current = isCurrent(pathname, item);
      return (
        <li key={item.href}>
          <Link
            href={item.href}
            aria-current={current ? "page" : undefined}
            className={className(current)}
          >
            {item.label}
          </Link>
        </li>
      );
    });

  return (
    <>
      <aside className="material fixed inset-y-0 left-0 z-20 hidden w-60 flex-col border-r border-separator/60 px-3 py-5 md:flex">
        <span className="px-3 text-headline text-label">DropShop admin</span>
        <nav aria-label="Shop admin" className="mt-6 flex-1">
          <ul className="flex flex-col gap-0.5">{links(rowClass)}</ul>
        </nav>
        <div className="border-t border-separator/60 px-3 pt-4">
          <p className="truncate text-footnote text-label" title={email}>
            {email}
          </p>
          <div className="mt-2 -ml-1">
            <LogoutButton />
          </div>
        </div>
      </aside>

      <header className="material sticky top-0 z-20 border-b border-separator/60 md:hidden">
        <div className="flex items-center justify-between gap-3 px-4 pt-3">
          <span className="text-headline text-label">DropShop admin</span>
          <LogoutButton />
        </div>
        <p className="truncate px-4 text-footnote text-label-2" title={email}>
          {email}
        </p>
        <nav aria-label="Admin sections">
          <ul
            data-testid="admin-mobile-tabs"
            className="flex gap-1 overflow-x-auto px-3 py-2 [scrollbar-width:none]"
          >
            {links(tabClass)}
          </ul>
        </nav>
      </header>
    </>
  );
}
