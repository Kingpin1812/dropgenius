import { describe, expect, it } from "vitest";

import { BUTTON_DANGER, BUTTON_PRIMARY, BUTTON_SECONDARY, CARD, INPUT } from "./ui";

const BUTTONS = { BUTTON_PRIMARY, BUTTON_SECONDARY, BUTTON_DANGER };

describe("shared control styles (Phase 12)", () => {
  it.each(Object.entries({ ...BUTTONS, INPUT }))("%s shows a focus ring for keyboard users", (_, cls) => {
    expect(cls).toContain("focus-visible:ring-2");
    expect(cls).toContain("focus-visible:ring-accent");
  });

  it.each(Object.entries(BUTTONS))("%s presses in, except with reduced motion", (_, cls) => {
    expect(cls).toContain("active:scale-[0.97]");
    expect(cls).toContain("motion-reduce:active:scale-100");
  });

  it("the primary button uses the accent fill", () => {
    expect(BUTTON_PRIMARY).toContain("bg-accent-fill");
  });

  it("inputs use 16 px text so phones don't zoom in", () => {
    expect(INPUT).toContain("text-base");
  });

  it("cards use the 14 px radius", () => {
    expect(CARD).toContain("rounded-[14px]");
  });
});
