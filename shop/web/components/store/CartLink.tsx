"use client";

import Link from "next/link";

import { cartCount } from "@/lib/cart";
import { useCart } from "@/lib/useCart";

export function CartLink() {
  const lines = useCart();
  const count = lines ? cartCount(lines) : 0;
  return (
    <Link href="/cart" className="text-sm font-medium text-stone-800 hover:text-stone-950">
      Cart{count > 0 ? ` (${count})` : ""}
    </Link>
  );
}
