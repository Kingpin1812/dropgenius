// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { MarketingDraft } from "@/lib/types";
import { callsTo, routeFetch } from "@/test/fetch";

import { MarketingPanel } from "./MarketingPanel";

const PID = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
const DID = "11111111-2222-4333-8444-555555555555";
const VIEW = `GET /api/backend/products/${PID}/marketing`;
const GENERATE = `POST /api/backend/products/${PID}/marketing/generate`;
const SAVE = `POST /api/backend/products/${PID}/marketing/drafts`;
const REVIEW = `POST /api/backend/marketing/drafts/${DID}/review`;
const HISTORY = `GET /api/backend/products/${PID}/marketing/ad/history`;

const AD: MarketingDraft = {
  id: DID,
  product_id: PID,
  channel: "ad",
  version: 2,
  content: { headline: "Hands-free cooling", primary_text: "A light neck fan for hot days." },
  key_facts: [],
  findings: [],
  blocked: false,
  rules_version: "marketing-rules-v1",
  source: "ai",
  model: "llama3.2:latest",
  prompt_version: "1",
  status: "draft",
  reviewed_at: null,
  review_reason: null,
  created_at: "2026-11-30T10:00:00Z",
};
const BLOCKED: MarketingDraft = {
  ...AD,
  content: { headline: "Guaranteed cool", primary_text: "Hurry, limited stock!" },
  findings: [
    { rule: "guarantee", severity: "block", message: "Guarantee or absolute claim", excerpt: "Guaranteed cool" },
    { rule: "unsupported_number", severity: "warn", message: "Number not found in the product facts", excerpt: "5000 mAh" },
  ],
  blocked: true,
};

afterEach(() => vi.unstubAllGlobals());

function bodyOf(mock: ReturnType<typeof routeFetch>, key: string): unknown {
  const call = mock.mock.calls.find(([u, init]) => `${init?.method ?? "GET"} ${String(u).split("?")[0]}` === key);
  return JSON.parse(String(call?.[1]?.body));
}

