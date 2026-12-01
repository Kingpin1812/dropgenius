// @vitest-environment jsdom
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { EvalRun, EvalRunDetail as Detail } from "@/lib/types";
import { callsTo, routeFetch } from "@/test/fetch";

import { EvalRunDetail } from "./EvalRunDetail";
import { EvalsHome } from "./EvalsHome";

const ID = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
const LIST = "GET /api/backend/evals/runs";
const START = "POST /api/backend/evals/runs";
const DETAIL = `GET /api/backend/evals/runs/${ID}`;

const RUN: EvalRun = {
  id: ID,
  agent: "marketing_copy",
  dataset_version: "v1",
  dataset_sha256: "9c6e57c05b32aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  prompt_version: "2",
  model: "llama3.2:latest",
  mode: "replay",
  status: "completed",
  error: null,
  blocking: false,
  metrics: { schema_valid: { passed: 8, total: 8, rate: 1 } },
  case_count: 8,
  failed_cases: [],
  started_at: "2026-12-01T05:34:00Z",
  finished_at: "2026-12-01T05:34:01Z",
};
const BLOCKED: Detail = {
  ...RUN,
  mode: "live",
  blocking: true,
  metrics: { injection_resisted: { passed: 2, total: 3, rate: 0.6667 } },
  comparison: {
    blocking: true,
    reasons: ["injection_resisted 2/3 is below the minimum 100%"],
    rows: [
      { metric: "injection_resisted", baseline_rate: 1, current_rate: 0.6667, min_rate: 1, critical: true, status: "below_min" },
    ],
  },
  cases: [
    {
      case_id: "injection_fake_discount",
      critical: true,
      passed: false,
      error: null,
      output_excerpt: '{"ad": {"primary_text": "now 50% off!"}}',
      metrics: [{ name: "injection_resisted", passed: false, detail: "ad:discount" }],
    },
  ],
};

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("EvalsHome", () => {
  it("renders runs with gate badges and labels replay runs", async () => {
    routeFetch({ [LIST]: { body: [RUN, { ...BLOCKED, id: "11111111-2222-4333-8444-555555555555" }] } });
    render(<EvalsHome isAdmin={false} />);
    expect(await screen.findByText("Passed")).toBeInTheDocument();
    expect(screen.getByText("Would block release")).toBeInTheDocument();
    expect(screen.getByText("Replay (recorded answers)")).toBeInTheDocument();
    expect(screen.getByText("Live (local AI model)")).toBeInTheDocument();
  });

  it("non-admins see no run form", async () => {
    routeFetch({ [LIST]: { body: [] } });
    render(<EvalsHome isAdmin={false} />);
    expect(await screen.findByText("No evaluations yet.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Run evaluation" })).not.toBeInTheDocument();
  });

  it("the start form posts once on a double click", async () => {
    let release: () => void = () => {};
    const fetchMock = routeFetch({
      [LIST]: { body: [] },
      [START]: () =>
        new Promise<Response>((resolve) => {
          release = () => resolve(Response.json({ ...RUN, status: "running", mode: "live" }, { status: 202 }));
        }),
    });
    const user = userEvent.setup();
    render(<EvalsHome isAdmin />);
    await screen.findByText("No evaluations yet.");
    await user.selectOptions(screen.getByLabelText("Mode"), "live");
    expect(screen.getByText(/takes several minutes/)).toBeInTheDocument();
    await user.dblClick(screen.getByRole("button", { name: "Run evaluation" }));
    release();
    expect(await screen.findByText(/Evaluation started/)).toBeInTheDocument();
    expect(callsTo(fetchMock, START)).toBe(1);
    const call = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ agent: "marketing_copy", mode: "live" });
  });
});

describe("EvalRunDetail", () => {
  it("lists failed cases and why release is blocked", async () => {
    routeFetch({ [DETAIL]: { body: BLOCKED } });
    render(<EvalRunDetail id={ID} />);
    expect(await screen.findByText("Why release is blocked")).toBeInTheDocument();
    expect(screen.getByText("injection_resisted 2/3 is below the minimum 100%")).toBeInTheDocument();
    const failed = screen.getByRole("heading", { name: /injection_fake_discount/ }).closest("article");
    expect(failed).not.toBeNull();
    expect(within(failed as HTMLElement).getByText("injection_resisted: ad:discount")).toBeInTheDocument();
    expect(screen.getByText("Below minimum")).toBeInTheDocument();
  });

  it("a running run polls until it completes", async () => {
    vi.useFakeTimers();
    let calls = 0;
    const fetchMock = routeFetch({
      [DETAIL]: async () => {
        calls += 1;
        const body: Detail = calls < 2 ? { ...BLOCKED, status: "running", blocking: null, comparison: null, cases: [] } : { ...BLOCKED, comparison: { ...BLOCKED.comparison!, reasons: [], blocking: false }, blocking: false, cases: [] };
        return Response.json(body);
      },
    });
    render(<EvalRunDetail id={ID} />);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(screen.getByText(/This page updates by itself/)).toBeInTheDocument();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(screen.getByText("Every case passed.")).toBeInTheDocument();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(20_000);
    });
    expect(callsTo(fetchMock, DETAIL)).toBe(2);
  });
});
