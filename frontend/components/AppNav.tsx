"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { LogoutButton } from "@/components/LogoutButton";
import { FOCUS } from "@/lib/ui";

export const NAV_ITEMS: { href: string; label: string }[] = [
  { href: "/research", label: "Research" },
  { href: "/products", label: "Products" },
  { href: "/suppliers", label: "Suppliers" },
  { href: "/settings/pricing", label: "Pricing" },
  { href: "/approvals", label: "Approvals" },
  { href: "/analytics", label: "Analytics" },
  { href: "/evaluations", label: "Evaluations" },
];

function isCurrent(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** Translucent sidebar on wide screens; a top bar with scrollable tabs on phones.
 * The current section is highlighted and announced (aria-current="page"). */
export function AppNav({ email, role }: { email: string; role: string }) {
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

  return (
    <>
      <aside className="material fixed inset-y-0 left-0 z-20 hidden w-60 flex-col border-r border-separator/60 px-3 py-5 md:flex">
        <span className="px-3 text-headline text-label">DropGenius</span>
        <nav aria-label="Main" className="mt-6 flex-1">
          <ul className="flex flex-col gap-0.5">
            {NAV_ITEMS.map((item) => {
              const current = isCurrent(pathname, item.href);
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={current ? "page" : undefined}
                    className={rowClass(current)}
                  >
                    {item.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
        <div className="border-t border-separator/60 px-3 pt-4">
          <p className="truncate text-footnote text-label" title={email}>
            {email}
          </p>
          <p className="text-footnote text-label-2">{role}</p>
          <div className="mt-2 -ml-1">
            <LogoutButton />
          </div>
        </div>
      </aside>

      <header className="material sticky top-0 z-20 border-b border-separator/60 md:hidden">
        <div className="flex items-center justify-between gap-3 px-4 pt-3">
          <span className="text-headline text-label">DropGenius</span>
          <LogoutButton />
        </div>
        {/* The role explains why some actions are missing (viewer vs admin), so phones show it too. */}
        <p className="truncate px-4 text-footnote text-label-2" title={`${email} · ${role}`}>
          {email} · {role}
        </p>
        <nav aria-label="Sections">
          <ul data-testid="mobile-tabs" className="flex gap-1 overflow-x-auto px-3 py-2 [scrollbar-width:none]">
            {NAV_ITEMS.map((item) => {
              const current = isCurrent(pathname, item.href);
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={current ? "page" : undefined}
                    className={tabClass(current)}
                  >
                    {item.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      </header>
    </>
  );
}
