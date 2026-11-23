"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { detailOf, UNREACHABLE } from "@/lib/detail";

const INPUT =
  "rounded-md border border-stone-300 bg-white px-3 py-2 text-base font-normal outline-none focus-visible:ring-2 focus-visible:ring-stone-900";

export function LoginForm({ expired }: { expired: boolean }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: form.get("email"), password: form.get("password") }),
      });
      if (response.ok) {
        router.replace("/research");
        router.refresh();
        return;
      }
      const data: unknown = await response.json().catch(() => null);
      setError(detailOf(data, `Login failed (HTTP ${response.status}).`));
    } catch {
      setError(UNREACHABLE);
    }
    setBusy(false);
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      {expired && !error && (
        <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Your session ended. Please log in again.
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      <label className="flex flex-col gap-1 text-sm font-medium">
        Email
        <input name="email" type="email" autoComplete="username" required className={INPUT} />
      </label>
      <label className="flex flex-col gap-1 text-sm font-medium">
        Password
        <input
          name="password"
          type="password"
          autoComplete="current-password"
          required
          className={INPUT}
        />
      </label>
      <button
        type="submit"
        disabled={busy}
        className="rounded-md bg-stone-900 px-4 py-2 font-medium text-white transition-colors hover:bg-stone-700 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {busy ? "Logging in…" : "Log in"}
      </button>
    </form>
  );
}
