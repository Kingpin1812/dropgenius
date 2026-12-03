"use client";

import Link from "next/link";

import { cartCount } from "@/lib/cart";
import { LINK } from "@/lib/ui";
import { useCart } from "@/lib/useCart";

export function CartLink() {
  const lines = useCart();
  const count = lines ? cartCount(lines) : 0;
  return (
    <Link href="/cart" className={`${LINK} text-callout font-medium`}>
      Cart{count > 0 ? ` (${count})` : ""}
    </Link>
  );
}
