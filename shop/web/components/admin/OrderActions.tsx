"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { AdminError, adminCall } from "@/lib/adminApi";
import type { Order } from "@/lib/types";
import { BUTTON_DANGER, BUTTON_PRIMARY } from "@/lib/ui";

export function OrderActions({ order }: { order: Pick<Order, "id" | "status"> }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function act(action: "ship" | "cancel") {
    setBusy(true);
    setError(null);
    try {
      await adminCall("POST", `orders/${order.id}/${action}`);
      setConfirming(false);
      router.refresh();
    } catch (e) {
      setError(e instanceof AdminError ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  const canCancel = order.status === "pending" || order.status === "paid";
  return (
    <div className="flex flex-col gap-3">
      {error && <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">{error}</p>}
      <div className="flex flex-wrap gap-3">
        {order.status === "paid" && (
          <button type="button" disabled={busy} className={BUTTON_PRIMARY} onClick={() => void act("ship")}>
            Mark shipped
          </button>
        )}
        {canCancel && (
          <button type="button" disabled={busy} className={BUTTON_DANGER} onClick={() => setConfirming(true)}>
            Cancel order
          </button>
        )}
      </div>
      <ConfirmDialog
        open={confirming}
        title="Cancel this order?"
        body="The stock goes back to the products. A paid test order is not refunded (no money moved)."
        confirmLabel="Yes, cancel it"
        busy={busy}
        onConfirm={() => void act("cancel")}
        onCancel={() => setConfirming(false)}
      />
    </div>
  );
}
