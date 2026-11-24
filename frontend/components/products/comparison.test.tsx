// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Comparison, ComparedOffer, Offer } from "@/lib/types";

import { ComparisonTable } from "./ComparisonTable";

const NOW = "2026-11-23T10:00:00Z";
let n = 0;

function row(offer: Partial<Offer>, compared: Partial<ComparedOffer>) {
  n += 1;
  const id = `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
  const fullOffer: Offer = {
    id,
    product_id: "p1",
    supplier: {
      id: `s${n}`,
      name: `Supplier ${n}`,
      website: null,
      country: null,
      verification_status: "unverified",
      created_at: NOW,
    },
    source: "manual",
    product_match: `Fan ${n}`,
    unit_price: "100.00",
    currency: "INR",
    moq: 10,
    shipping_cost: "20.00",
    shipping_destination: null,
    delivery_min_days: 3,
    delivery_max_days: 7,
    return_policy: null,
    rating: null,
    rating_count: null,
    source_url: "https://supplier.example.com/fan",
    quoted_at: NOW,
    expires_at: null,
    notes: null,
    is_preferred: false,
    created_at: NOW,
    ...offer,
  };
  const fullCompared: ComparedOffer = {
    offer_id: id,
    landed_cost: "120.00",
    currency: fullOffer.currency,
    rank: 1,
    missing: [],
    confidence: "medium",
    reasons: [],
    ...compared,
  };
  return { offer: fullOffer, compared: fullCompared };
}

function comparison(rows: ReturnType<typeof row>[]): Comparison {
  return { version: "supplier-compare-v1", currencies: ["INR", "USD"], offers: rows };
}

describe("ComparisonTable", () => {
  it("groups by currency and never mixes ranks", () => {
    const data = comparison([
      row({ product_match: "Cheap INR fan" }, { rank: 1 }),
      row({ product_match: "Dear INR fan", unit_price: "500.00" }, { rank: 2, landed_cost: "520.00" }),
      row({ product_match: "USD fan", currency: "USD", unit_price: "2.00", shipping_cost: "1.00" }, { rank: 1, landed_cost: "3.00", currency: "USD" }),
    ]);
    render(<ComparisonTable comparison={data} />);
    const inr = screen.getByRole("region", { name: "Prices in INR" });
    const usd = screen.getByRole("region", { name: "Prices in USD" });
    expect(within(inr).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0].textContent)).toEqual(["#1", "#2"]);
    expect(within(usd).getByText("USD fan")).toBeInTheDocument();
    expect(within(inr).queryByText("USD fan")).not.toBeInTheDocument();
  });

  it("shows Unknown for missing fields and lists them", () => {
    const data = comparison([
      row(
        { moq: null, delivery_min_days: null, delivery_max_days: null, rating: null, quoted_at: null },
        { missing: ["moq", "delivery", "rating"], reasons: ["Supplier not verified"], confidence: "low" },
      ),
    ]);
    render(<ComparisonTable comparison={data} />);
    const cells = within(screen.getAllByRole("row")[1]);
    expect(cells.getAllByText("Unknown")).toHaveLength(3); // MOQ, delivery, rating
    expect(cells.getByText(/Quoted\s+Unknown/)).toBeInTheDocument();
    expect(cells.getByText("Missing: MOQ, delivery time, rating")).toBeInTheDocument();
    expect(cells.getByText("Low")).toBeInTheDocument();
    expect(cells.getByText("Supplier not verified")).toBeInTheDocument();
  });

  it("lists unranked offers with the reason", () => {
    const data = comparison([
      row(
        { product_match: "No shipping fan", shipping_cost: null },
        {
          rank: null,
          landed_cost: null,
          missing: ["shipping_cost"],
          reasons: ["Shipping cost unknown, so landed cost unknown"],
        },
      ),
    ]);
    render(<ComparisonTable comparison={data} />);
    const unranked = screen.getByRole("region", { name: "Not ranked (price or shipping unknown)" });
    expect(within(unranked).getByText("No shipping fan")).toBeInTheDocument();
    expect(within(unranked).getByText("Shipping cost unknown, so landed cost unknown")).toBeInTheDocument();
  });

  it("links the source only for http(s) and shows verification and preferred badges", () => {
    const data = comparison([
      row(
        {
          source_url: "javascript:alert(1)",
          is_preferred: true,
          supplier: {
            id: "sv",
            name: "Verified Co",
            website: null,
            country: null,
            verification_status: "verified",
            created_at: NOW,
          },
        },
        {},
      ),
    ]);
    const { container } = render(<ComparisonTable comparison={data} />);
    expect(container.querySelector('a[href^="javascript"]')).toBeNull();
    expect(screen.getByText("Verified")).toBeInTheDocument();
    expect(screen.getByText("Preferred")).toBeInTheDocument();
  });

  it("shows expiry, destination and return policy", () => {
    // Review I-4: freshness, destination and return terms were stored but never shown.
    const data = comparison([
      row(
        { expires_at: "2026-11-01T00:00:00Z", shipping_destination: "IN", return_policy: "30-day returns" },
        { reasons: ["Quote expired"], confidence: "low" },
      ),
    ]);
    render(<ComparisonTable comparison={data} />);
    const cells = within(screen.getAllByRole("row")[1]);
    expect(cells.getByText(/Valid until/)).toBeInTheDocument();
    expect(cells.getByTitle("2026-11-01T00:00:00Z")).toBeInTheDocument();
    expect(cells.getByText("Ships to IN")).toBeInTheDocument();
    expect(cells.getByText("Returns: 30-day returns")).toBeInTheDocument();
    expect(cells.getByText("Quote expired")).toBeInTheDocument();
  });

  it("says so when there are no offers yet", () => {
    render(<ComparisonTable comparison={{ version: "v", currencies: [], offers: [] }} />);
    expect(screen.getByText("No supplier offers yet. Add one or import a CSV.")).toBeInTheDocument();
  });
});
