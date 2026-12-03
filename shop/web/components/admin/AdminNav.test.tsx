// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ADMIN_NAV_ITEMS, AdminNav } from "./AdminNav";

const nav = vi.hoisted(() => ({ pathname: "/admin/products" }));
vi.mock("next/navigation", () => ({ usePathname: () => nav.pathname }));
vi.mock("@/components/admin/LogoutButton", () => ({
  LogoutButton: () => <button type="button">Log out</button>,
}));

function mainNav() {
  return screen.getByRole("navigation", { name: "Shop admin" });
}

function currentNames(): string[] {
  return within(mainNav())
    .getAllByRole("link")
    .filter((link) => link.getAttribute("aria-current") === "page")
    .map((link) => link.textContent ?? "");
}

describe("AdminNav (Phase 12b)", () => {
  it("lists the admin sections in order", () => {
    render(<AdminNav email="a@b.co" />);
    const names = within(mainNav())
      .getAllByRole("link")
      .map((link) => link.textContent);
    expect(names).toEqual(ADMIN_NAV_ITEMS.map((item) => item.label));
    expect(names).toEqual(["Products", "Orders", "API keys", "View shop"]);
  });

  it.each([
    ["/admin/products/3f2c0c8e-1111-4222-8333-944455556666", "Products"],
    ["/admin/products/new", "Products"],
    ["/admin/orders/3f2c0c8e-1111-4222-8333-944455556666", "Orders"],
    ["/admin/api-keys", "API keys"],
  ])("%s marks %s", (pathname, section) => {
    nav.pathname = pathname;
    render(<AdminNav email="a@b.co" />);
    expect(currentNames()).toEqual([section]);
  });

  it("does not mark a section whose name only starts the same way", () => {
    nav.pathname = "/admin/products-old";
    render(<AdminNav email="a@b.co" />);
    expect(currentNames()).toEqual([]);
  });

  it("never marks View shop, not even on the shop's home page", () => {
    nav.pathname = "/";
    render(<AdminNav email="a@b.co" />);
    expect(currentNames()).toEqual([]);
  });

  it("phones show who is logged in, in the top bar", () => {
    render(<AdminNav email="someone-with-a-long-address@example.org" />);
    const who = within(screen.getByRole("banner")).getByText("someone-with-a-long-address@example.org");
    expect(who).toHaveClass("truncate");
    expect(who).toHaveAttribute("title", "someone-with-a-long-address@example.org");
  });

  it("links keep a focus outline in Windows contrast themes", () => {
    render(<AdminNav email="a@b.co" />);
    for (const link of screen.getAllByRole("link")) {
      expect(link).toHaveClass("focus-visible:ring-2", "outline-hidden");
    }
  });

  it("the phone tab list scrolls by itself instead of widening the page", () => {
    render(<AdminNav email="a@b.co" />);
    expect(screen.getByTestId("admin-mobile-tabs")).toHaveClass("overflow-x-auto");
  });
});
