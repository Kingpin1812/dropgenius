// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import StoreLayout from "./layout";

describe("StoreLayout (Phase 12b)", () => {
  it("has a sticky translucent header with the shop name and the cart", () => {
    render(
      <StoreLayout>
        <p>page</p>
      </StoreLayout>,
    );
    const header = screen.getByRole("banner");
    expect(header).toHaveClass("material", "sticky", "top-0");
    expect(within(header).getByRole("link", { name: "DropShop" })).toHaveAttribute("href", "/");
    expect(within(header).getByRole("link", { name: /^Cart/ })).toHaveAttribute("href", "/cart");
  });

  it("always says payments are in test mode", () => {
    render(
      <StoreLayout>
        <p>page</p>
      </StoreLayout>,
    );
    expect(screen.getByRole("contentinfo")).toHaveTextContent(
      "payments are in test mode and no money moves",
    );
  });

  it("header links show a keyboard focus ring that survives Windows contrast themes", () => {
    render(
      <StoreLayout>
        <p>page</p>
      </StoreLayout>,
    );
    for (const link of within(screen.getByRole("banner")).getAllByRole("link")) {
      expect(link).toHaveClass("focus-visible:ring-2", "outline-hidden");
    }
  });
});
