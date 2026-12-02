// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AnalyticsSummary } from "@/lib/types";
import { callsTo, routeFetch } from "@/test/fetch";

import { AnalyticsHome } from "./AnalyticsHome";

const SUMMARY = "GET /api/backend/analytics/summary";
const SYNC = "POST /api/backend/analytics/sync";

const DATA: AnalyticsSummary = {
  summary: {
    days: 30,
    start: "2026-11-01T00:00:00Z",
    end: "2026-12-01T00:00:00Z",
    currencies: [
      {
        currency: "INR",
        paid_orders: 2,
        revenue: "4495.50",
        average_order_value: "2247.75",
        units: 5,
        cancelled: 1,
        cancel_rate: "0.3333",
        unpaid_expired: 2,
        pending: 1,
        previous_paid_orders: 1,
        previous_revenue: "1998.00",
        revenue_change_pct: "125.0000",
      },
    ],
    products: [
      { sku: "DG-FAN", name: "Neck fan", currency: "INR", units: 4, revenue: "3996.00", net_revenue: "3996.00", landed_cost: "600.00", cost_from: "2026-10-20T00:00:00Z", gross_margin: "1596.00", margin_rate: "0.3994", unknown_reason: null },
      { sku: "LAMP-1", name: "Lamp", currency: "INR", units: 1, revenue: "499.50", net_revenue: null, landed_cost: null, cost_from: null, gross_margin: null, margin_rate: null, unknown_reason: "no_listing" },
    ],
    countries: [{ country: "IN", paid_orders: 2 }],
    notes: [
      { kind: "fact", text: "2 paid orders, revenue INR 4495.50 in the last 30 days." },
      { kind: "hypothesis", text: "33.3% of orders (INR) were cancelled: check delivery times, stock and the product description." },
    ],
  },
  marketing: { ad: { approved: 1, draft: 2 } },
  ads_connected: false,
  last_synced_at: "2026-12-01T09:00:00Z",
  revenue_basis: "Revenue is what DropShop charged (paid and shipped orders), before fees and refunds.",
};

afterEach(() => vi.unstubAllGlobals());

describe("AnalyticsHome", () => {
  it("shows KPIs, estimates as estimates, unknown margins, and facts vs things to check", async () => {
    routeFetch({ [SUMMARY]: { body: DATA } });
    render(<AnalyticsHome canSync={false} />);
    expect(await screen.findByText("5 units sold")).toBeInTheDocument();
    expect(screen.getByText("Gross margin (estimate, before fees)")).toBeInTheDocument();
    expect(screen.getByText("Unknown: not listed from DropGenius")).toBeInTheDocument();
    expect(screen.getByText(/After payment: 33.3% of paid orders · 2 unpaid checkouts expired/)).toBeInTheDocument();
    expect(screen.getByText(/Landed cost .* from the validation of/)).toBeInTheDocument();
    expect(screen.getAllByText("Fact")).toHaveLength(1);
    expect(screen.getAllByText("To check")).toHaveLength(1);
    expect(screen.getByText(/No ad platform is connected/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sync orders from DropShop" })).not.toBeInTheDocument();
  });

  it("syncs once on a double click and reloads", async () => {
    let release: () => void = () => {};
    const fetchMock = routeFetch({
      [SUMMARY]: { body: DATA },
      [SYNC]: () =>
        new Promise<Response>((resolve) => {
          release = () => resolve(Response.json({ fetched: 3, created: 2, updated: 1, unchanged: 0, complete: false }));
        }),
    });
    const user = userEvent.setup();
    render(<AnalyticsHome canSync />);
    await screen.findByText("Unknown: not listed from DropGenius");
    await user.dblClick(screen.getByRole("button", { name: "Sync orders from DropShop" }));
    release();
    expect(await screen.findByText("Synced: 2 new, 1 updated, 0 unchanged. There are more orders: press Sync again.")).toBeInTheDocument();
    expect(callsTo(fetchMock, SYNC)).toBe(1);
    await vi.waitFor(() => expect(callsTo(fetchMock, SUMMARY)).toBe(2));
  });

  it("changing the period loads that period", async () => {
    const fetchMock = routeFetch({ [SUMMARY]: { body: DATA } });
    const user = userEvent.setup();
    render(<AnalyticsHome canSync={false} />);
    await screen.findByText("Unknown: not listed from DropGenius");
    await user.selectOptions(screen.getByLabelText("Period"), "7");
    await vi.waitFor(() =>
      expect(fetchMock.mock.calls.some(([u]) => String(u).includes("days=7"))).toBe(true),
    );
  });

  it("shows an empty period plainly", async () => {
    routeFetch({ [SUMMARY]: { body: { ...DATA, summary: { ...DATA.summary, currencies: [], products: [], countries: [], notes: [] } } } });
    render(<AnalyticsHome canSync={false} />);
    expect(await screen.findByText("No orders in this period.")).toBeInTheDocument();
  });
});
