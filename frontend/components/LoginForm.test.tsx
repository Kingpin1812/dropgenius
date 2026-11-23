// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LoginForm } from "./LoginForm";

const router = vi.hoisted(() => ({ replace: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

beforeEach(() => {
  router.replace.mockReset();
  router.refresh.mockReset();
});
afterEach(() => vi.unstubAllGlobals());

async function fillAndSubmit() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Email"), "op@example.com");
  await user.type(screen.getByLabelText("Password"), "correct horse battery");
  await user.click(screen.getByRole("button", { name: "Log in" }));
  return user;
}

describe("LoginForm", () => {
  it("disables the button while submitting", async () => {
    let finish: (r: Response) => void = () => {};
    vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>((resolve) => (finish = resolve))));
    render(<LoginForm expired={false} />);
    await fillAndSubmit();
    expect(screen.getByRole("button", { name: /Logging in/ })).toBeDisabled();
    finish(Response.json({ user: {} }));
  });

  it.each([
    [401, "Invalid email or password"],
    [429, "Too many login attempts. Try again later."],
  ])("shows the message for HTTP %i", async (status, detail) => {
    vi.stubGlobal("fetch", vi.fn(async () => Response.json({ detail }, { status })));
    render(<LoginForm expired={false} />);
    await fillAndSubmit();
    expect(await screen.findByRole("alert")).toHaveTextContent(detail);
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("goes to /research after a successful login", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Response.json({ user: {} })));
    render(<LoginForm expired={false} />);
    await fillAndSubmit();
    await vi.waitFor(() => expect(router.replace).toHaveBeenCalledWith("/research"));
  });

  it("explains an expired session", () => {
    render(<LoginForm expired />);
    expect(screen.getByText("Your session ended. Please log in again.")).toBeInTheDocument();
  });
});
