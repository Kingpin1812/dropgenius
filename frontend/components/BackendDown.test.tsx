// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { BackendDown } from "./BackendDown";

const router = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

describe("BackendDown", () => {
  it("explains the problem and retries by reloading the page data", async () => {
    render(<BackendDown message="Can't reach the DropGenius server. Is it running?" />);
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Can't reach the DropGenius server. Is it running?",
    );
    await userEvent.setup().click(screen.getByRole("button", { name: "Retry" }));
    expect(router.refresh).toHaveBeenCalledOnce();
  });
});
