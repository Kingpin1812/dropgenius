// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";

import { addToCart, CART_KEY, cartCount, loadCart, removeLine, saveCart, setQuantity } from "./cart";

const A = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f";
const B = "11111111-2222-4333-8444-555555555555";

afterEach(() => window.localStorage.clear());

describe("cart", () => {
  it("merges the same product", () => {
    expect(addToCart(addToCart([], A, 2), A, 3)).toEqual([{ productId: A, quantity: 5 }]);
  });

  it("keeps each quantity between 1 and 10", () => {
    expect(addToCart([], A, 20)).toEqual([{ productId: A, quantity: 10 }]);
    expect(setQuantity([{ productId: A, quantity: 3 }], A, 0)).toEqual([{ productId: A, quantity: 1 }]);
  });

  it("removes a line and counts items", () => {
    const lines = addToCart(addToCart([], A, 2), B, 1);
    expect(cartCount(lines)).toBe(3);
    expect(removeLine(lines, A)).toEqual([{ productId: B, quantity: 1 }]);
  });

  it("survives broken or hostile saved data", () => {
    window.localStorage.setItem(CART_KEY, "{not json");
    expect(loadCart()).toEqual([]);
    window.localStorage.setItem(
      CART_KEY,
      JSON.stringify([{ productId: "x", quantity: 2 }, { productId: A, quantity: 99 }, "junk"]),
    );
    expect(loadCart()).toEqual([{ productId: A, quantity: 10 }]);
  });

  it("saves and loads", () => {
    saveCart([{ productId: A, quantity: 2 }]);
    expect(loadCart()).toEqual([{ productId: A, quantity: 2 }]);
  });
});
