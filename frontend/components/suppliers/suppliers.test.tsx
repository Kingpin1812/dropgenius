// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { callsTo, routeFetch } from "@/test/fetch";

import { SuppliersList } from "./SuppliersList";

const SID = "22222222-3333-4444-8555-666666666666";
const LIST = "GET /api/backend/suppliers";
const VERIFY = `POST /api/backend/suppliers/${SID}/verification`;
const supplier = {
  id: SID,
  name: "Fan Factory",
  website: "https://fanfactory.example.com",
  country: "CN",
  verification_status: "unverified",
  created_at: "2026-11-23T10:00:00Z",
};

afterEach(() => vi.unstubAllGlobals());

describe("SuppliersList", () => {
  it("lists suppliers with badges and safe links", async () => {
    routeFetch({ [LIST]: { body: [supplier, { ...supplier, id: "x", name: "Odd Co", website: "javascript:alert(1)" }] } });
    const { container } = render(<SuppliersList isAdmin={false} />);
    const row = (await screen.findByText("Fan Factory")).closest("li") as HTMLElement;
    expect(within(row).getByText("Unverified")).toBeInTheDocument();
    expect(within(row).getByText("CN")).toBeInTheDocument();
    expect(within(row).getByRole("link")).toHaveAttribute("href", "https://fanfactory.example.com");
    expect(container.querySelector('a[href^="javascript"]')).toBeNull();
  });

  it("shows the empty message", async () => {
    routeFetch({ [LIST]: { body: [] } });
    render(<SuppliersList isAdmin />);
    expect(
      await screen.findByText("No suppliers yet. They are added with offers on a product page."),
    ).toBeInTheDocument();
  });

  it("verification control only for admins", async () => {
    routeFetch({ [LIST]: { body: [supplier] } });
    render(<SuppliersList isAdmin={false} />);
    await screen.findByText("Fan Factory");
    expect(screen.queryByRole("button", { name: "Change verification" })).not.toBeInTheDocument();
  });

  it("reason required before submit", async () => {
    const fetchMock = routeFetch({ [LIST]: { body: [supplier] } });
    const user = userEvent.setup();
    render(<SuppliersList isAdmin />);
    await user.click(await screen.findByRole("button", { name: "Change verification" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("Only mark Verified with real evidence");
    await user.type(within(dialog).getByLabelText(/Reason/), "ok");
    expect(within(dialog).getByRole("button", { name: "Save" })).toBeDisabled();
    expect(callsTo(fetchMock, VERIFY)).toBe(0);
  });

  it("posts status and reason, then shows the new badge", async () => {
    let status = "unverified";
    const fetchMock = routeFetch({
      [LIST]: async () => Response.json([{ ...supplier, verification_status: status }]),
      [VERIFY]: async () => {
        status = "verified";
        return Response.json({ ...supplier, verification_status: "verified" });
      },
    });
    const user = userEvent.setup();
    render(<SuppliersList isAdmin />);
    await user.click(await screen.findByRole("button", { name: "Change verification" }));
    const dialog = screen.getByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("New status"), "verified");
    await user.type(within(dialog).getByLabelText(/Reason/), "Sample order received and checked");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Verified")).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      status: "verified",
      reason: "Sample order received and checked",
    });
  });
});
