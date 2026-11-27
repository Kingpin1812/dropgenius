// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApprovalsList } from "@/components/workflows/ApprovalsList";
import type { ApprovalRow, Listing, StoreStatus } from "@/lib/types";
import { callsTo, routeFetch } from "@/test/fetch";

import { ListingPanel } from "./ListingPanel";

const PID = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
const LISTING = `GET /api/backend/products/${PID}/listing`;
const SAVE = `PUT /api/backend/products/${PID}/listing`;
const PUBLISH = `POST /api/backend/products/${PID}/listing/publish`;
const STATUS = "GET /api/backend/store/status";

const STORE: StoreStatus = {
  provider: "dropshop",
  configured: true,
  reachable: true,
  scope: "read_write",
  currency: "INR",
  writes: "dry_run",
  message: "Connected",
  web_url: "http://127.0.0.1:3100",
};
const SUGGESTION = {
  sku: "DG-0F1E2D3C",
  title: "Portable neck fan",
  description: "Quiet fan",
  price: "999.00",
  stock: 0,
  image_url: null,
};
const SAVED: Listing = {
  id: "11111111-2222-4333-8444-555555555555",
  product_id: PID,
  ...SUGGESTION,
  stock: 25,
  status: "draft",
  store_name: null,
  store_product_id: null,
  store_url: null,
  published_at: null,
  error: null,
  updated_at: "2026-11-27T10:00:00Z",
};

afterEach(() => vi.unstubAllGlobals());

function setup(listing: Listing | null, store: StoreStatus = STORE, extra: Record<string, unknown> = {}) {
  return routeFetch({
    [LISTING]: { body: { listing, suggestion: listing ? null : SUGGESTION } },
    [STATUS]: { body: store },
    ...(extra as object),
  } as never);
}

