// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Validation } from "@/lib/types";
import { callsTo, routeFetch } from "@/test/fetch";

import { ValidationPanel } from "./ValidationPanel";

const PID = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
const LIST = `GET /api/backend/products/${PID}/validations`;
const RUN = `POST /api/backend/products/${PID}/validations`;
const DECIDE = `POST /api/backend/products/${PID}/decision`;

const RESULTS = {
  gross_price: "999.00",
  net_price: "846.61",
  landed_cost: "370.00",
  payment_fee: "22.98",
  store_fee: "9.99",
  returns_allowance: "42.33",
  gross_margin: "476.61",
  gross_margin_rate: "0.5630",
  contribution_before_ads: "401.31",
  contribution: "251.31",
  contribution_rate: "0.2968",
  break_even_roas: "2.49",
  break_even_price: "674.77",
};
const VALIDATION: Validation = {
  id: "v1",
  product_id: PID,
  offer: { id: "o1", supplier_name: "Fan Factory", product_match: "USB neck fan" },
  assumptions_id: "a1",
  selling_price: "999.00",
  pricing_version: "pricing-v1",
  risk_version: "risk-rules-v1",
  inputs: { store_currency: "INR", unit_cost: "250.00", tax_rate: "0.1800" },
  results: RESULTS,
  formulas: { contribution: "Contribution before ads - advertising per order" },
  missing: [],
  unreachable: [],
  reasons: [],
  recommendation: "approved",
  override_kept: false,
  created_at: "2026-11-25T10:00:00Z",
};

afterEach(() => vi.unstubAllGlobals());

async function calculate(price = "999.00") {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Selling price"), price);
  await user.click(screen.getByRole("button", { name: "Calculate" }));
  return user;
}

describe("ValidationPanel", () => {
  it("shows the result with formulas and where the inputs came from", async () => {
    routeFetch({ [LIST]: { body: [] }, [RUN]: { status: 201, body: VALIDATION } });
    render(<ValidationPanel productId={PID} canAct isAdmin={false} productStatus="shortlisted" />);
    await calculate();
    const result = await screen.findByRole("region", { name: "Latest calculation" });
    expect(within(result).getByText("Approved")).toBeInTheDocument();
    const row = within(result).getByText("Contribution").closest("tr") as HTMLElement;
    expect(row).toHaveTextContent("251.31");
    expect(row).toHaveTextContent("Contribution before ads - advertising per order");
    expect(within(result).getByText(/Preferred offer from Fan Factory/)).toBeInTheDocument();
    expect(within(result).getByText(/Pricing settings saved/)).toBeInTheDocument();
    expect(within(result).getByText("29.7%")).toBeInTheDocument(); // contribution margin
    expect(within(result).getByText("674.77", { exact: false })).toBeInTheDocument();
  });

  it("unknown inputs say Unknown and needs review", async () => {
    const unknown = {
      ...VALIDATION,
      results: { ...RESULTS, landed_cost: null, contribution: null, break_even_price: null },
      missing: ["duty_rate"],
      reasons: ["Unknown: import duty"],
      recommendation: "needs_review",
    };
    routeFetch({ [LIST]: { body: [] }, [RUN]: { status: 201, body: unknown } });
    render(<ValidationPanel productId={PID} canAct isAdmin={false} productStatus="shortlisted" />);
    await calculate();
    const result = await screen.findByRole("region", { name: "Latest calculation" });
    expect(within(result).getByText("Needs review")).toBeInTheDocument();
    expect(within(result).getByText("Unknown: import duty")).toBeInTheDocument();
    const row = within(result).getByText("Landed cost").closest("tr") as HTMLElement;
    expect(row).toHaveTextContent("Unknown");
  });

  it("shows the 409 message", async () => {
    routeFetch({
      [LIST]: { body: [] },
      [RUN]: { status: 409, body: { detail: "Mark a preferred supplier offer first" } },
    });
    render(<ValidationPanel productId={PID} canAct isAdmin={false} productStatus="shortlisted" />);
    await calculate();
    expect(await screen.findByRole("alert")).toHaveTextContent("Mark a preferred supplier offer first");
  });

  it("refuses a badly typed price without a request", async () => {
    const fetchMock = routeFetch({ [LIST]: { body: [] } });
    render(<ValidationPanel productId={PID} canAct isAdmin={false} productStatus="shortlisted" />);
    await calculate("9,99");
    expect(await screen.findByRole("alert")).toHaveTextContent("Use a price like 999.00");
    expect(callsTo(fetchMock, RUN)).toBe(0);
  });

  it("sends one request on double click", async () => {
    let release: () => void = () => {};
    const fetchMock = routeFetch({
      [LIST]: { body: [] },
      [RUN]: () =>
        new Promise<Response>((resolve) => {
          release = () => resolve(Response.json(VALIDATION, { status: 201 }));
        }),
    });
    const user = userEvent.setup();
    render(<ValidationPanel productId={PID} canAct isAdmin={false} productStatus="shortlisted" />);
    await user.type(await screen.findByLabelText("Selling price"), "999.00");
    await user.dblClick(screen.getByRole("button", { name: "Calculate" }));
    release();
    await screen.findByRole("region", { name: "Latest calculation" });
    expect(callsTo(fetchMock, RUN)).toBe(1);
  });

  it("shows earlier calculations from history", async () => {
    routeFetch({ [LIST]: { body: [VALIDATION] } });
    render(<ValidationPanel productId={PID} canAct={false} isAdmin={false} productStatus="shortlisted" />);
    expect(await screen.findByRole("region", { name: "Latest calculation" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Calculate" })).not.toBeInTheDocument();
  });

  it("override is only for admins and needs a reason", async () => {
    const fetchMock = routeFetch({
      [LIST]: { body: [VALIDATION] },
      [DECIDE]: { body: { id: PID, status: "rejected" } },
    });
    const { unmount } = render(<ValidationPanel productId={PID} canAct isAdmin={false} productStatus="shortlisted" />);
    await screen.findByRole("region", { name: "Latest calculation" });
    expect(screen.queryByRole("button", { name: "Override decision" })).not.toBeInTheDocument();
    unmount();

    const user = userEvent.setup();
    render(<ValidationPanel productId={PID} canAct isAdmin productStatus="approved" />);
    await user.click(await screen.findByRole("button", { name: "Override decision" }));
    const dialog = screen.getByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("New status"), "rejected");
    await user.type(within(dialog).getByLabelText(/Reason/), "ok");
    expect(within(dialog).getByRole("button", { name: "Save" })).toBeDisabled();
    await user.type(within(dialog).getByLabelText(/Reason/), " not now, too risky");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Status set to Rejected");
    const call = fetchMock.mock.calls.find(([u]) => String(u).endsWith("/decision"));
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      status: "rejected",
      reason: "ok not now, too risky",
    });
  });
});


