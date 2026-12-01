"use client";

import { useRef, useState } from "react";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Time } from "@/components/ui/Time";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import { formatMoney } from "@/lib/money";
import type { AnalyticsSummary } from "@/lib/types";
import { BUTTON_PRIMARY, CARD } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

const PERIODS = [7, 30, 90] as const;

const UNKNOWN: Record<string, string> = {
  no_listing: "Unknown: not listed from DropGenius",
  no_cost: "Unknown: no landed cost in its validation",
  other_currency: "Unknown: its validation is in another currency",
  no_tax_rate: "Unknown: no tax rate in your pricing settings",
};

/** Display only: "0.3994" -> "39.9%". The backend computes every rate (Decimal). */
function shownRate(rate: string | null): string {
  return rate === null ? "—" : `${(Number(rate) * 100).toFixed(1)}%`;
}

function SyncButton({ onSynced }: { onSynced: () => void }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const inFlight = useRef(false);

  async function sync() {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setFailure(null);
    try {
      const r = await apiPost<{ created: number; updated: number; unchanged: number; complete: boolean }>(
        "analytics/sync",
      );
      setMessage(
        `Synced: ${r.created} new, ${r.updated} updated, ${r.unchanged} unchanged.` +
          (r.complete ? "" : " There are more orders: press Sync again."),
      );
      onSynced();
    } catch (err) {
      setMessage(null);
      setFailure(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      <button type="button" className={BUTTON_PRIMARY} disabled={busy} onClick={() => void sync()}>
        {busy ? "Syncing…" : "Sync orders from DropShop"}
      </button>
      {message && <p role="status" className="text-sm text-stone-700">{message}</p>}
      {failure && <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{failure}</p>}
    </div>
  );
}

/** Sales from DropShop orders: computed by fixed code from synced orders, never by AI.
 * Estimates (margins) are labelled; facts and hypotheses are kept apart. */
export function AnalyticsHome({ canSync }: { canSync: boolean }) {
  const [days, setDays] = useState<number>(30);
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Sales analytics</h1>
          <p className="text-sm text-stone-600">From your DropShop orders.</p>
        </div>
        <label className="flex flex-col gap-1 text-sm font-medium">
          Period
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="rounded-md border border-stone-300 bg-white px-3 py-2 text-base"
          >
            {PERIODS.map((d) => (
              <option key={d} value={d}>Last {d} days</option>
            ))}
          </select>
        </label>
      </div>
      <AnalyticsReport key={days} days={days} canSync={canSync} />
    </div>
  );
}

/** One period's report (remounted when the period changes, so it loads that period). */
function AnalyticsReport({ days, canSync }: { days: number; canSync: boolean }) {
  const view = useLoad(() => apiGet<AnalyticsSummary>(`analytics/summary?days=${days}`));
  const data = view.data;
  return (
    <>
      <p className="text-sm text-stone-600">
        {data?.last_synced_at ? (
          <>Last synced <Time iso={data.last_synced_at} />.</>
        ) : data ? (
          "Not synced yet."
        ) : null}
      </p>
      {canSync && <SyncButton onSynced={view.retry} />}
      {view.error && <ErrorPanel message={view.error.message} onRetry={view.retry} />}
      {!data && !view.error && <p className="text-sm text-stone-500">Loading…</p>}
      {data && (
        <>
          <p className="text-xs text-stone-500">{data.revenue_basis}</p>
          {data.summary.currencies.length === 0 && (
            <p className={`${CARD} text-sm text-stone-600`}>No orders in this period.</p>
          )}
          {data.summary.currencies.map((c) => (
            <section key={c.currency} aria-label={`Sales in ${c.currency}`} className="grid gap-3 sm:grid-cols-4">
              <div className={CARD}>
                <p className="text-xs text-stone-500">Revenue</p>
                <p className="text-xl font-semibold">{formatMoney(c.revenue, c.currency)}</p>
                <p className="text-xs text-stone-500">
                  Previous {days} days: {formatMoney(c.previous_revenue, c.currency)}
                  {c.revenue_change_pct !== null && ` (${Number(c.revenue_change_pct) >= 0 ? "+" : ""}${Number(c.revenue_change_pct).toFixed(1)}%)`}
                </p>
              </div>
              <div className={CARD}>
                <p className="text-xs text-stone-500">Paid orders</p>
                <p className="text-xl font-semibold">{c.paid_orders}</p>
                <p className="text-xs text-stone-500">{c.pending} pending (not revenue)</p>
              </div>
              <div className={CARD}>
                <p className="text-xs text-stone-500">Average order</p>
                <p className="text-xl font-semibold">{formatMoney(c.average_order_value, c.currency)}</p>
                <p className="text-xs text-stone-500">{c.units} units sold</p>
              </div>
              <div className={CARD}>
                <p className="text-xs text-stone-500">Cancelled</p>
                <p className="text-xl font-semibold">{c.cancelled}</p>
                <p className="text-xs text-stone-500">
                  After payment: {shownRate(c.cancel_rate)} of paid orders · {c.unpaid_expired} unpaid checkouts expired
                </p>
              </div>
            </section>
          ))}
          {data.summary.notes.length > 0 && (
            <section aria-labelledby="notes-heading" className={`${CARD} flex flex-col gap-2 text-sm`}>
              <h2 id="notes-heading" className="font-semibold">What the numbers say</h2>
              <ul className="flex flex-col gap-1">
                {data.summary.notes.map((n, i) => (
                  <li key={i}>
                    <span className={`mr-2 rounded px-1.5 py-0.5 text-xs ${n.kind === "fact" ? "bg-stone-100" : "bg-amber-100 text-amber-900"}`}>
                      {n.kind === "fact" ? "Fact" : "To check"}
                    </span>
                    {n.text}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {data.summary.products.length > 0 && (
            <section aria-labelledby="products-heading" className="flex flex-col gap-2">
              <h2 id="products-heading" className="text-lg font-semibold">Products</h2>
              <div className="overflow-x-auto rounded-lg border border-stone-200 bg-white">
                <table className="w-full text-left text-sm">
                  <thead className="bg-stone-50 text-stone-600">
                    <tr>
                      <th className="px-3 py-2 font-medium">Product</th>
                      <th className="px-3 py-2 font-medium">Units</th>
                      <th className="px-3 py-2 font-medium">Revenue</th>
                      <th className="px-3 py-2 font-medium">Gross margin (estimate, before fees)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-200">
                    {data.summary.products.map((p) => (
                      <tr key={`${p.currency}-${p.sku}`}>
                        <td className="px-3 py-2">
                          {p.name} <span className="text-xs text-stone-500">{p.sku}</span>
                        </td>
                        <td className="px-3 py-2">{p.units}</td>
                        <td className="px-3 py-2">{formatMoney(p.revenue, p.currency)}</td>
                        <td className="px-3 py-2">
                          {p.gross_margin === null ? (
                            (UNKNOWN[p.unknown_reason ?? "no_listing"] ?? "Unknown")
                          ) : (
                            <>
                              {formatMoney(p.gross_margin, p.currency)} ({shownRate(p.margin_rate)})
                              {p.landed_cost !== null && p.cost_from !== null && (
                                <span className="block text-xs text-stone-500">
                                  Landed cost {formatMoney(p.landed_cost, p.currency)} from the validation of{" "}
                                  <Time iso={p.cost_from} />
                                </span>
                              )}
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
          <section aria-labelledby="marketing-heading" className={`${CARD} flex flex-col gap-2 text-sm`}>
            <h2 id="marketing-heading" className="font-semibold">Marketing activity</h2>
            {Object.keys(data.marketing).length === 0 ? (
              <p className="text-stone-600">No marketing drafts yet.</p>
            ) : (
              <ul>
                {Object.entries(data.marketing).map(([channel, counts]) => (
                  <li key={channel}>
                    {channel}: {Object.entries(counts).map(([s, n]) => `${n} ${s}`).join(", ")}
                  </li>
                ))}
              </ul>
            )}
            {!data.ads_connected && (
              <p className="text-stone-500">No ad platform is connected, so there is no ad spend or click data.</p>
            )}
          </section>
          {data.summary.countries.length > 0 && (
            <section aria-labelledby="countries-heading" className={`${CARD} text-sm`}>
              <h2 id="countries-heading" className="font-semibold">Paid orders by country</h2>
              <p>{data.summary.countries.map((c) => `${c.country}: ${c.paid_orders}`).join(" · ")}</p>
            </section>
          )}
        </>
      )}
    </>
  );
}
