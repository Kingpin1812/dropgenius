// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { callsTo, routeFetch } from "@/test/fetch";

import { CandidateDetail } from "./CandidateDetail";

const ID = "11111111-2222-4333-8444-555555555555";
const RUN_ID = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
const GET_URL = `GET /api/backend/research/candidates/${ID}`;
const SHORTLIST = `POST /api/backend/research/candidates/${ID}/shortlist`;
const DISMISS = `POST /api/backend/research/candidates/${ID}/dismiss`;

const EVIDENCE = {
  connector: "searxng",
  title: "Neck fans are this summer's hit",
  url: "https://news.example.com/neck-fans",
  snippet: "Sales of wearable fans rose…",
  published_at: "2026-11-20T08:00:00Z",
  retrieved_at: "2026-11-21T10:31:00Z",
  metrics: {},
};
const CANDIDATE = {
  id: ID,
  run_id: RUN_ID,
  name: "portable neck fan",
  origin: "trend",
  score: 55,
  score_breakdown: { trend_momentum: 29, evidence_breadth: 10, freshness: 10, source_diversity: 6 },
  score_version: "research-score-v1",
  confidence: "medium",
  warnings: ["Competition not measured yet (no data source)."],
  status: "new",
  product_id: null,
  evidence_count: 1,
  evidence: [EVIDENCE],
};

afterEach(() => vi.unstubAllGlobals());

describe("CandidateDetail", () => {
  it("renders hostile title/snippet as text and a javascript: URL as non-link", async () => {
    const hostile = {
      ...EVIDENCE,
      title: "<img src=x onerror=alert(1)>",
      snippet: "<script>alert(2)</script>",
      url: "javascript:alert(1)",
    };
    routeFetch({ [GET_URL]: { body: { ...CANDIDATE, evidence: [hostile] } } });
    const { container } = render(<CandidateDetail id={ID} canAct />);
    expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
    expect(screen.getByText("<script>alert(2)</script>")).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector('a[href^="javascript"]')).toBeNull();
  });

  it("links real sources safely in a new tab", async () => {
    routeFetch({ [GET_URL]: { body: CANDIDATE } });
    render(<CandidateDetail id={ID} canAct />);
    const link = await screen.findByRole("link", { name: EVIDENCE.title });
    expect(link).toHaveAttribute("href", EVIDENCE.url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it('shows "date unknown" when published_at is null, and the retrieval time', async () => {
    routeFetch({
      [GET_URL]: { body: { ...CANDIDATE, evidence: [{ ...EVIDENCE, published_at: null }] } },
    });
    render(<CandidateDetail id={ID} canAct />);
    const item = (await screen.findByRole("link", { name: EVIDENCE.title })).closest("li") as HTMLElement;
    expect(within(item).getByText(/date unknown/)).toBeInTheDocument();
    expect(within(item).getByTitle(EVIDENCE.retrieved_at)).toBeInTheDocument();
  });

  it("shortlist asks for confirmation, sends one POST on double click, then links to products", async () => {
    let release: () => void = () => {};
    const fetchMock = routeFetch({
      [GET_URL]: { body: CANDIDATE },
      [SHORTLIST]: () =>
        new Promise<Response>((resolve) => {
          release = () =>
            resolve(Response.json({ ...CANDIDATE, evidence: undefined, status: "shortlisted" }));
        }),
    });
    const user = userEvent.setup();
    render(<CandidateDetail id={ID} canAct />);
    await user.click(await screen.findByRole("button", { name: "Shortlist" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent(
      'Shortlist "portable neck fan"? This creates a product record. Nothing is published or bought.',
    );
    expect(callsTo(fetchMock, SHORTLIST)).toBe(0); // nothing sent before confirming
    await user.dblClick(within(dialog).getByRole("button", { name: "Shortlist" }));
    release();
    expect(await screen.findByRole("link", { name: "View in Products" })).toHaveAttribute(
      "href",
      "/products",
    );
    expect(callsTo(fetchMock, SHORTLIST)).toBe(1);
    expect(screen.queryByRole("button", { name: "Dismiss" })).not.toBeInTheDocument();
  });

  it("cancel closes the dialog without a request", async () => {
    const fetchMock = routeFetch({ [GET_URL]: { body: CANDIDATE } });
    const user = userEvent.setup();
    render(<CandidateDetail id={ID} canAct />);
    await user.click(await screen.findByRole("button", { name: "Dismiss" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent('Dismiss "portable neck fan"? You can still see it in this run.');
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(callsTo(fetchMock, DISMISS)).toBe(0);
  });

  it('shows the 409 "Candidate is already shortlisted." message', async () => {
    routeFetch({
      [GET_URL]: { body: CANDIDATE },
      [SHORTLIST]: { status: 409, body: { detail: "Candidate is already shortlisted." } },
    });
    const user = userEvent.setup();
    render(<CandidateDetail id={ID} canAct />);
    await user.click(await screen.findByRole("button", { name: "Shortlist" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Shortlist" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Candidate is already shortlisted.");
  });

  it("hides actions for viewers", async () => {
    routeFetch({ [GET_URL]: { body: CANDIDATE } });
    render(<CandidateDetail id={ID} canAct={false} />);
    await screen.findByRole("heading", { name: "portable neck fan" });
    expect(screen.queryByRole("button", { name: "Shortlist" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Dismiss" })).not.toBeInTheDocument();
  });
});
