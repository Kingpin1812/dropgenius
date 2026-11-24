import { ExternalLink } from "@/components/ui/ExternalLink";
import { Time } from "@/components/ui/Time";
import { formatMoney } from "@/lib/money";
import type { ComparedOffer, Comparison, Offer, VerificationStatus } from "@/lib/types";
import { CARD } from "@/lib/ui";

type Row = { offer: Offer; compared: ComparedOffer };

const MISSING_LABELS: Record<string, string> = {
  unit_price: "unit price",
  shipping_cost: "shipping cost",
  moq: "MOQ",
  delivery: "delivery time",
  return_policy: "return policy",
  rating: "rating",
  source_url: "source link",
};

const VERIFICATION: Record<VerificationStatus, { label: string; tone: string }> = {
  unverified: { label: "Unverified", tone: "bg-stone-100 text-stone-700" },
  partially_verified: { label: "Partly verified", tone: "bg-amber-50 text-amber-800" },
  verified: { label: "Verified", tone: "bg-emerald-50 text-emerald-800" },
};

export function VerificationBadge({ status }: { status: VerificationStatus }) {
  const v = VERIFICATION[status] ?? VERIFICATION.unverified;
  return (
    <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${v.tone}`}>
      {v.label}
    </span>
  );
}

function delivery(o: Offer): string {
  if (o.delivery_min_days !== null && o.delivery_max_days !== null) {
    return `${o.delivery_min_days}–${o.delivery_max_days} days`;
  }
  if (o.delivery_max_days !== null) return `up to ${o.delivery_max_days} days`;
  return "Unknown";
}

function rating(o: Offer): string {
  if (o.rating === null) return "Unknown";
  return o.rating_count === null ? o.rating : `${o.rating} (${o.rating_count})`;
}

const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function OffersTable({ rows, actions }: { rows: Row[]; actions?: (offer: Offer) => React.ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-stone-200 bg-white">
      <table className="w-full min-w-[64rem] text-left text-sm">
        <thead className="border-b border-stone-200 text-xs uppercase tracking-wide text-stone-500">
          <tr>
            <th className="px-3 py-2 font-medium">Rank</th>
            <th className="px-3 py-2 font-medium">Supplier</th>
            <th className="px-3 py-2 font-medium">Product</th>
            <th className="px-3 py-2 font-medium">Unit price</th>
            <th className="px-3 py-2 font-medium">Shipping</th>
            <th className="px-3 py-2 font-medium">Landed cost</th>
            <th className="px-3 py-2 font-medium">MOQ</th>
            <th className="px-3 py-2 font-medium">Delivery</th>
            <th className="px-3 py-2 font-medium">Rating</th>
            <th className="px-3 py-2 font-medium">Confidence</th>
            <th className="px-3 py-2 font-medium">Source</th>
            {actions && <th className="px-3 py-2 font-medium">Action</th>}
          </tr>
        </thead>
        <tbody className="divide-y divide-stone-100">
          {rows.map(({ offer: o, compared: c }) => (
            <tr key={o.id} className="align-top">
              <td className="px-3 py-3 font-semibold tabular-nums">{c.rank ? `#${c.rank}` : "—"}</td>
              <td className="max-w-[12rem] px-3 py-3">
                <span className="block font-medium [overflow-wrap:anywhere]">{o.supplier.name}</span>
                <span className="mt-1 flex flex-wrap gap-1">
                  <VerificationBadge status={o.supplier.verification_status} />
                  {o.is_preferred && (
                    <span className="inline-flex rounded-full bg-sky-50 px-2 py-0.5 text-xs font-medium text-sky-800">
                      Preferred
                    </span>
                  )}
                </span>
              </td>
              <td className="max-w-[12rem] px-3 py-3 [overflow-wrap:anywhere]">
                {o.product_match}
                <span className="block text-xs text-stone-500">
                  Returns: {o.return_policy ?? "Unknown"}
                </span>
              </td>
              <td className="px-3 py-3 tabular-nums">{formatMoney(o.unit_price, o.currency)}</td>
              <td className="px-3 py-3 tabular-nums">{formatMoney(o.shipping_cost, o.currency)}</td>
              <td className="px-3 py-3 font-medium tabular-nums">
                {formatMoney(c.landed_cost, c.currency)}
              </td>
              <td className="px-3 py-3 tabular-nums">{o.moq ?? "Unknown"}</td>
              <td className="px-3 py-3">
                {delivery(o)}
                {o.shipping_destination && (
                  <span className="block text-xs text-stone-500">Ships to {o.shipping_destination}</span>
                )}
              </td>
              <td className="px-3 py-3">{rating(o)}</td>
              <td className="max-w-[14rem] px-3 py-3">
                <span className="font-medium">{capitalize(c.confidence)}</span>
                <span className="block text-xs text-stone-500">
                  {c.missing.length
                    ? `Missing: ${c.missing.map((m) => MISSING_LABELS[m] ?? m).join(", ")}`
                    : "Nothing missing"}
                </span>
                {c.reasons.length > 0 && (
                  <ul className="mt-1 list-disc pl-4 text-xs text-stone-600">
                    {c.reasons.map((r) => (
                      <li key={r}>{r}</li>
                    ))}
                  </ul>
                )}
              </td>
              <td className="px-3 py-3">
                {o.source_url ? <ExternalLink href={o.source_url}>Source</ExternalLink> : "No link"}
                <span className="block text-xs text-stone-500">
                  Quoted {o.quoted_at ? <Time iso={o.quoted_at} /> : "Unknown"}
                </span>
                {o.expires_at && (
                  <span className="block text-xs text-stone-500">
                    Valid until <Time iso={o.expires_at} />
                  </span>
                )}
              </td>
              {actions && <td className="px-3 py-3">{actions(o)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Section({ title, rows, actions }: { title: string; rows: Row[]; actions?: (offer: Offer) => React.ReactNode }) {
  const id = `section-${title.replace(/\W+/g, "-").toLowerCase()}`;
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2">
      <h3 id={id} className="font-semibold">
        {title}
      </h3>
      <OffersTable rows={rows} actions={actions} />
    </section>
  );
}

/** Offers grouped by currency (never converted, never ranked across currencies), then
 * the offers that cannot be ranked because their price or shipping is unknown. */
export function ComparisonTable({
  comparison,
  actions,
}: {
  comparison: Comparison;
  actions?: (offer: Offer) => React.ReactNode;
}) {
  if (comparison.offers.length === 0) {
    return <p className={`${CARD} text-sm text-stone-600`}>No supplier offers yet. Add one or import a CSV.</p>;
  }
  const ranked = comparison.offers.filter((r) => r.compared.rank !== null);
  const unranked = comparison.offers.filter((r) => r.compared.rank === null);
  const currencies = [...new Set(ranked.map((r) => r.compared.currency ?? ""))];

  return (
    <div className="flex flex-col gap-6">
      <p className="text-sm text-stone-600">
        Landed cost = unit price + shipping. Offers in different currencies are never converted
        or compared with each other. &quot;Unknown&quot; means the supplier has not told us.
      </p>
      {currencies.map((currency) => (
        <Section
          key={currency}
          title={`Prices in ${currency}`}
          rows={ranked.filter((r) => r.compared.currency === currency)}
          actions={actions}
        />
      ))}
      {unranked.length > 0 && (
        <Section title="Not ranked (price or shipping unknown)" rows={unranked} actions={actions} />
      )}
    </div>
  );
}
