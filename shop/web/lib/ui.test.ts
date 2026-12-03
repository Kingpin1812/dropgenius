import { describe, expect, it } from "vitest";

import { BUTTON_DANGER, BUTTON_PRIMARY, BUTTON_SECONDARY, CARD, FOCUS, INPUT, LINK } from "./ui";

const BUTTONS = { BUTTON_PRIMARY, BUTTON_SECONDARY, BUTTON_DANGER };

describe("shared control styles (Phase 12b, same as the dashboard)", () => {
  it.each(Object.entries({ ...BUTTONS, INPUT }))("%s shows a focus ring for keyboard users", (_, cls) => {
    expect(cls).toContain("focus-visible:ring-2");
    expect(cls).toContain("focus-visible:ring-accent");
  });

  it.each(Object.entries(BUTTONS))("%s presses in, except with reduced motion", (_, cls) => {
    expect(cls).toContain("active:scale-[0.97]");
    expect(cls).toContain("motion-reduce:active:scale-100");
  });

  // Windows contrast themes drop box-shadow rings. `outline-hidden` keeps a transparent outline
  // that those themes paint visible; `outline-none` would leave no focus indicator at all.
  it.each(Object.entries({ ...BUTTONS, INPUT, LINK, FOCUS }))(
    "%s keeps a focus outline in Windows contrast themes",
    (_, cls) => {
      expect(cls).toContain("outline-hidden");
      expect(cls).not.toContain("outline-none");
    },
  );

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
