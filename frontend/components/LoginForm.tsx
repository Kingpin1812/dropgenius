"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { detailOf, UNREACHABLE } from "@/lib/detail";
import { BUTTON_PRIMARY, INPUT } from "@/lib/ui";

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
        <p className="rounded-[10px] bg-warning-tint px-3 py-2 text-callout text-warning">
          Your session ended. Please log in again.
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-callout text-danger">
          {error}
        </p>
      )}
      <label className="flex flex-col gap-1.5 text-footnote font-medium text-label-2">
        Email
        <input name="email" type="email" autoComplete="username" required className={INPUT} />
      </label>
      <label className="flex flex-col gap-1.5 text-footnote font-medium text-label-2">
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
        className={`${BUTTON_PRIMARY} mt-1 py-2.5`}
      >
        {busy ? "Logging in…" : "Log in"}
      </button>
    </form>
  );
}
