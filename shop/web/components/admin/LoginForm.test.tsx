// @vitest-environment jsdom
import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { LoginForm } from "./LoginForm";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }) }));

describe("LoginForm (Phase 12b)", () => {
  // The login page already wraps the form in a card (same as the dashboard); a second card
  // inside it doubled the borders and squeezed the inputs on phones.
  it("is not a card itself", () => {
    const { container } = render(<LoginForm expired={false} />);
    const form = container.querySelector("form");
    expect(form).not.toBeNull();
    expect(form).not.toHaveClass("shadow-card");
    expect(form).not.toHaveClass("border");
  });
});
