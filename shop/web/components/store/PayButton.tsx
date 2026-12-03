"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { detailOf, UNREACHABLE } from "@/lib/detail";
import { BUTTON_PRIMARY } from "@/lib/ui";

/** Test-mode payment: marks the order paid. No card or bank details exist anywhere. */
export function PayButton({ orderId }: { orderId: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [paid, setPaid] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inFlight = useRef(false);

  async function pay() {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`/api/store/orders/${orderId}/pay`, { method: "POST" });
      if (!res.ok) {
        setError(detailOf(await res.json().catch(() => null)));
        inFlight.current = false;
        return;
      }
      // Paid: stay disabled until the refreshed page replaces this button.
      setPaid(true);
      router.refresh();
    } catch {
      setError(UNREACHABLE);
      inFlight.current = false;
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-2">
      {error && (
        <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}
      <div>
        <button type="button" onClick={pay} disabled={busy || paid} className={BUTTON_PRIMARY}>
          {paid ? "Paid" : busy ? "Paying…" : "Pay (test mode)"}
        </button>
      </div>
      <p className="text-sm text-label-2">Test mode — no money moves</p>
    </div>
  );
}
