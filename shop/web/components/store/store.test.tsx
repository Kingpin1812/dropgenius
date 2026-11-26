// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CART_KEY } from "@/lib/cart";

import { CheckoutForm } from "./CheckoutForm";
import { PayButton } from "./PayButton";

const A = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
const OID = "22222222-3333-4444-8555-666666666666";

const push = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh }) }));

afterEach(() => {
  vi.unstubAllGlobals();
  push.mockReset();
  refresh.mockReset();
  window.localStorage.clear();
});

async function fillCheckout(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Full name"), "Asha Rao");
  await user.type(screen.getByLabelText("Email"), "asha@example.com");
  await user.type(screen.getByLabelText("Address"), "12 MG Road");
  await user.type(screen.getByLabelText("City"), "Bengaluru");
  await user.type(screen.getByLabelText("PIN / postal code"), "560001");
}

describe("CheckoutForm", () => {
  it("an empty required field is reported and nothing is sent", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    window.localStorage.setItem(CART_KEY, JSON.stringify([{ productId: A, quantity: 1 }]));
    const user = userEvent.setup();
    render(<CheckoutForm />);
    await user.click(screen.getByRole("button", { name: "Place order" }));
    expect(await screen.findByText("Enter your full name")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("sends the cart once, clears it and opens the order", async () => {
    let release: () => void = () => {};
    const fetchMock = vi.fn(
      () =>
        new Promise<Response>((resolve) => {
          release = () => resolve(Response.json({ orderId: OID }, { status: 201 }));
        }),
    );
    vi.stubGlobal("fetch", fetchMock);
    window.localStorage.setItem(CART_KEY, JSON.stringify([{ productId: A, quantity: 2 }]));
    const user = userEvent.setup();
    render(<CheckoutForm />);
    await fillCheckout(user);
    await user.dblClick(screen.getByRole("button", { name: "Place order" }));
    release();
    await vi.waitFor(() => expect(push).toHaveBeenCalledWith(`/orders/${OID}`));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const body = JSON.parse(String((fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1].body));
    expect(body.items).toEqual([{ product_id: A, quantity: 2 }]);
    expect(body.customer).toMatchObject({ name: "Asha Rao", country: "IN" });
    expect(Object.keys(body)).toEqual(["items", "customer"]); // never prices
    expect(window.localStorage.getItem(CART_KEY)).toBe("[]");
  });

  it("shows the shop's message, for example out of stock", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json({ detail: "Only 1 left of Neck fan" }, { status: 409 })),
    );
    window.localStorage.setItem(CART_KEY, JSON.stringify([{ productId: A, quantity: 2 }]));
    const user = userEvent.setup();
    render(<CheckoutForm />);
    await fillCheckout(user);
    await user.click(screen.getByRole("button", { name: "Place order" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only 1 left of Neck fan");
    expect(window.localStorage.getItem(CART_KEY)).not.toBe("[]"); // the cart is kept
  });

  it("an empty cart cannot be ordered", () => {
    render(<CheckoutForm />);
    expect(screen.getByText("Your cart is empty.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Place order" })).not.toBeInTheDocument();
  });
});

describe("PayButton", () => {
  it("says it is test mode, pays once and refreshes the page", async () => {
    const fetchMock = vi.fn(async () => Response.json({ status: "paid" }));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<PayButton orderId={OID} />);
    expect(screen.getByText("Test mode — no money moves")).toBeInTheDocument();
    await user.dblClick(screen.getByRole("button", { name: "Pay (test mode)" }));
    await vi.waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect((fetchMock.mock.calls[0] as unknown as [string])[0]).toBe(`/api/store/orders/${OID}/pay`);
  });
});