describe("ListingPanel", () => {
  it("starts from the suggestion and says it is a dry run", async () => {
    setup(null);
    render(<ListingPanel productId={PID} canAct ready />);
    expect(await screen.findByLabelText("SKU")).toHaveValue("DG-0F1E2D3C");
    expect(screen.getByLabelText("Title")).toHaveValue("Portable neck fan");
    expect(screen.getByLabelText("Price")).toHaveValue("999.00");
    expect(screen.getByText(/Dry run: approved listings are not sent/)).toBeInTheDocument();
  });

  it("says when writes are live, and when DropShop is not connected", async () => {
    setup(SAVED, { ...STORE, writes: "live" });
    const { unmount } = render(<ListingPanel productId={PID} canAct ready />);
    expect(await screen.findByText(/Live: an approved listing is created as a draft in DropShop/)).toBeInTheDocument();
    unmount();
    setup(SAVED, { ...STORE, configured: false, reachable: false, message: "DropShop is not connected: add DROPSHOP_API_KEY to .env and restart" });
    render(<ListingPanel productId={PID} canAct ready />);
    expect(await screen.findByText(/DropShop is not connected/)).toBeInTheDocument();
  });

  it("a mistyped price is reported and nothing is saved", async () => {
    const fetchMock = setup(null);
    const user = userEvent.setup();
    render(<ListingPanel productId={PID} canAct ready />);
    const price = await screen.findByLabelText("Price");
    await user.clear(price);
    await user.type(price, "1.234");
    await user.click(screen.getByRole("button", { name: "Save listing" }));
    expect(await screen.findByText("Use a price like 999.00")).toBeInTheDocument();
    expect(callsTo(fetchMock, SAVE)).toBe(0);
  });

  it("saves once and shows the preview", async () => {
    let release: () => void = () => {};
    const fetchMock = setup(null, STORE, {
      [SAVE]: () =>
        new Promise<Response>((resolve) => {
          release = () => resolve(Response.json(SAVED));
        }),
    });
    const user = userEvent.setup();
    render(<ListingPanel productId={PID} canAct ready />);
    const stock = await screen.findByLabelText("Stock");
    await user.clear(stock);
    await user.type(stock, "25");
    await user.dblClick(screen.getByRole("button", { name: "Save listing" }));
    release();
    await vi.waitFor(() => expect(callsTo(fetchMock, LISTING)).toBe(2)); // reloaded
    expect(callsTo(fetchMock, SAVE)).toBe(1);
    const body = JSON.parse(String((fetchMock.mock.calls.find((c) => (c[1] as RequestInit)?.method === "PUT")?.[1] as RequestInit).body));
    expect(body).toEqual({ sku: "DG-0F1E2D3C", title: "Portable neck fan", description: "Quiet fan", price: "999.00", stock: 25, image_url: null });
    const preview = screen.getByRole("region", { name: "Preview" });
    expect(within(preview).getByText("Portable neck fan")).toBeInTheDocument();
  });

  it("requesting approval needs a ready product and a saved listing", async () => {
    setup(null);
    const { unmount } = render(<ListingPanel productId={PID} canAct ready />);
    expect(await screen.findByRole("button", { name: "Request approval to publish" })).toBeDisabled();
    expect(screen.getByText("Save the listing first.")).toBeInTheDocument();
    unmount();
    setup(SAVED);
    render(<ListingPanel productId={PID} canAct ready={false} />);
    expect(await screen.findByRole("button", { name: "Request approval to publish" })).toBeDisabled();
    expect(screen.getByText(/Approve the product for listing first/)).toBeInTheDocument();
  });

  it("requests approval once", async () => {
    const fetchMock = setup(SAVED, STORE, { [PUBLISH]: { status: 202, body: { id: "r1" } } });
    const user = userEvent.setup();
    render(<ListingPanel productId={PID} canAct ready />);
    await user.dblClick(await screen.findByRole("button", { name: "Request approval to publish" }));
    await vi.waitFor(() => expect(callsTo(fetchMock, PUBLISH)).toBe(1));
  });

  it.each([
    ["pending_approval", /Waiting for an admin/],
    ["dry_run", /Approved \(dry run\): DropShop was not called/],
  ])("shows the %s status", async (status, text) => {
    setup({ ...SAVED, status: status as Listing["status"] });
    render(<ListingPanel productId={PID} canAct ready />);
    expect(await screen.findByText(text)).toBeInTheDocument();
  });

  it("links to the draft in DropShop once published", async () => {
    setup({ ...SAVED, status: "published", store_product_id: "s1", store_url: "http://127.0.0.1:3100/admin/products/s1" });
    render(<ListingPanel productId={PID} canAct ready />);
    const link = await screen.findByRole("link", { name: "Open it in DropShop" });
    expect(link).toHaveAttribute("href", "http://127.0.0.1:3100/admin/products/s1");
    expect(screen.getByText(/In DropShop as a draft/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save listing" })).not.toBeInTheDocument();
  });

  it("shows a failure and allows trying again", async () => {
    setup({ ...SAVED, status: "failed", error: "Can't reach DropShop" });
    render(<ListingPanel productId={PID} canAct ready />);
    expect(await screen.findByText("Not sent: Can't reach DropShop")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Request approval to publish" })).toBeEnabled();
  });

  it("an uncertain send is not called 'not sent'", async () => {
    const uncertain =
      "DropShop did not answer, so the listing may have been created. Request approval again: it will be linked if it exists.";
    setup({ ...SAVED, status: "failed", error: uncertain });
    render(<ListingPanel productId={PID} canAct ready />);
    expect(await screen.findByText(uncertain)).toBeInTheDocument();
    expect(screen.queryByText(/Not sent/)).not.toBeInTheDocument();
  });

  it("viewers see the listing but cannot change it", async () => {
    setup(SAVED);
    render(<ListingPanel productId={PID} canAct={false} ready />);
    expect(await screen.findByRole("region", { name: "Preview" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save listing" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Request approval to publish" })).not.toBeInTheDocument();
  });
});

describe("ApprovalsList with a listing", () => {
  it("shows exactly what will be sent", async () => {
    const approval: ApprovalRow = {
      id: "22222222-3333-4444-8555-666666666666",
      run_id: "r1",
      action_type: "publish_listing",
      payload: { product_name: "Portable neck fan", sku: "DG-0F1E2D3C", title: "Portable neck fan", price: "999.00", stock: 25, store: "dropshop", writes: "live", currency: "INR", description: "Quiet, rechargeable USB fan", image_url: "https://img.example/fan.jpg", validated_price: "899.00", contribution: "201.10" },
      payload_hash: "ab".repeat(32),
      status: "pending",
      decided_at: null,
      reason: null,
      executed_at: null,
      outcome: null,
      created_at: "2026-11-27T10:00:00Z",
    };
    routeFetch({ "GET /api/backend/approvals": { body: [approval] } });
    render(<ApprovalsList isAdmin />);
    expect(await screen.findByText("Send listing to DropShop")).toBeInTheDocument();
    expect(screen.getByText("DG-0F1E2D3C")).toBeInTheDocument();
    expect(screen.getByText("Live: creates a draft in DropShop")).toBeInTheDocument();
    expect(screen.getByText("25")).toBeInTheDocument();
    // Everything that is sent is shown (review I3).
    expect(screen.getByText("Quiet, rechargeable USB fan")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "https://img.example/fan.jpg" })).toHaveAttribute(
      "href",
      "https://img.example/fan.jpg",
    );
    expect(screen.getByText(/₹\s?999\.00/)).toBeInTheDocument();
    expect(screen.getByText(/differs from the calculated price/)).toBeInTheDocument();
  });
});