describe("MarketingPanel", () => {
  it("says nothing is posted, and starts empty", async () => {
    routeFetch({ [VIEW]: { body: { drafts: {} } } });
    render(<MarketingPanel productId={PID} canAct isAdmin={false} />);
    expect(await screen.findByText("No drafts yet.")).toBeInTheDocument();
    expect(screen.getByText("Drafts only: nothing is posted anywhere.")).toBeInTheDocument();
  });

  it("writes drafts with AI once and shows what failed", async () => {
    let release: () => void = () => {};
    let generated = false;
    const fetchMock = routeFetch({
      [VIEW]: async () => Response.json({ drafts: generated ? { ad: AD } : {} }),
      [GENERATE]: () =>
        new Promise<Response>((resolve) => {
          release = () => {
            generated = true;
            resolve(Response.json({ drafts: { ad: AD }, failed: { email: "The AI model returned an invalid response." } }));
          };
        }),
    });
    const user = userEvent.setup();
    render(<MarketingPanel productId={PID} canAct isAdmin={false} />);
    await screen.findByText("No drafts yet.");
    await user.click(screen.getByLabelText("Social post"));
    await user.click(screen.getByLabelText("Product copy"));
    await user.type(screen.getByLabelText(/Key facts/), "3 speeds\nUSB rechargeable");
    await user.dblClick(screen.getByRole("button", { name: "Write drafts with AI" }));
    release();
    expect(await screen.findByText("Hands-free cooling")).toBeInTheDocument();
    expect(screen.getByText(/Could not write: Email/)).toBeInTheDocument();
    expect(callsTo(fetchMock, GENERATE)).toBe(1);
    expect(bodyOf(fetchMock, GENERATE)).toEqual({
      channels: ["email", "ad"],
      tone: "friendly",
      key_facts: ["3 speeds", "USB rechargeable"],
    });
  });

  it("shows findings and keeps Approve off while blocked", async () => {
    routeFetch({ [VIEW]: { body: { drafts: { ad: BLOCKED } } } });
    render(<MarketingPanel productId={PID} canAct isAdmin />);
    const card = await screen.findByRole("article", { name: "Ad" });
    expect(within(card).getByText(/Must fix: Guarantee or absolute claim/)).toBeInTheDocument();
    expect(within(card).getByText(/Check: Number not found in the product facts/)).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Approve" })).toBeDisabled();
    expect(within(card).getByText("Fix the blocked findings first.")).toBeInTheDocument();
  });

  it("an edit saves a new version", async () => {
    const fetchMock = routeFetch({
      [VIEW]: { body: { drafts: { ad: AD } } },
      [SAVE]: { status: 201, body: { ...AD, version: 3, source: "manual" } },
    });
    const user = userEvent.setup();
    render(<MarketingPanel productId={PID} canAct isAdmin={false} />);
    const card = await screen.findByRole("article", { name: "Ad" });
    await user.click(within(card).getByRole("button", { name: "Edit" }));
    const headline = within(card).getByLabelText("Headline");
    await user.clear(headline);
    await user.type(headline, "Cool on the go");
    await user.click(within(card).getByRole("button", { name: "Save as new version" }));
    await vi.waitFor(() => expect(callsTo(fetchMock, VIEW)).toBe(2));
    expect(bodyOf(fetchMock, SAVE)).toEqual({
      channel: "ad",
      content: { headline: "Cool on the go", primary_text: "A light neck fan for hot days." },
      key_facts: [],
    });
  });

  it("an admin approves with a reason", async () => {
    const fetchMock = routeFetch({
      [VIEW]: { body: { drafts: { ad: AD } } },
      [REVIEW]: { body: { ...AD, status: "approved" } },
    });
    const user = userEvent.setup();
    render(<MarketingPanel productId={PID} canAct isAdmin />);
    const card = await screen.findByRole("article", { name: "Ad" });
    await user.click(within(card).getByRole("button", { name: "Approve" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText(/Reason/), "Copy checked");
    await user.click(within(dialog).getByRole("button", { name: "Confirm" }));
    await vi.waitFor(() => expect(callsTo(fetchMock, REVIEW)).toBe(1));
    expect(bodyOf(fetchMock, REVIEW)).toEqual({ decision: "approve", reason: "Copy checked" });
  });

  it("shows the version history", async () => {
    routeFetch({
      [VIEW]: { body: { drafts: { ad: AD } } },
      [HISTORY]: { body: [AD, { ...AD, id: "v1", version: 1, status: "approved" }] },
    });
    const user = userEvent.setup();
    render(<MarketingPanel productId={PID} canAct isAdmin={false} />);
    const card = await screen.findByRole("article", { name: "Ad" });
    await user.click(within(card).getByRole("button", { name: "History" }));
    expect(await within(card).findByText("v1 · Approved")).toBeInTheDocument();
    expect(within(card).getByText("v2 · Draft")).toBeInTheDocument();
  });

  it("viewers only read", async () => {
    routeFetch({ [VIEW]: { body: { drafts: { ad: AD } } } });
    render(<MarketingPanel productId={PID} canAct={false} isAdmin={false} />);
    await screen.findByRole("article", { name: "Ad" });
    for (const name of ["Write drafts with AI", "Edit", "Approve", "Reject"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });
});

describe("MarketingPanel after the final review", () => {
  it("refreshes and explains when writing outlasts the wait", async () => {
    const fetchMock = routeFetch({
      [VIEW]: { body: { drafts: {} } },
      [GENERATE]: {
        status: 504,
        body: { detail: "The server took too long to answer. It may still have done it: check before trying again." },
      },
    });
    const user = userEvent.setup();
    render(<MarketingPanel productId={PID} canAct isAdmin={false} />);
    await screen.findByText("No drafts yet.");
    await user.click(screen.getByRole("button", { name: "Write drafts with AI" }));
    expect(await screen.findByText(/still be writing them/)).toBeInTheDocument();
    await vi.waitFor(() => expect(callsTo(fetchMock, VIEW)).toBe(2));
  });

  it("shows the key facts the copy relies on, on the card and when reviewing", async () => {
    routeFetch({ [VIEW]: { body: { drafts: { ad: { ...AD, key_facts: ["Cures headaches"] } } } } });
    const user = userEvent.setup();
    render(<MarketingPanel productId={PID} canAct isAdmin />);
    const card = await screen.findByRole("article", { name: "Ad" });
    expect(within(card).getByText("Key facts you gave: Cures headaches")).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Approve" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Key facts you gave: Cures headaches")).toBeInTheDocument();
    expect(within(dialog).getByText("A light neck fan for hot days.")).toBeInTheDocument();
  });

  it("history shows each version's content and findings", async () => {
    routeFetch({
      [VIEW]: { body: { drafts: { ad: AD } } },
      [HISTORY]: { body: [AD, { ...BLOCKED, id: "v1", version: 1, status: "rejected" }] },
    });
    const user = userEvent.setup();
    render(<MarketingPanel productId={PID} canAct isAdmin={false} />);
    const card = await screen.findByRole("article", { name: "Ad" });
    await user.click(within(card).getByRole("button", { name: "History" }));
    await user.click(await within(card).findByText("v1 · Rejected"));
    expect(within(card).getByText("Hurry, limited stock!")).toBeInTheDocument();
    expect(within(card).getAllByText(/Guarantee or absolute claim/).length).toBeGreaterThan(0);
  });

  it("a review conflict is shown in the dialog and the card refreshes", async () => {
    const fetchMock = routeFetch({
      [VIEW]: { body: { drafts: { ad: AD } } },
      [REVIEW]: {
        status: 409,
        body: { detail: "The product facts or the content rules changed: this version now has problems to fix" },
      },
    });
    const user = userEvent.setup();
    render(<MarketingPanel productId={PID} canAct isAdmin />);
    const card = await screen.findByRole("article", { name: "Ad" });
    await user.click(within(card).getByRole("button", { name: "Approve" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText(/Reason/), "Copy checked");
    await user.click(within(dialog).getByRole("button", { name: "Confirm" }));
    expect(await within(dialog).findByText(/now has problems to fix/)).toBeInTheDocument();
    await vi.waitFor(() => expect(callsTo(fetchMock, VIEW)).toBe(2));
  });
});
