// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { callsTo, routeFetch } from "@/test/fetch";

import { PricingSettings } from "./PricingSettings";

const GET = "GET /api/backend/pricing/assumptions";
const PUT = "PUT /api/backend/pricing/assumptions";
const SAVED = {
  id: "a1",
  currency: "INR",
  price_includes_tax: true,
  tax_rate: "0.1800",
  duty_rate: null,
  return_rate: "0.0500",
  payment_fee_rate: "0.0200",
  payment_fee_fixed: "3.00",
  store_fee_rate: "0.0100",
  packaging_cost: "15.00",
  fulfillment_cost: "20.00",
  ad_cost_per_order: null,
  target_margin: "0.1500",
  created_at: "2026-11-24T10:00:00Z",
};

afterEach(() => vi.unstubAllGlobals());

describe("PricingSettings", () => {
  it("is read-only for non-admins and shows unknown values as Unknown", async () => {
    routeFetch({ [GET]: { body: SAVED } });
    render(<PricingSettings isAdmin={false} />);
    expect(await screen.findByText("18%")).toBeInTheDocument(); // tax
    expect(screen.getAllByText("Unknown").length).toBe(2); // duty, advertising
    expect(screen.queryByRole("button", { name: "Save settings" })).not.toBeInTheDocument();
  });

  it("tells non-admins when nothing is set yet", async () => {
    routeFetch({ [GET]: { status: 404, body: { detail: "No pricing settings yet" } } });
    render(<PricingSettings isAdmin={false} />);
    expect(
      await screen.findByText("No pricing settings yet. An admin needs to set them."),
    ).toBeInTheDocument();
  });

  it("admin form shows percentages and sends exact rates; blank stays unknown", async () => {
    const fetchMock = routeFetch({
      [GET]: { body: SAVED },
      [PUT]: async () => Response.json({ ...SAVED, id: "a2", created_at: "2026-11-25T09:00:00Z" }),
    });
    const user = userEvent.setup();
    render(<PricingSettings isAdmin />);
    const tax = await screen.findByLabelText("Tax (GST) %");
    expect(tax).toHaveValue("18");
    await user.clear(tax);
    await user.type(tax, "5.25");
    await user.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Saved.");
    const call = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    const body = JSON.parse(String(call?.[1]?.body));
    expect(body).toMatchObject({
      currency: "INR",
      price_includes_tax: true,
      tax_rate: "0.0525",
      duty_rate: null,
      return_rate: "0.05",
      payment_fee_rate: "0.02",
      payment_fee_fixed: "3.00",
      target_margin: "0.15",
      ad_cost_per_order: null,
    });
    expect(callsTo(fetchMock, PUT)).toBe(1);
  });

  it("admin starts from an empty form when nothing is saved yet", async () => {
    routeFetch({ [GET]: { status: 404, body: { detail: "No pricing settings yet" } } });
    render(<PricingSettings isAdmin />);
    expect(await screen.findByText(/No pricing settings yet/)).toBeInTheDocument();
    expect(screen.getByLabelText("Currency")).toHaveValue("INR");
  });

  it("a bad percentage is reported, nothing is sent", async () => {
    const fetchMock = routeFetch({ [GET]: { body: SAVED } });
    const user = userEvent.setup();
    render(<PricingSettings isAdmin />);
    const fee = await screen.findByLabelText("Payment fee %");
    await user.clear(fee);
    await user.type(fee, "2,5");
    await user.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Payment fee %: use a percentage");
    expect(callsTo(fetchMock, PUT)).toBe(0);
  });
});
