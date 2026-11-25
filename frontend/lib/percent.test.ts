import { describe, expect, it } from "vitest";

import { percentToRate, rateToPercent } from "./percent";

describe("percentToRate (string arithmetic, never floats)", () => {
  it.each([
    ["18", "0.18"],
    ["5.25", "0.0525"],
    ["0", "0"],
    ["100", "1"],
    ["0.5", "0.005"],
    [" 7 ", "0.07"],
  ])("%s%% -> %s", (input, rate) => {
    expect(percentToRate(input)).toBe(rate);
  });

  it("blank means unknown", () => {
    expect(percentToRate("")).toBeNull();
    expect(percentToRate("   ")).toBeNull();
  });

  it.each(["abc", "1,5", "-3", "101", "1.23456", "1e2"])("refuses %s", (input) => {
    expect(() => percentToRate(input)).toThrow();
  });
});

describe("rateToPercent", () => {
  it.each([
    ["0.1800", "18"],
    ["0.0525", "5.25"],
    ["0.0000", "0"],
    ["1.0000", "100"],
    ["0.005", "0.5"],
  ])("%s -> %s%%", (rate, percent) => {
    expect(rateToPercent(rate)).toBe(percent);
  });

  it("unknown stays blank", () => {
    expect(rateToPercent(null)).toBe("");
  });
});
