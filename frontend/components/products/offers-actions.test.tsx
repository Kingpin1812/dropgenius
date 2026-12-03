// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Comparison, Offer } from "@/lib/types";
import { callsTo, routeFetch } from "@/test/fetch";

import { ProductDetail } from "./ProductDetail";

const PID = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
const OID = "11111111-2222-4333-8444-555555555555";
const NOW = "2026-11-23T10:00:00Z";
const PRODUCT = `GET /api/backend/products/${PID}`;
const COMPARISON = `GET /api/backend/products/${PID}/comparison`;
const SUPPLIERS = "GET /api/backend/suppliers";
const ADD = `POST /api/backend/products/${PID}/offers`;
const IMPORT = `POST /api/backend/products/${PID}/offers/import`;
const PREFER = `POST /api/backend/offers/${OID}/prefer`;
const LEADS = `GET /api/backend/products/${PID}/supplier-leads`;
// The workflow panel on the product page lists runs; none yet.
const WORKFLOWS = "GET /api/backend/workflows";
// The listing panel on the product page: no listing yet, DropShop not connected.
const LISTING = `GET /api/backend/products/${PID}/listing`;
const STORE = "GET /api/backend/store/status";
const MARKETING = `GET /api/backend/products/${PID}/marketing`;

const product = {
  id: PID,
  name: "Portable neck fan",
  category: null,
  description: null,
  status: "shortlisted",
  created_at: NOW,
};
const offer: Offer = {
  id: OID,
  product_id: PID,
  supplier: {
    id: "s1",
    name: "Fan Factory",
    website: null,
    country: null,
    verification_status: "unverified",
    created_at: NOW,
  },
  source: "manual",
  product_match: "USB neck fan",
  unit_price: "100.00",
  currency: "INR",
  moq: null,
  shipping_cost: "20.00",
  shipping_destination: null,
  delivery_min_days: null,
  delivery_max_days: null,
  return_policy: null,
  rating: null,
  rating_count: null,
  source_url: null,
  quoted_at: null,
  expires_at: null,
  notes: null,
  is_preferred: false,
  created_at: NOW,
};
function comparisonWith(o: Offer): Comparison {
  return {
    version: "supplier-compare-v1",
    currencies: ["INR"],
    offers: [
      {
        offer: o,
        compared: {
          offer_id: o.id,
          landed_cost: "120.00",
          currency: "INR",
          rank: 1,
          missing: [],
          confidence: "low",
          reasons: [],
        },
      },
    ],
  };
}

afterEach(() => vi.unstubAllGlobals());

function bodyOf(mock: ReturnType<typeof routeFetch>, key: string): unknown {
  const call = mock.mock.calls.find(([u, init]) => `${init?.method ?? "GET"} ${String(u).split("?")[0]}` === key);
  return JSON.parse(String(call?.[1]?.body));
}

