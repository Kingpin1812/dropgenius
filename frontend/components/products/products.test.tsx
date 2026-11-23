// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { routeFetch } from "@/test/fetch";

import { ProductsList } from "./ProductsList";

const PRODUCTS = "GET /api/backend/products";

afterEach(() => vi.unstubAllGlobals());

describe("ProductsList", () => {
  it("shows products with status and created time", async () => {
    routeFetch({
      [PRODUCTS]: {
        body: [
          {
            id: "p1",
            name: "portable neck fan",
            category: null,
            description: null,
            status: "shortlisted",
            created_at: "2026-11-21T10:40:00Z",
          },
        ],
      },
    });
    render(<ProductsList />);
    const row = (await screen.findByText("portable neck fan")).closest("li") as HTMLElement;
    expect(within(row).getByText("Shortlisted")).toBeInTheDocument();
    expect(within(row).getByTitle("2026-11-21T10:40:00Z")).toBeInTheDocument();
  });

  it("shows the empty message", async () => {
    routeFetch({ [PRODUCTS]: { body: [] } });
    render(<ProductsList />);
    expect(
      await screen.findByText("No products yet. Shortlist a research candidate to add one."),
    ).toBeInTheDocument();
  });

  it("offers a retry when the server is down", async () => {
    routeFetch({
      [PRODUCTS]: {
        status: 503,
        body: { detail: "Can't reach the DropGenius server. Is it running?" },
      },
    });
    render(<ProductsList />);
    expect(await screen.findByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
});
