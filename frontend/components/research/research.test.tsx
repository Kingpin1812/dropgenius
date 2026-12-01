// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { callsTo, routeFetch } from "@/test/fetch";

import { ResearchHome } from "./ResearchHome";

const router = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const RUNS = "GET /api/backend/research/runs";
const CONNECTORS = "GET /api/backend/research/connectors";
const START = "POST /api/backend/research/runs";

const RUN = {
  id: "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f",
  status: "completed",
  params: { use_trends: false, manual_topics: ["Yoga Mat"], max_candidates: 5 },
  connector_status: {},
  warnings: [],
  error: null,
  trace_id: null,
  created_at: "2026-11-21T10:30:00Z",
  started_at: "2026-11-21T10:30:01Z",
  finished_at: "2026-11-21T10:31:00Z",
  candidate_count: 2,
};
const HEALTH = [
  { name: "google_trends", status: "configured", detail: "Public feed, no key" },
  { name: "youtube", status: "not_configured", detail: "Set YOUTUBE_API_KEY" },
];

beforeEach(() => router.push.mockReset());
afterEach(() => vi.unstubAllGlobals());

describe("RunsList", () => {
  it('shows empty state "No research runs yet."', async () => {
    routeFetch({ [RUNS]: { body: [] }, [CONNECTORS]: { body: HEALTH } });
    render(<ResearchHome canRun />);
    expect(await screen.findByText("No research runs yet.")).toBeInTheDocument();
  });

  it("lists runs with status words, local times and a link", async () => {
    routeFetch({ [RUNS]: { body: [RUN] }, [CONNECTORS]: { body: HEALTH } });
    render(<ResearchHome canRun />);
    const link = await screen.findByRole("link", { name: /Yoga Mat/ });
    expect(link).toHaveAttribute("href", `/research/runs/${RUN.id}`);
    const row = link.closest("li") as HTMLElement;
    expect(within(row).getByText("Completed")).toBeInTheDocument();
    expect(within(row).getByText("2 candidates")).toBeInTheDocument();
    expect(within(row).getByTitle("2026-11-21T10:30:00Z")).toBeInTheDocument();
  });

  it("shows ErrorPanel with the can't-reach message on 503 and refetches on Retry", async () => {
    let fail = true;
    const fetchMock = routeFetch({
      [RUNS]: async () =>
        fail
          ? Response.json(
              { detail: "Can't reach the DropGenius server. Is it running?" },
              { status: 503 },
            )
          : Response.json([]),
      [CONNECTORS]: { body: HEALTH },
    });
    render(<ResearchHome canRun={false} />);
    expect(await screen.findByText("Can't reach the DropGenius server. Is it running?")).toBeInTheDocument();
    fail = false;
    await userEvent.setup().click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("No research runs yet.")).toBeInTheDocument();
    expect(callsTo(fetchMock, RUNS)).toBe(2);
  });
});

