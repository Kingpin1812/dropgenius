"use client";

import { useRef, useState, type FormEvent } from "react";

import { StatusBadge } from "@/components/ui/StatusBadge";
import { Time } from "@/components/ui/Time";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import { statusLabel } from "@/lib/format";
import { formatMoney } from "@/lib/money";
import { rateToPercent } from "@/lib/percent";
import type { Validation } from "@/lib/types";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, CARD, INPUT } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

import { OverrideDialog } from "./OverrideDialog";

const PRICE = /^\d{1,10}(\.\d{1,2})?$/;

type Kind = "money" | "rate" | "times";
const ROWS: { key: string; label: string; kind: Kind }[] = [
  { key: "gross_price", label: "Customer pays", kind: "money" },
  { key: "net_price", label: "Net revenue (after tax)", kind: "money" },
  { key: "landed_cost", label: "Landed cost", kind: "money" },
  { key: "payment_fee", label: "Payment fee", kind: "money" },
  { key: "store_fee", label: "Store fee", kind: "money" },
  { key: "returns_allowance", label: "Returns allowance", kind: "money" },
  { key: "gross_margin", label: "Gross margin", kind: "money" },
  { key: "gross_margin_rate", label: "Gross margin %", kind: "rate" },
  { key: "contribution_before_ads", label: "Contribution before ads", kind: "money" },
  { key: "contribution", label: "Contribution", kind: "money" },
  { key: "contribution_rate", label: "Contribution margin %", kind: "rate" },
  { key: "break_even_roas", label: "Break-even ROAS", kind: "times" },
  { key: "break_even_price", label: "Break-even price", kind: "money" },
];

const INPUT_LABELS: Record<string, string> = {
  selling_price: "selling price",
  tax_rate: "tax rate",
  unit_cost: "unit cost",
  shipping_cost: "shipping cost",
  duty_rate: "import duty",
  return_rate: "return rate",
  ad_cost_per_order: "advertising per order",
};

/** Display only: the backend calculated these exactly. */
function show(value: unknown, kind: Kind, currency: string | null, unreachable: boolean): string {
  if (unreachable) return "Not reachable";
  if (value === null || value === undefined) return "Unknown";
  const text = String(value);
  if (kind === "money") return formatMoney(text, currency);
  if (kind === "rate") return `${Number(rateToPercent(text)).toFixed(1)}%`;
  return `${text}×`;
}

function Result({ v, productStatus }: { v: Validation; productStatus: string }) {
  const currency = typeof v.inputs.store_currency === "string" ? v.inputs.store_currency : null;
  return (
    <section aria-label="Latest calculation" className={`${CARD} flex flex-col gap-3`}>
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-sm font-medium">Recommendation:</span>
        <StatusBadge status={v.recommendation} />
        <span className="text-sm text-stone-600">
          at {formatMoney(v.selling_price, currency)} · calculated <Time iso={v.created_at} />
        </span>
      </div>
      {v.override_kept && (
        <p className="rounded-md bg-sky-50 px-3 py-2 text-sm text-sky-900">
          An admin decision ({statusLabel(productStatus)}) stands: this calculation did not change the
          product status.
        </p>
      )}
      {v.reasons.length > 0 && (
        <ul className="list-disc pl-5 text-sm text-amber-900">
          {v.reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      )}
      <p className="text-xs text-stone-500">
        Preferred offer from {v.offer.supplier_name} ({v.offer.product_match}) · Pricing settings
        saved at the time of this calculation · {v.pricing_version}, {v.risk_version}
      </p>
      {v.missing.length > 0 && (
        <p className="text-sm text-stone-700">
          Unknown inputs: {v.missing.map((m) => INPUT_LABELS[m] ?? m).join(", ")}. Values that need them show
          &quot;Unknown&quot;.
        </p>
      )}
      <div className="overflow-x-auto">
        <table className="w-full min-w-[32rem] text-left text-sm">
          <tbody className="divide-y divide-stone-100">
            {ROWS.map((row) => (
              <tr key={row.key} className="align-top">
                <td className="py-2 pr-4 font-medium">{row.label}</td>
                <td className="py-2 pr-4 tabular-nums">
                  {show(v.results[row.key], row.kind, currency, (v.unreachable ?? []).includes(row.key))}
                </td>
                <td className="py-2 text-xs text-stone-500">{v.formulas[row.key] ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/** Work out a product's economics at a selling price (plain calculation, no AI). */
export function ValidationPanel({
  productId,
  canAct,
  isAdmin,
  productStatus,
  onChanged,
}: {
  productId: string;
  canAct: boolean;
  isAdmin: boolean;
  /** The product's real status (it can differ from a calculation's recommendation). */
  productStatus: string;
  /** Called after a calculation or override, so the page can reload the product. */
  onChanged?: () => void;
}) {
  const history = useLoad(() => apiGet<Validation[]>(`products/${productId}/validations`));
  const [latest, setLatest] = useState<Validation | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [overriding, setOverriding] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const inFlight = useRef(false);

  const shown = latest ?? history.data?.[0] ?? null;
  const older = (history.data ?? []).filter((h) => h.id !== shown?.id);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const price = String(new FormData(event.currentTarget).get("selling_price") ?? "").trim();
    if (!PRICE.test(price) || Number(price) === 0) {
      setError("Use a price like 999.00");
      return;
    }
    inFlight.current = true;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      setLatest(await apiPost<Validation>(`products/${productId}/validations`, { selling_price: price }));
      history.retry();
      onChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <section className="flex flex-col gap-3" aria-labelledby="validation-heading">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="validation-heading" className="text-lg font-semibold">
          Costs and margin
        </h2>
        {isAdmin && shown && (
          <button type="button" className={BUTTON_SECONDARY} onClick={() => setOverriding(true)}>
            Override decision
          </button>
        )}
      </div>
      <p className="text-sm text-stone-600">
        Uses the preferred supplier offer and your pricing settings. Unknown tax, duty, returns or
        shipping always means &quot;needs review&quot;.
      </p>
      {canAct && (
        <form onSubmit={onSubmit} noValidate className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1 text-sm">
            <label htmlFor="selling-price" className="font-medium">
              Selling price
            </label>
            <input id="selling-price" name="selling_price" inputMode="decimal" className={INPUT} />
          </div>
          <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
            {busy ? "Calculating…" : "Calculate"}
          </button>
        </form>
      )}
      {error && (
        <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
          {notice}
        </p>
      )}
      {shown && <Result v={shown} productStatus={productStatus} />}
      {older.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-stone-600">Earlier calculations ({older.length})</summary>
          <ul className="mt-2 flex flex-col gap-1">
            {older.map((h) => (
              <li key={h.id} className="flex flex-wrap gap-x-3">
                <Time iso={h.created_at} />
                <span>{statusLabel(h.recommendation)}</span>
                <span>at {formatMoney(h.selling_price, String(h.inputs.store_currency ?? ""))}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
      {overriding && shown && (
        <OverrideDialog
          productId={productId}
          current={
            (["approved", "needs_review", "rejected"].includes(productStatus)
              ? productStatus
              : shown.recommendation) as "approved" | "needs_review" | "rejected"
          }
          onCancel={() => setOverriding(false)}
          onDone={(status) => {
            setOverriding(false);
            setNotice(`Status set to ${statusLabel(status)}. The reason is in the audit log.`);
            onChanged?.();
          }}
        />
      )}
    </section>
  );
}
