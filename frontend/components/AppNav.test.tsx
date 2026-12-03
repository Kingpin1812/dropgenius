// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { AppNav, NAV_ITEMS } from "./AppNav";

const nav = vi.hoisted(() => ({ pathname: "/research" }));
vi.mock("next/navigation", () => ({ usePathname: () => nav.pathname }));
vi.mock("@/components/LogoutButton", () => ({
  LogoutButton: () => <button type="button">Log out</button>,
}));

function mainNav() {
  return screen.getByRole("navigation", { name: "Main" });
}

describe("AppNav", () => {
  it("renders the seven sections in order", () => {
    render(<AppNav email="a@b.co" role="admin" />);
    const names = within(mainNav())
      .getAllByRole("link")
      .map((link) => link.textContent);
    expect(names).toEqual(NAV_ITEMS.map((item) => item.label));
    expect(names).toEqual([
      "Research",
      "Products",
      "Suppliers",
      "Pricing",
      "Approvals",
      "Analytics",
      "Evaluations",
    ]);
  });

  it("marks the current section, also on a detail page", () => {
    nav.pathname = "/products/3f2c0c8e-1111-4222-8333-944455556666";
    render(<AppNav email="a@b.co" role="admin" />);
    const links = within(mainNav()).getAllByRole("link");
    const current = links.filter((link) => link.getAttribute("aria-current") === "page");
    expect(current.map((link) => link.textContent)).toEqual(["Products"]);
  });

  it("a nested settings route marks Pricing", () => {
    nav.pathname = "/settings/pricing";
    render(<AppNav email="a@b.co" role="admin" />);
    expect(within(mainNav()).getByRole("link", { name: "Pricing" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("does not mark a section whose name only starts the same way", () => {
    nav.pathname = "/products-archive";
    render(<AppNav email="a@b.co" role="admin" />);
    expect(within(mainNav()).getByRole("link", { name: "Products" })).not.toHaveAttribute(
      "aria-current",
    );
  });

  it("shows who is logged in", () => {
    render(<AppNav email="a@b.co" role="admin" />);
    expect(screen.getAllByText("a@b.co").length).toBeGreaterThan(0);
    expect(screen.getAllByText("admin").length).toBeGreaterThan(0);
  });

  it("phones also show who is logged in and the role, in the top bar", () => {
    render(<AppNav email="someone-with-a-long-address@example.org" role="viewer" />);
    const bar = screen.getByRole("banner");
    const who = within(bar).getByText(/someone-with-a-long-address@example\.org/);
    expect(who).toHaveTextContent("viewer");
    expect(who).toHaveClass("truncate");
    expect(who).toHaveAttribute("title", "someone-with-a-long-address@example.org · viewer");
  });

  it("nav rows and tabs keep a focus outline in Windows contrast themes", () => {
    render(<AppNav email="a@b.co" role="admin" />);
    for (const link of screen.getAllByRole("link")) {
      expect(link).toHaveClass("outline-hidden");
      expect(link).not.toHaveClass("outline-none");
    }
  });

  it("the phone tab list scrolls by itself instead of widening the page", () => {
    render(<AppNav email="a@b.co" role="admin" />);
    expect(screen.getByTestId("mobile-tabs")).toHaveClass("overflow-x-auto");
  });
});
