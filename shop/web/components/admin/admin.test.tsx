// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ApiKeyRow, Order } from "@/lib/types";

import { ApiKeys } from "./ApiKeys";
import { OrderActions } from "./OrderActions";
import { ProductForm } from "./ProductForm";

const push = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh }) }));

const PID = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
const OID = "22222222-3333-4444-8555-666666666666";
const KID = "33333333-4444-4555-8666-777777777777";

afterEach(() => {
  vi.unstubAllGlobals();
  push.mockReset();
  refresh.mockReset();
});

function stub(handler: (url: string, init?: RequestInit) => Response) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => handler(url, init));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function fillProduct(user: ReturnType<typeof userEvent.setup>, price: string) {
  await user.type(screen.getByLabelText("SKU"), "FAN-001");
  await user.type(screen.getByLabelText("Name"), "Neck fan");
  await user.type(screen.getByLabelText("Price"), price);
  await user.clear(screen.getByLabelText("Stock"));
  await user.type(screen.getByLabelText("Stock"), "5");
}

describe("ProductForm", () => {
  it("a mistyped price is reported and nothing is sent", async () => {
    const fetchMock = stub(() => Response.json({}));
    const user = userEvent.setup();
    render(<ProductForm />);
    await fillProduct(user, "1.234");
    await user.click(screen.getByRole("button", { name: "Save product" }));
    expect(await screen.findByText("Use a price like 999.00")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("creates the product and opens it", async () => {
    const fetchMock = stub(() => Response.json({ id: PID }, { status: 201 }));
    const user = userEvent.setup();
    render(<ProductForm />);
    await fillProduct(user, "999");
    await user.click(screen.getByRole("button", { name: "Save product" }));
    await vi.waitFor(() => expect(push).toHaveBeenCalledWith(`/admin/products/${PID}`));
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/admin/products");
    expect(JSON.parse(String(init.body))).toEqual({
      sku: "FAN-001",
      name: "Neck fan",
      description: "",
      price: "999",
      stock: 5,
      status: "draft",
      image_url: null,
    });
  });

  it("an edit sends the version it was loaded with, and explains a refused stale save", async () => {
    const fetchMock = stub(() =>
      Response.json(
        { detail: "This product changed since you opened it. Reload and try again." },
        { status: 409 },
      ),
    );
    const product = {
      id: PID, sku: "FAN-001", name: "Neck fan", description: "", price: "999.00", currency: "INR",
      stock: 5, status: "published" as const, image_url: null, source: "admin" as const,
      version: 4, created_at: "2026-11-26T10:00:00Z", updated_at: "2026-11-26T10:00:00Z",
    };
    const user = userEvent.setup();
    render(<ProductForm product={product} />);
    await user.click(screen.getByRole("button", { name: "Save product" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("changed since you opened it");
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe(`/api/admin/products/${PID}`);
    expect(JSON.parse(String(init.body)).version).toBe(4);
  });

  it("a duplicate SKU links to the existing product", async () => {
    stub(() =>
      Response.json(
        {
          detail: {
            code: "duplicate_sku",
            message: "A product with this SKU already exists",
            product_id: PID,
          },
        },
        { status: 409 },
      ),
    );
    const user = userEvent.setup();
    render(<ProductForm />);
    await fillProduct(user, "999.00");
    await user.click(screen.getByRole("button", { name: "Save product" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("A product with this SKU already exists");
    expect(within(alert).getByRole("link", { name: "Open it" })).toHaveAttribute(
      "href",
      `/admin/products/${PID}`,
    );
  });
});

describe("ApiKeys", () => {
  const row: ApiKeyRow = {
    id: KID,
    name: "DropGenius",
    prefix: "dsk_abcdefgh",
    scope: "read",
    created_at: "2026-11-26T10:00:00Z",
    last_used_at: null,
    revoked_at: null,
  };

  it("shows a new key once", async () => {
    let created = false;
    stub((url, init) => {
      if (init?.method === "POST") {
        created = true;
        return Response.json({ ...row, key: "dsk_abcdefgh-the-secret" }, { status: 201 });
      }
      return Response.json(created ? [row] : []);
    });
    const user = userEvent.setup();
    const { unmount } = render(<ApiKeys />);
    await user.type(await screen.findByLabelText("Name"), "DropGenius");
    await user.click(screen.getByRole("button", { name: "Create key" }));
    expect(await screen.findByText("dsk_abcdefgh-the-secret")).toBeInTheDocument();
    expect(screen.getByText("Copy it now. It won't be shown again.")).toBeInTheDocument();
    unmount();
    render(<ApiKeys />);
    expect(await screen.findByText("dsk_abcdefgh")).toBeInTheDocument();
    expect(screen.queryByText("dsk_abcdefgh-the-secret")).not.toBeInTheDocument();
  });
});

describe("OrderActions", () => {
  const order = (status: Order["status"]) => ({ id: OID, status }) as Pick<Order, "id" | "status">;

  it("offers Mark shipped only for a paid order", () => {
    const { rerender } = render(<OrderActions order={order("pending")} />);
    expect(screen.queryByRole("button", { name: "Mark shipped" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel order" })).toBeInTheDocument();
    rerender(<OrderActions order={order("paid")} />);
    expect(screen.getByRole("button", { name: "Mark shipped" })).toBeInTheDocument();
    rerender(<OrderActions order={order("shipped")} />);
    expect(screen.queryByRole("button", { name: "Cancel order" })).not.toBeInTheDocument();
  });

  it("asks before cancelling, then cancels", async () => {
    const fetchMock = stub(() => Response.json({ id: OID, status: "cancelled" }));
    const user = userEvent.setup();
    render(<OrderActions order={order("paid")} />);
    await user.click(screen.getByRole("button", { name: "Cancel order" }));
    expect(fetchMock).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("The stock goes back");
    await user.click(within(dialog).getByRole("button", { name: "Yes, cancel it" }));
    await vi.waitFor(() => expect(refresh).toHaveBeenCalled());
    expect((fetchMock.mock.calls[0] as unknown as [string])[0]).toBe(`/api/admin/orders/${OID}/cancel`);
  });
});
