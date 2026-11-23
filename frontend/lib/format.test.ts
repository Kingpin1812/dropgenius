import { describe, expect, it } from "vitest";

import { connectorLabel, connectorStatusLabel, formatLocal, statusLabel } from "./format";

describe("format", () => {
  it("formats an ISO time in the given locale and zone", () => {
    expect(formatLocal("2026-11-21T10:30:00Z", { locale: "en-US", timeZone: "UTC" })).toMatch(
      /^Nov 21, 2026,\s10:30\sAM$/,
    );
    expect(formatLocal("2026-11-21T10:30:00Z", { locale: "en-IN", timeZone: "Asia/Kolkata" })).toMatch(
      /4:00\spm/i,
    );
  });

  it("returns the raw text for a value that is not a date", () => {
    expect(formatLocal("not a date")).toBe("not a date");
  });

  it("labels statuses as words", () => {
    expect(["queued", "running", "completed", "failed"].map(statusLabel)).toEqual([
      "Queued",
      "Running",
      "Completed",
      "Failed",
    ]);
    expect(statusLabel("shortlisted")).toBe("Shortlisted");
    expect(statusLabel("something_new")).toBe("something_new");
  });

  it("labels connectors and their states", () => {
    expect(connectorLabel("google_trends")).toBe("Google Trends");
    expect(connectorLabel("searxng")).toBe("Web search (SearXNG)");
    expect(connectorLabel("youtube")).toBe("YouTube");
    expect(connectorStatusLabel("not_configured")).toBe("Not configured");
    expect(connectorStatusLabel("success")).toBe("OK");
    expect(connectorStatusLabel("partial")).toBe("Partial results");
  });
});
