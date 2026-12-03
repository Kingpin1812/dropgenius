"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { detailOf, UNREACHABLE } from "@/lib/detail";
import { BUTTON_PRIMARY, CARD, INPUT } from "@/lib/ui";

export function LoginForm({ expired }: { expired: boolean }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(expired ? "Your session ended. Please log in again." : null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/admin/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: form.get("email"), password: form.get("password") }),
      });
      if (!res.ok) {
        setError(detailOf(await res.json().catch(() => null), "Wrong email or password"));
        return;
      }
      router.push("/admin/products");
      router.refresh();
    } catch {
      setError(UNREACHABLE);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className={`${CARD} flex flex-col gap-4`}>
      {error && <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">{error}</p>}
      <label className="flex flex-col gap-1 text-sm font-medium">
        Email
        <input name="email" type="email" autoComplete="username" required className={INPUT} />
      </label>
      <label className="flex flex-col gap-1 text-sm font-medium">
        Password
        <input name="password" type="password" autoComplete="current-password" required className={INPUT} />
      </label>
      <div>
        <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
          {busy ? "Logging in…" : "Log in"}
        </button>
      </div>
    </form>
  );
}