describe("ValidationPanel after the final review", () => {
  it("shows Not reachable, not Unknown, when no price can break even", async () => {
    // Review I-1: every input known, but break-even is impossible (e.g. 100% returns).
    const impossible = {
      ...VALIDATION,
      results: { ...RESULTS, break_even_price: null, break_even_roas: null },
      unreachable: ["break_even_price", "break_even_roas"],
    };
    routeFetch({ [LIST]: { body: [impossible] } });
    render(<ValidationPanel productId={PID} canAct={false} isAdmin={false} productStatus="rejected" />);
    const result = await screen.findByRole("region", { name: "Latest calculation" });
    for (const label of ["Break-even price", "Break-even ROAS"]) {
      const row = within(result).getByText(label).closest("tr") as HTMLElement;
      expect(row).toHaveTextContent("Not reachable");
      expect(row).not.toHaveTextContent("Unknown");
    }
  });

  it("labels the card as the recommendation and says when an admin decision stands", async () => {
    // Review I-2/I-3: the card shows the recommendation, which may differ from the status.
    routeFetch({ [LIST]: { body: [{ ...VALIDATION, override_kept: true }] } });
    render(<ValidationPanel productId={PID} canAct isAdmin={false} productStatus="rejected" />);
    const result = await screen.findByRole("region", { name: "Latest calculation" });
    expect(within(result).getByText("Recommendation:")).toBeInTheDocument();
    expect(within(result).getByText(/An admin decision \(Rejected\) stands/)).toBeInTheDocument();
  });

  it("refreshes the product after Calculate and after an override", async () => {
    routeFetch({
      [LIST]: { body: [VALIDATION] },
      [RUN]: { status: 201, body: VALIDATION },
      [DECIDE]: { body: { id: PID, status: "rejected" } },
    });
    const onChanged = vi.fn();
    const user = userEvent.setup();
    render(
      <ValidationPanel productId={PID} canAct isAdmin productStatus="approved" onChanged={onChanged} />,
    );
    await user.type(await screen.findByLabelText("Selling price"), "999.00");
    await user.click(screen.getByRole("button", { name: "Calculate" }));
    await vi.waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
    await user.click(screen.getByRole("button", { name: "Override decision" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByLabelText("New status")).toHaveValue("approved"); // the real status
    await user.selectOptions(within(dialog).getByLabelText("New status"), "rejected");
    await user.type(within(dialog).getByLabelText(/Reason/), "Not this season");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await vi.waitFor(() => expect(onChanged).toHaveBeenCalledTimes(2));
  });
});
