"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { LINK } from "@/lib/ui";

export function LogoutButton() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      disabled={busy}
      className={`${LINK} px-1 py-0.5 text-footnote disabled:opacity-50`}
      onClick={async () => {
        setBusy(true);
        await fetch("/api/admin/logout", { method: "POST" }).catch(() => null);
        router.push("/admin/login");
        router.refresh();
      }}
    >
      Log out
    </button>
  );
}
