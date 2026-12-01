// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ApprovalRow, WorkflowRun } from "@/lib/types";
import { callsTo, routeFetch } from "@/test/fetch";

import { ApprovalsList } from "./ApprovalsList";
import { runSettled, WorkflowPanel } from "./WorkflowPanel";

const PID = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
const RID = "11111111-2222-4333-8444-555555555555";
const AID = "22222222-3333-4444-8555-666666666666";
const LIST = "GET /api/backend/workflows";
const START = "POST /api/backend/workflows/product-pipeline";
const RESUME = `POST /api/backend/workflows/${RID}/resume`;
const APPROVALS = "GET /api/backend/approvals";
const DECIDE = `POST /api/backend/approvals/${AID}/decision`;
const HASH = "ab".repeat(32);

const RUN: WorkflowRun = {
  id: RID,
  kind: "product_pipeline",
  product_id: PID,
  status: "waiting_approval",
  waiting_for: "approval",
  message: "Waiting for an admin to approve.",
  outcome: null,
  error: null,
  selling_price: "999.00",
  approval_id: AID,
  created_at: "2026-11-25T10:00:00Z",
  updated_at: "2026-11-25T10:00:05Z",
};
const APPROVAL: ApprovalRow = {
  id: AID,
  run_id: RID,
  action_type: "mark_ready_for_listing",
  payload: {
    product_name: "Portable neck fan",
    supplier_name: "Fan Factory",
    supplier_verification: "verified",
    selling_price: "999.00",
    currency: "INR",
    landed_cost: "370.00",
    contribution: "251.31",
    contribution_rate: "0.2968",
    break_even_price: "674.77",
    recommendation: "approved",
    reasons: [],
  },
  payload_hash: HASH,
  status: "pending",
  decided_at: null,
  reason: null,
  executed_at: null,
  outcome: null,
  created_at: "2026-11-25T10:00:05Z",
};

afterEach(() => vi.unstubAllGlobals());

describe("WorkflowPanel", () => {
  it("starts the pipeline with the price and shows it waiting for approval", async () => {
    let started = false;
    const fetchMock = routeFetch({
      [LIST]: async () => Response.json(started ? [RUN] : []),
      [START]: async () => {
        started = true;
        return Response.json({ ...RUN, status: "running", waiting_for: null }, { status: 202 });
      },
    });
    const user = userEvent.setup();
    render(<WorkflowPanel productId={PID} canAct />);
    await user.type(await screen.findByLabelText("Selling price for the workflow"), "999.00");
    await user.click(screen.getByRole("button", { name: "Start workflow" }));
    expect(await screen.findByText("Waiting for an admin to approve.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open Approvals" })).toHaveAttribute("href", "/approvals");
    const call = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ product_id: PID, selling_price: "999.00" });
  });

  it("waiting for a preferred offer offers Continue, which resumes the run", async () => {
    const waiting = {
      ...RUN,
      status: "waiting_input",
      waiting_for: "preferred_offer",
      message: "Mark a preferred supplier offer for this product, then press Continue.",
      approval_id: null,
    };
    const fetchMock = routeFetch({
      [LIST]: { body: [waiting] },
      [RESUME]: { status: 202, body: waiting },
    });
    const user = userEvent.setup();
    render(<WorkflowPanel productId={PID} canAct />);
    expect(await screen.findByText(/Mark a preferred supplier offer/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await vi.waitFor(() => expect(callsTo(fetchMock, RESUME)).toBe(1));
  });

  it("asks only for product pipeline runs (listing runs have their own panel)", async () => {
    const fetchMock = routeFetch({ [LIST]: { body: [] } });
    render(<WorkflowPanel productId={PID} canAct />);
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(String((fetchMock.mock.calls[0] as unknown as [string])[0])).toContain("kind=product_pipeline");
  });

  it("shows how a finished run ended", async () => {
    routeFetch({ [LIST]: { body: [{ ...RUN, status: "completed", waiting_for: null, outcome: "ready_for_listing" }] } });
    render(<WorkflowPanel productId={PID} canAct={false} />);
    expect(await screen.findByText("Approved and marked ready for listing")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Start workflow" })).not.toBeInTheDocument();
  });

  it("shows the failure reason", async () => {
    routeFetch({
      [LIST]: {
        body: [{ ...RUN, status: "failed", waiting_for: null, outcome: "stale", error: "Details changed after approval; approve again" }],
      },
    });
    render(<WorkflowPanel productId={PID} canAct />);
    expect(await screen.findByText("Details changed after approval; approve again")).toBeInTheDocument();
  });
});

describe("ApprovalsList", () => {
  it("shows exactly what is being approved", async () => {
    routeFetch({ [APPROVALS]: { body: [APPROVAL] } });
    render(<ApprovalsList isAdmin={false} />);
    const card = (await screen.findByText("Portable neck fan")).closest("article") as HTMLElement;
    for (const text of ["Fan Factory", "Verified", "251.31", "674.77", "29.68%", "Approved"]) {
      expect(within(card).getAllByText(new RegExp(text.replace(".", "\\."))).length).toBeGreaterThan(0);
    }
    expect(within(card).getByText(HASH.slice(0, 12))).toBeInTheDocument();
    expect(within(card).queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });

  it("approving needs a reason and sends the hash that was shown", async () => {
    let decided = false;
    const fetchMock = routeFetch({
      [APPROVALS]: async () => Response.json(decided ? [] : [APPROVAL]),
      [DECIDE]: async () => {
        decided = true;
        return Response.json({ ...APPROVAL, status: "approved" });
      },
    });
    const user = userEvent.setup();
    render(<ApprovalsList isAdmin />);
    await user.click(await screen.findByRole("button", { name: "Approve" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText(/Reason/), "ok");
    expect(within(dialog).getByRole("button", { name: "Confirm approval" })).toBeDisabled();
    await user.type(within(dialog).getByLabelText(/Reason/), " - numbers checked");
    await user.click(within(dialog).getByRole("button", { name: "Confirm approval" }));
    expect(await screen.findByText("No approvals waiting.")).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      decision: "approve",
      reason: "ok - numbers checked",
      payload_hash: HASH,
    });
  });

  it("shows the mismatch message", async () => {
    const fetchMock = routeFetch({
      [APPROVALS]: { body: [APPROVAL] },
      [DECIDE]: {
        status: 409,
        body: { detail: "This approval does not match what you saw. Reload and check it again." },
      },
    });
    const user = userEvent.setup();
    render(<ApprovalsList isAdmin />);
    await user.click(await screen.findByRole("button", { name: "Reject" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText(/Reason/), "Not this season");
    await user.click(within(dialog).getByRole("button", { name: "Confirm rejection" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("does not match what you saw");
    // The list reloads behind the dialog, so closing it shows the current version.
    await vi.waitFor(() => expect(callsTo(fetchMock, APPROVALS)).toBe(2));
  });
});

describe("runSettled", () => {
  it("keeps polling while a run works or waits, stops when it has ended", () => {
    const at = (status: string) => [{ ...RUN, status }];
    expect(runSettled([])).toBe(true);
    for (const status of ["running", "waiting_input", "waiting_approval"]) {
      expect(runSettled(at(status))).toBe(false);
    }
    for (const status of ["completed", "failed"]) {
      expect(runSettled(at(status))).toBe(true);
    }
  });
});