describe("product page actions", () => {
  it("add offer sends null for blank fields and one request on double click", async () => {
    let release: () => void = () => {};
    const fetchMock = routeFetch({
      [PRODUCT]: { body: product },
      [WORKFLOWS]: { body: [] }, [LISTING]: { body: { listing: null, suggestion: null } }, [MARKETING]: { body: { drafts: {} } }, [STORE]: { body: { provider: "dropshop", configured: false, reachable: false, scope: null, currency: null, writes: "dry_run", message: "DropShop is not connected", web_url: "" } },
      [COMPARISON]: { body: comparisonWith(offer) },
      [SUPPLIERS]: { body: [] },
      [ADD]: () =>
        new Promise<Response>((resolve) => {
          release = () => resolve(Response.json(offer, { status: 201 }));
        }),
    });
    const user = userEvent.setup();
    render(<ProductDetail id={PID} canAct />);
    await user.click(await screen.findByRole("button", { name: "Add an offer" }));
    await user.type(screen.getByLabelText("New supplier name"), "Breeze Ltd");
    await user.type(screen.getByLabelText("What they sell"), "Neck fan, white");
    await user.type(screen.getByLabelText("Unit price"), "120.50");
    await user.type(screen.getByLabelText("Currency"), "inr");
    await user.dblClick(screen.getByRole("button", { name: "Save offer" }));
    release();
    await vi.waitFor(() => expect(callsTo(fetchMock, COMPARISON)).toBe(2)); // reloaded
    expect(callsTo(fetchMock, ADD)).toBe(1);
    expect(bodyOf(fetchMock, ADD)).toMatchObject({
      supplier: { name: "Breeze Ltd" },
      product_match: "Neck fan, white",
      unit_price: "120.50",
      currency: "INR",
      moq: null,
      shipping_cost: null,
      delivery_max_days: null,
      source_url: null,
    });
    // Types into many fields: about 4–5 s alone, over the 5 s default when every test file
    // runs at once on this laptop. A longer limit, same assertions.
  }, 15_000);

  it("a mistyped number is reported, never saved as Unknown", async () => {
    // Review I-5: "100 pcs" in a number field was silently sent as null.
    const fetchMock = routeFetch({
      [PRODUCT]: { body: product },
      [WORKFLOWS]: { body: [] }, [LISTING]: { body: { listing: null, suggestion: null } }, [MARKETING]: { body: { drafts: {} } }, [STORE]: { body: { provider: "dropshop", configured: false, reachable: false, scope: null, currency: null, writes: "dry_run", message: "DropShop is not connected", web_url: "" } },
      [COMPARISON]: { body: comparisonWith(offer) },
      [SUPPLIERS]: { body: [] },
    });
    const user = userEvent.setup();
    render(<ProductDetail id={PID} canAct />);
    await user.click(await screen.findByRole("button", { name: "Add an offer" }));
    await user.type(screen.getByLabelText("New supplier name"), "Breeze Ltd");
    await user.type(screen.getByLabelText("What they sell"), "Neck fan");
    await user.type(screen.getByLabelText("MOQ"), "100 pcs");
    await user.type(screen.getByLabelText("Unit price"), "1,299.50");
    await user.click(screen.getByRole("button", { name: "Save offer" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("MOQ: use a whole number like 10");
    expect(alert).toHaveTextContent("Unit price: use a plain number like 1299.50");
    expect(callsTo(fetchMock, ADD)).toBe(0);
  });

  it("csv preview shows row errors and blocks import", async () => {
    const fetchMock = routeFetch({
      [PRODUCT]: { body: product },
      [WORKFLOWS]: { body: [] }, [LISTING]: { body: { listing: null, suggestion: null } }, [MARKETING]: { body: { drafts: {} } }, [STORE]: { body: { provider: "dropshop", configured: false, reachable: false, scope: null, currency: null, writes: "dry_run", message: "DropShop is not connected", web_url: "" } },
      [COMPARISON]: { body: comparisonWith(offer) },
      [IMPORT]: {
        body: {
          rows: 0,
          created: 0,
          errors: [{ row: 3, field: "unit_price", message: "Use a plain number like 1299.50" }],
          preview: [],
        },
      },
    });
    const user = userEvent.setup();
    render(<ProductDetail id={PID} canAct />);
    await user.upload(
      await screen.findByLabelText("CSV file"),
      new File(["supplier_name,product_match\nA,B\n"], "offers.csv", { type: "text/csv" }),
    );
    await user.click(screen.getByRole("button", { name: "Check file" }));
    const problems = await screen.findByRole("table", { name: "Problems in the file" });
    expect(within(problems).getByText("Use a plain number like 1299.50")).toBeInTheDocument();
    expect(within(problems).getByText("3")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Import/ })).not.toBeInTheDocument();
    expect(bodyOf(fetchMock, IMPORT)).toEqual({ csv: "supplier_name,product_match\nA,B\n", preview: true });
  });

  it("csv import enabled only after a clean preview, then reloads the comparison", async () => {
    let previewCall = true;
    const fetchMock = routeFetch({
      [PRODUCT]: { body: product },
      [WORKFLOWS]: { body: [] }, [LISTING]: { body: { listing: null, suggestion: null } }, [MARKETING]: { body: { drafts: {} } }, [STORE]: { body: { provider: "dropshop", configured: false, reachable: false, scope: null, currency: null, writes: "dry_run", message: "DropShop is not connected", web_url: "" } },
      [COMPARISON]: { body: comparisonWith(offer) },
      [IMPORT]: async () => {
        const body = previewCall
          ? {
              rows: 2,
              created: 0,
              errors: [],
              preview: [
                { supplier: { name: "A Co" }, product_match: "Fan one", unit_price: "10.00", currency: "INR" },
                { supplier: { name: "B Co" }, product_match: "Fan two", unit_price: null, currency: null },
              ],
            }
          : { rows: 2, created: 2, errors: [], preview: [] };
        previewCall = false;
        return Response.json(body);
      },
    });
    const user = userEvent.setup();
    render(<ProductDetail id={PID} canAct />);
    await user.upload(
      await screen.findByLabelText("CSV file"),
      new File(["x"], "offers.csv", { type: "text/csv" }),
    );
    await user.click(screen.getByRole("button", { name: "Check file" }));
    expect(await screen.findByText("Fan two")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Import 2 offers" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Imported 2 offers.");
    expect(callsTo(fetchMock, IMPORT)).toBe(2);
    expect(callsTo(fetchMock, COMPARISON)).toBe(2);
  });

  it("rejects a file over 200 KB without a request", async () => {
    const fetchMock = routeFetch({
      [PRODUCT]: { body: product },
      [WORKFLOWS]: { body: [] }, [LISTING]: { body: { listing: null, suggestion: null } }, [MARKETING]: { body: { drafts: {} } }, [STORE]: { body: { provider: "dropshop", configured: false, reachable: false, scope: null, currency: null, writes: "dry_run", message: "DropShop is not connected", web_url: "" } },
      [COMPARISON]: { body: comparisonWith(offer) },
    });
    const user = userEvent.setup();
    render(<ProductDetail id={PID} canAct />);
    await user.upload(
      await screen.findByLabelText("CSV file"),
      new File(["x".repeat(201 * 1024)], "big.csv", { type: "text/csv" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("The file is larger than 200 KB");
    expect(screen.getByRole("button", { name: "Check file" })).toBeDisabled();
    expect(callsTo(fetchMock, IMPORT)).toBe(0);
  });

  it("mark preferred asks for confirmation then shows the Preferred badge", async () => {
    let preferred = false;
    const fetchMock = routeFetch({
      [PRODUCT]: { body: product },
      [WORKFLOWS]: { body: [] }, [LISTING]: { body: { listing: null, suggestion: null } }, [MARKETING]: { body: { drafts: {} } }, [STORE]: { body: { provider: "dropshop", configured: false, reachable: false, scope: null, currency: null, writes: "dry_run", message: "DropShop is not connected", web_url: "" } },
      [COMPARISON]: async () => Response.json(comparisonWith({ ...offer, is_preferred: preferred })),
      [PREFER]: async () => {
        preferred = true;
        return Response.json({ ...offer, is_preferred: true });
      },
    });
    const user = userEvent.setup();
    render(<ProductDetail id={PID} canAct />);
    await user.click(await screen.findByRole("button", { name: "Mark preferred" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent('Mark the offer from "Fan Factory" as preferred? Nothing is ordered or paid.');
    expect(callsTo(fetchMock, PREFER)).toBe(0);
    await user.click(within(dialog).getByRole("button", { name: "Mark preferred" }));
    expect(await screen.findByText("Preferred")).toBeInTheDocument();
    expect(callsTo(fetchMock, PREFER)).toBe(1);
  });

  it("leads show unavailable status without crashing", async () => {
    routeFetch({
      [PRODUCT]: { body: product },
      [WORKFLOWS]: { body: [] }, [LISTING]: { body: { listing: null, suggestion: null } }, [MARKETING]: { body: { drafts: {} } }, [STORE]: { body: { provider: "dropshop", configured: false, reachable: false, scope: null, currency: null, writes: "dry_run", message: "DropShop is not connected", web_url: "" } },
      [COMPARISON]: { body: comparisonWith(offer) },
      [LEADS]: {
        body: { status: "unavailable", warnings: ["SearXNG is not running"], query: "q", leads: [] },
      },
    });
    const user = userEvent.setup();
    render(<ProductDetail id={PID} canAct />);
    await user.click(await screen.findByRole("button", { name: "Find supplier leads" }));
    expect(await screen.findByText("Unavailable")).toBeInTheDocument();
    expect(screen.getByText("SearXNG is not running")).toBeInTheDocument();
    expect(screen.getByText("No leads found.")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Search results to check, not offers. Add an offer only after you confirm the details with the supplier.",
      ),
    ).toBeInTheDocument();
  });

  it("says when an admin-approved action made the product ready for listing", async () => {
    routeFetch({
      [PRODUCT]: { body: { ...product, status: "approved", ready_for_listing_at: NOW } },
      [WORKFLOWS]: { body: [] }, [LISTING]: { body: { listing: null, suggestion: null } }, [MARKETING]: { body: { drafts: {} } }, [STORE]: { body: { provider: "dropshop", configured: false, reachable: false, scope: null, currency: null, writes: "dry_run", message: "DropShop is not connected", web_url: "" } },
      [COMPARISON]: { body: comparisonWith(offer) },
    });
    render(<ProductDetail id={PID} canAct />);
    expect(await screen.findByText(/Ready for listing/)).toBeInTheDocument();
  });

  it("actions hidden for viewers", async () => {
    routeFetch({ [PRODUCT]: { body: product }, [WORKFLOWS]: { body: [] }, [LISTING]: { body: { listing: null, suggestion: null } }, [MARKETING]: { body: { drafts: {} } }, [STORE]: { body: { provider: "dropshop", configured: false, reachable: false, scope: null, currency: null, writes: "dry_run", message: "DropShop is not connected", web_url: "" } }, [COMPARISON]: { body: comparisonWith(offer) } });
    render(<ProductDetail id={PID} canAct={false} />);
    await screen.findByText("USB neck fan");
    for (const name of ["Add an offer", "Mark preferred", "Find supplier leads", "Check file"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });
});
