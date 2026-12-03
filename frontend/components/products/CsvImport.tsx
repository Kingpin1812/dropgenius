"use client";

import { useRef, useState, type ChangeEvent } from "react";

import { ApiError, apiPost } from "@/lib/api";
import type { ImportResult } from "@/lib/types";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, CARD } from "@/lib/ui";

const MAX_BYTES = 200 * 1024;

type PreviewRow = {
  supplier?: { name?: string };
  product_match?: string;
  unit_price?: string | null;
  currency?: string | null;
};

/** Check the file first (nothing is saved), then import all rows or none. */
export function CsvImport({ productId, onImported }: { productId: string; onImported: () => void }) {
  const [csv, setCsv] = useState<string | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ kind: "error" | "done"; text: string } | null>(null);
  const inFlight = useRef(false);

  async function onFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    setResult(null);
    setMessage(null);
    setCsv(null);
    if (!file) return;
    if (file.size > MAX_BYTES) {
      setMessage({ kind: "error", text: "The file is larger than 200 KB. Split it into smaller files." });
      return;
    }
    setCsv(await file.text());
  }

  async function send(preview: boolean) {
    if (csv === null || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setMessage(null);
    try {
      const res = await apiPost<ImportResult>(`products/${productId}/offers/import`, { csv, preview });
      if (preview) {
        setResult(res);
      } else {
        setMessage({ kind: "done", text: `Imported ${res.created} offers.` });
        setResult(null);
        setCsv(null);
        onImported();
      }
    } catch (err) {
      setMessage({ kind: "error", text: err instanceof ApiError ? err.message : "Something went wrong" });
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  const clean = result !== null && result.errors.length === 0 && result.rows > 0;
  const rows = (result?.preview ?? []) as PreviewRow[];
  return (
    <section className={`${CARD} flex flex-col gap-3`} aria-labelledby="csv-heading">
      <h3 id="csv-heading" className="font-semibold">
        Import offers from a CSV file
      </h3>
      <p className="text-xs text-label-2">
        Up to 200 rows and 200 KB. Start from the{" "}
        <a href="/supplier-offers-template.csv" download className="underline underline-offset-2">
          template
        </a>
        . Nothing is saved until you press Import, and a file with any problem is not imported at all.
      </p>
      <label className="flex flex-col gap-1 text-sm font-medium">
        CSV file
        <input type="file" accept=".csv,text/csv" onChange={onFile} className="text-sm font-normal" />
      </label>
      {message?.kind === "error" && (
        <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">
          {message.text}
        </p>
      )}
      {message?.kind === "done" && (
        <p role="status" className="rounded-[10px] bg-success-tint px-3 py-2 text-sm text-success">
          {message.text}
        </p>
      )}
      <div>
        <button type="button" onClick={() => send(true)} disabled={csv === null || busy} className={BUTTON_SECONDARY}>
          {busy && !clean ? "Checking…" : "Check file"}
        </button>
      </div>

      {result && result.errors.length > 0 && (
        <table aria-label="Problems in the file" className="w-full text-left text-sm">
          <thead className="text-xs uppercase text-label-2">
            <tr>
              <th className="py-1 pr-4 font-medium">Row</th>
              <th className="py-1 pr-4 font-medium">Column</th>
              <th className="py-1 font-medium">Problem</th>
            </tr>
          </thead>
          <tbody>
            {result.errors.map((e, i) => (
              <tr key={i}>
                <td className="py-1 pr-4 tabular-nums">{e.row === 0 ? "File" : e.row}</td>
                <td className="py-1 pr-4">{e.field ?? "—"}</td>
                <td className="py-1">{e.message}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {clean && (
        <>
          <table aria-label="Rows to import" className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-label-2">
              <tr>
                <th className="py-1 pr-4 font-medium">Supplier</th>
                <th className="py-1 pr-4 font-medium">Product</th>
                <th className="py-1 font-medium">Price</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>
                  <td className="py-1 pr-4 [overflow-wrap:anywhere]">{r.supplier?.name ?? "—"}</td>
                  <td className="py-1 pr-4 [overflow-wrap:anywhere]">{r.product_match ?? "—"}</td>
                  <td className="py-1">{r.unit_price && r.currency ? `${r.unit_price} ${r.currency}` : "Unknown"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div>
            <button type="button" onClick={() => send(false)} disabled={busy} className={BUTTON_PRIMARY}>
              {busy ? "Importing…" : `Import ${result.rows} offers`}
            </button>
          </div>
        </>
      )}
    </section>
  );
}
