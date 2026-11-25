"use client";

import { useRef, useState, type FormEvent } from "react";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Time } from "@/components/ui/Time";
import { ApiError, apiGet, apiPut } from "@/lib/api";
import { percentToRate, rateToPercent } from "@/lib/percent";
import type { Assumptions } from "@/lib/types";
import { BUTTON_PRIMARY, CARD, INPUT } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

type Kind = "percent" | "money";
type FieldDef = { name: keyof Assumptions; label: string; kind: Kind; optional: boolean; hint: string };

// Optional = may be left blank (unknown). Fees and costs may be 0 but never unknown.
const FIELDS: FieldDef[] = [
  { name: "tax_rate", label: "Tax (GST) %", kind: "percent", optional: true, hint: "Like 18. Blank = unknown (validation will need review)" },
  { name: "duty_rate", label: "Import duty %", kind: "percent", optional: true, hint: "On the product cost. Blank = unknown" },
  { name: "return_rate", label: "Expected returns %", kind: "percent", optional: true, hint: "Share of orders refunded. Blank = unknown" },
  { name: "payment_fee_rate", label: "Payment fee %", kind: "percent", optional: false, hint: "Your payment gateway's percentage" },
  { name: "payment_fee_fixed", label: "Fixed payment fee", kind: "money", optional: false, hint: "Per order, like 3.00" },
  { name: "store_fee_rate", label: "Store fee %", kind: "percent", optional: false, hint: "Marketplace or platform fee" },
  { name: "packaging_cost", label: "Packaging per order", kind: "money", optional: false, hint: "Like 15.00 (0 if none)" },
  { name: "fulfillment_cost", label: "Fulfilment per order", kind: "money", optional: false, hint: "Picking and packing, like 20.00" },
  { name: "ad_cost_per_order", label: "Advertising per order", kind: "money", optional: true, hint: "Blank = unknown" },
  { name: "target_margin", label: "Target contribution margin %", kind: "percent", optional: false, hint: "Below this, a product needs review" },
];

const MONEY = /^\d{1,10}(\.\d{1,2})?$/;

function initial(a: Assumptions | null, f: FieldDef): string {
  const value = a ? (a[f.name] as string | null) : null;
  if (value === null || value === undefined) return "";
  return f.kind === "percent" ? rateToPercent(value) : value;
}

function shown(a: Assumptions, f: FieldDef): string {
  const value = a[f.name] as string | null;
  if (value === null) return "Unknown";
  return f.kind === "percent" ? `${rateToPercent(value)}%` : `${value} ${a.currency}`;
}

/** Store-wide pricing settings. Saving creates a new version; old calculations keep the
 * settings they were made with. Only admins can change them. */
export function PricingSettings({ isAdmin }: { isAdmin: boolean }) {
  // null = nothing saved yet (404); undefined = still loading.
  const { data, error, retry } = useLoad<Assumptions | null>(() =>
    apiGet<Assumptions>("pricing/assumptions").catch((err: unknown) => {
      if (err instanceof ApiError && err.status === 404) return null;
      throw err;
    }),
  );
  const inFlight = useRef(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [saved, setSaved] = useState<Assumptions | null>(null);

  if (error) return <ErrorPanel message={error.message} onRetry={retry} />;
  const loading = data === undefined && !saved;
  const current = saved ?? data ?? null;

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const form = new FormData(event.currentTarget);
    const body: Record<string, unknown> = {
      currency: String(form.get("currency") ?? "").trim().toUpperCase(),
      price_includes_tax: form.get("price_includes_tax") === "on",
    };
    const problems: string[] = [];
    for (const f of FIELDS) {
      const raw = String(form.get(f.name) ?? "").trim();
      if (raw === "") {
        if (!f.optional) problems.push(`${f.label}: required (use 0 if none)`);
        body[f.name] = null;
        continue;
      }
      if (f.kind === "percent") {
        try {
          body[f.name] = percentToRate(raw);
        } catch {
          problems.push(`${f.label}: use a percentage like 18 or 5.25`);
        }
      } else if (MONEY.test(raw)) {
        body[f.name] = raw;
      } else {
        problems.push(`${f.label}: use an amount like 15.00`);
      }
    }
    if (!/^[A-Z]{3}$/.test(String(body.currency))) problems.push("Currency: use 3 letters like INR");
    if (problems.length) {
      setProblem(problems.join(". ") + ".");
      return;
    }
    inFlight.current = true;
    setBusy(true);
    setProblem(null);
    try {
      setSaved(await apiPut<Assumptions>("pricing/assumptions", body));
    } catch (err) {
      setProblem(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  if (!isAdmin) {
    if (loading) return <p className="text-sm text-stone-500">Loading settings…</p>;
    if (!current) {
      return <p className={`${CARD} text-sm text-stone-600`}>No pricing settings yet. An admin needs to set them.</p>;
    }
    return (
      <dl className={`${CARD} grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[auto_1fr]`}>
        <dt className="text-stone-500">Currency</dt>
        <dd>{current.currency}</dd>
        <dt className="text-stone-500">Selling price includes tax</dt>
        <dd>{current.price_includes_tax ? "Yes" : "No"}</dd>
        {FIELDS.map((f) => (
          <div key={f.name} className="contents">
            <dt className="text-stone-500">{f.label.replace(" %", "")}</dt>
            <dd>{shown(current, f)}</dd>
          </div>
        ))}
        <dt className="text-stone-500">Saved</dt>
        <dd>
          <Time iso={current.created_at} />
        </dd>
      </dl>
    );
  }

  if (loading) return <p className="text-sm text-stone-500">Loading settings…</p>;
  return (
    <form key={current?.id ?? "new"} onSubmit={onSubmit} noValidate className={`${CARD} flex flex-col gap-4`}>
      {!current && (
        <p className="text-sm text-stone-600">No pricing settings yet. Fill these in once; you can change them any time.</p>
      )}
      {problem && (
        <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
          {problem}
        </p>
      )}
      {saved && (
        <p role="status" className="rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
          Saved. New calculations use these settings; earlier ones keep theirs.
        </p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="flex flex-col gap-1 text-sm">
          <label htmlFor="ps-currency" className="font-medium">
            Currency
          </label>
          <input id="ps-currency" name="currency" defaultValue={current?.currency ?? "INR"} className={INPUT} />
        </div>
        <label className="flex items-center gap-2 self-end text-sm">
          <input type="checkbox" name="price_includes_tax" defaultChecked={current?.price_includes_tax ?? true} className="size-4" />
          My selling prices include tax
        </label>
        {FIELDS.map((f) => {
          const id = `ps-${f.name}`;
          return (
            <div key={f.name} className="flex flex-col gap-1 text-sm">
              <label htmlFor={id} className="font-medium">
                {f.label}
              </label>
              <input
                id={id}
                name={f.name}
                inputMode="decimal"
                defaultValue={initial(current, f)}
                aria-describedby={`${id}-hint`}
                className={INPUT}
              />
              <span id={`${id}-hint`} className="text-xs text-stone-500">
                {f.hint}
              </span>
            </div>
          );
        })}
      </div>
      {current && (
        <p className="text-xs text-stone-500">
          Current version saved <Time iso={current.created_at} />.
        </p>
      )}
      <div>
        <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
          {busy ? "Saving…" : "Save settings"}
        </button>
      </div>
    </form>
  );
}
