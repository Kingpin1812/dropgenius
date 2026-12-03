"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { AdminError, adminCall } from "@/lib/adminApi";
import { BUTTON_DANGER } from "@/lib/ui";

export function DeleteProduct({ id, name }: { id: string; name: string }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="flex flex-col gap-2">
      {error && <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">{error}</p>}
      <div>
        <button type="button" className={BUTTON_DANGER} onClick={() => setOpen(true)}>
          Delete product
        </button>
      </div>
      <ConfirmDialog
        open={open}
        title={`Delete ${name}?`}
        body="It disappears from the shop. Past orders keep their copy."
        confirmLabel="Delete"
        busy={busy}
        onCancel={() => setOpen(false)}
        onConfirm={async () => {
          setBusy(true);
          try {
            await adminCall("DELETE", `products/${id}`);
            router.push("/admin/products");
            router.refresh();
          } catch (e) {
            setError(e instanceof AdminError ? e.message : "Something went wrong");
            setOpen(false);
          } finally {
            setBusy(false);
          }
        }}
      />
    </div>
  );
}
