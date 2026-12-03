"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { AdminError, adminCall } from "@/lib/adminApi";
import type { ApiKeyRow } from "@/lib/types";
import { BUTTON_DANGER, BUTTON_PRIMARY, BUTTON_SECONDARY, CARD, INPUT } from "@/lib/ui";

const SCOPES: Record<ApiKeyRow["scope"], string> = {
  read: "Read only",
  read_write: "Read and write",
};

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString("en-IN") : "Never";
}

/** API keys for other apps (DropGenius). A new key is shown once, then only its prefix. */
export function ApiKeys() {
  const [keys, setKeys] = useState<ApiKeyRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [revoking, setRevoking] = useState<ApiKeyRow | null>(null);

  const reload = useCallback(() => {
    adminCall<ApiKeyRow[]>("GET", "api-keys")
      .then(setKeys)
      .catch((e: unknown) => setError(e instanceof AdminError ? e.message : "Something went wrong"));
  }, []);
  useEffect(reload, [reload]);

  async function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const name = String(form.get("name") ?? "").trim();
    if (!name || busy) return;
    setBusy(true);
    setError(null);
    try {
      const made = await adminCall<ApiKeyRow & { key: string }>("POST", "api-keys", {
        name,
        scope: form.get("scope") === "read_write" ? "read_write" : "read",
      });
      setCreated(made.key);
      formElement.reset();
      reload();
    } catch (e) {
      setError(e instanceof AdminError ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  async function revoke(key: ApiKeyRow) {
    setBusy(true);
    try {
      await adminCall("DELETE", `api-keys/${key.id}`);
      setRevoking(null);
      reload();
    } catch (e) {
      setError(e instanceof AdminError ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      {error && <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">{error}</p>}
      {created && (
        <div className="flex flex-col gap-2 rounded-[14px] border border-warning/40 bg-warning-tint p-5 text-label">
          <p className="font-medium">Your new key</p>
          <code className="break-all rounded bg-surface px-2 py-1 text-sm">{created}</code>
          <p className="text-sm">Copy it now. It won&apos;t be shown again.</p>
          <div className="flex gap-3">
            <button type="button" className={BUTTON_SECONDARY} onClick={() => void navigator.clipboard?.writeText(created)}>
              Copy
            </button>
            <button type="button" className={BUTTON_SECONDARY} onClick={() => setCreated(null)}>
              Done
            </button>
          </div>
        </div>
      )}
      <form onSubmit={onCreate} className={`${CARD} flex flex-wrap items-end gap-3`}>
        <label className="flex flex-col gap-1 text-sm font-medium">
          Name
          <input name="name" maxLength={100} placeholder="DropGenius" className={INPUT} />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          Access
          <select name="scope" defaultValue="read" className={INPUT}>
            <option value="read">Read only</option>
            <option value="read_write">Read and write</option>
          </select>
        </label>
        <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>Create key</button>
      </form>
      {keys && keys.length === 0 && <p className="text-sm text-label-2">No keys yet.</p>}
      {keys && keys.length > 0 && (
        <ul className="flex flex-col gap-2">
          {keys.map((k) => (
            <li key={k.id} className={`${CARD} flex flex-wrap items-center justify-between gap-3`}>
              <div className="text-sm">
                <p className="font-medium">{k.name} · {SCOPES[k.scope]}</p>
                <p className="font-mono">{k.prefix}</p>
                <p className="text-label-2">Last used: {when(k.last_used_at)}{k.revoked_at ? " · Revoked" : ""}</p>
              </div>
              {!k.revoked_at && (
                <button type="button" className={BUTTON_DANGER} onClick={() => setRevoking(k)}>Revoke</button>
              )}
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog
        open={revoking !== null}
        title="Revoke this key?"
        body="Apps using it stop working at once. This cannot be undone."
        confirmLabel="Revoke key"
        busy={busy}
        onConfirm={() => revoking && void revoke(revoking)}
        onCancel={() => setRevoking(null)}
      />
    </div>
  );
}
