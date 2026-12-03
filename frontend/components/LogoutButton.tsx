"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { LINK } from "@/lib/ui";

export function LogoutButton() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function logout() {
    setBusy(true);
    // The server clears the cookie even if the backend is unreachable.
    await fetch("/api/auth/logout", { method: "POST" }).catch(() => undefined);
    router.replace("/login");
    router.refresh();
  }

  return (
    <button
      type="button"
      onClick={logout}
      disabled={busy}
      className={`${LINK} px-1 py-0.5 text-footnote disabled:opacity-50`}
    >
      {busy ? "Logging out…" : "Log out"}
    </button>
  );
}
