// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { routeFetch } from "@/test/fetch";

import { RunDetail } from "./RunDetail";

const ID = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
const CAND_ID = "11111111-2222-4333-8444-555555555555";
const RUN_URL = `GET /api/backend/research/runs/${ID}`;
const CANDS_URL = `GET /api/backend/research/runs/${ID}/candidates`;

const RUN = {
  id: ID,
  status: "completed",
  params: { use_trends: true, manual_topics: [] },
  connector_status: { google_trends: "success", searxng: "partial", youtube: "not_configured" },
  warnings: ["YouTube not configured (YOUTUBE_API_KEY)"],
  error: null,
  trace_id: "abc123trace",
  created_at: "2026-11-21T10:30:00Z",
  started_at: "2026-11-21T10:30:01Z",
  finished_at: "2026-11-21T10:33:00Z",
  candidate_count: 1,
};
const CANDIDATE = {
  id: CAND_ID,
  run_id: ID,
  name: "portable neck fan",
  origin: "trend",
  score: 55,
  score_breakdown: { trend_momentum: 29, evidence_breadth: 10, freshness: 10, source_diversity: 6 },
  score_version: "research-score-v1",
  confidence: "medium",
  warnings: [],
  status: "new",
  product_id: null,
  evidence_count: 3,
};

afterEach(() => vi.unstubAllGlobals());

describe("RunDetail", () => {
  it("shows the error text for a failed run and no candidates", async () => {
    const fetchMock = routeFetch({
      [RUN_URL]: {
        body: { ...RUN, status: "failed", error: "AI model unavailable (LLMTimeout)", candidate_count: 0 },
      },
    });
    render(<RunDetail id={ID} />);
    expect(await screen.findByText("AI model unavailable (LLMTimeout)")).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u]) => String(u).endsWith("/candidates"))).toBe(false);
  });

  it("renders sources, warnings, trace id and the trend caveat", async () => {
    routeFetch({ [RUN_URL]: { body: RUN }, [CANDS_URL]: { body: [CANDIDATE] } });
    render(<RunDetail id={ID} />);
    const sources = await screen.findByRole("list", { name: "Source results" });
    expect(within(sources).getByText("Partial results")).toBeInTheDocument();
    expect(screen.getByText("YouTube not configured (YOUTUBE_API_KEY)")).toBeInTheDocument();
    expect(screen.getByText("abc123trace")).toBeInTheDocument();
    expect(screen.getByText(/A trend is not proof of sales/)).toBeInTheDocument();
  });

  it("renders candidates with score breakdown", async () => {
    routeFetch({ [RUN_URL]: { body: RUN }, [CANDS_URL]: { body: [CANDIDATE] } });
    render(<RunDetail id={ID} />);
    const link = await screen.findByRole("link", { name: "portable neck fan" });
    expect(link).toHaveAttribute("href", `/research/candidates/${CAND_ID}`);
    const row = link.closest("tr") as HTMLElement;
    expect(within(row).getByText("55")).toBeInTheDocument();
    expect(within(row).getByText(/Momentum 29/)).toBeInTheDocument();
    expect(within(row).getByText("Medium")).toBeInTheDocument();
    expect(within(row).getByText("3")).toBeInTheDocument();
  });

  it("shows the empty message when the run found nothing", async () => {
    routeFetch({ [RUN_URL]: { body: { ...RUN, candidate_count: 0 } }, [CANDS_URL]: { body: [] } });
    render(<RunDetail id={ID} />);
    expect(
      await screen.findByText("No product candidates found in this run."),
    ).toBeInTheDocument();
  });

  it("tells the user a running run updates by itself", async () => {
    routeFetch({ [RUN_URL]: { body: { ...RUN, status: "running", finished_at: null } } });
    render(<RunDetail id={ID} />);
    expect(await screen.findByRole("status")).toHaveTextContent(/updates every few seconds/);
  });
});