describe("StartRunForm", () => {
  it("is hidden for viewers (and sources are not requested)", async () => {
    const fetchMock = routeFetch({ [RUNS]: { body: [] } });
    render(<ResearchHome canRun={false} />);
    await screen.findByText("No research runs yet.");
    expect(screen.queryByRole("button", { name: "Start research" })).not.toBeInTheDocument();
    expect(callsTo(fetchMock, CONNECTORS)).toBe(0);
  });

  it("sends one request on double click and shows the 409 message", async () => {
    let release: () => void = () => {};
    const fetchMock = routeFetch({
      [RUNS]: { body: [] },
      [CONNECTORS]: { body: HEALTH },
      [START]: () =>
        new Promise<Response>((resolve) => {
          release = () =>
            resolve(
              Response.json({ detail: "A research run is already in progress." }, { status: 409 }),
            );
        }),
    });
    const user = userEvent.setup();
    render(<ResearchHome canRun />);
    const button = await screen.findByRole("button", { name: "Start research" });
    await user.dblClick(button);
    release();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "A research run is already in progress.",
    );
    expect(callsTo(fetchMock, START)).toBe(1);
    expect(router.push).not.toHaveBeenCalled();
  });

  it("sends the chosen options and opens the new run", async () => {
    const fetchMock = routeFetch({
      [RUNS]: { body: [] },
      [CONNECTORS]: { body: HEALTH },
      [START]: { status: 202, body: { ...RUN, status: "queued" } },
    });
    const user = userEvent.setup();
    render(<ResearchHome canRun />);
    await user.click(await screen.findByLabelText("Use Google Trends"));
    await user.type(screen.getByLabelText(/Your own topics/), "Yoga Mat{enter}  {enter}Desk Lamp");
    await user.click(screen.getByRole("button", { name: "Start research" }));
    await vi.waitFor(() => expect(router.push).toHaveBeenCalledWith(`/research/runs/${RUN.id}`));
    const call = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      use_trends: false,
      manual_topics: ["Yoga Mat", "Desk Lamp"],
      max_candidates: 5,
    });
  });

  it('rejects "Enable Google Trends or type at least one topic" without a request', async () => {
    const fetchMock = routeFetch({ [RUNS]: { body: [] }, [CONNECTORS]: { body: HEALTH } });
    const user = userEvent.setup();
    render(<ResearchHome canRun />);
    await user.click(await screen.findByLabelText("Use Google Trends"));
    await user.click(screen.getByRole("button", { name: "Start research" }));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Enable Google Trends or type at least one topic",
    );
    expect(callsTo(fetchMock, START)).toBe(0);
  });

  it("rejects a topic shorter than 2 characters", async () => {
    const fetchMock = routeFetch({ [RUNS]: { body: [] }, [CONNECTORS]: { body: HEALTH } });
    const user = userEvent.setup();
    render(<ResearchHome canRun />);
    await user.type(await screen.findByLabelText(/Your own topics/), "x");
    await user.click(screen.getByRole("button", { name: "Start research" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Each topic needs 2 to 100 characters");
    expect(callsTo(fetchMock, START)).toBe(0);
  });
});

describe("SourcesPanel", () => {
  it("shows each connector's status and detail", async () => {
    routeFetch({ [RUNS]: { body: [] }, [CONNECTORS]: { body: HEALTH } });
    render(<ResearchHome canRun />);
    const youtube = (await screen.findByText("YouTube")).closest("li") as HTMLElement;
    expect(within(youtube).getByText("Not configured")).toBeInTheDocument();
    expect(within(youtube).getByText("Set YOUTUBE_API_KEY")).toBeInTheDocument();
  });
});

describe("CachePanel (Phase 10)", () => {
  const STATUS = "GET /api/backend/cache/status";
  const CLEAR = "POST /api/backend/cache/research/clear";
  const ON = { enabled: true, reachable: true, ttl_seconds: { trends: 1800, searxng: 21600, youtube: 21600 } };

  it("admins see how long answers are kept and can clear them after confirming", async () => {
    const fetchMock = routeFetch({
      [RUNS]: { body: [] },
      [CONNECTORS]: { body: HEALTH },
      [STATUS]: { body: ON },
      [CLEAR]: { body: { removed: 4 } },
    });
    const user = userEvent.setup();
    render(<ResearchHome canRun isAdmin />);
    expect(await screen.findByText(/Google Trends for 30 min, searches for 6 h, YouTube for 6 h/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Clear cached results" }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Clear" }));
    expect(await screen.findByText("Removed 4 cached answers.")).toBeInTheDocument();
    expect(callsTo(fetchMock, CLEAR)).toBe(1);
  });

  it("non-admins see no cache controls", async () => {
    routeFetch({ [RUNS]: { body: [] }, [CONNECTORS]: { body: HEALTH } });
    render(<ResearchHome canRun />);
    await screen.findByText("YouTube");
    expect(screen.queryByRole("button", { name: "Clear cached results" })).not.toBeInTheDocument();
  });
});
