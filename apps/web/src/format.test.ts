import { describe, expect, it } from "vitest";

import { day, dayTime, inr, pct, pctPoints, time, share } from "./format";

describe("format", () => {
  it("formats rupees the Indian way", () => {
    expect(inr(125000)).toBe("₹1,25,000");
    expect(inr(2016.3)).toBe("₹2,016");
    expect(inr(319)).toBe("₹319.00");
  });

  it("signs percentages with a true minus", () => {
    expect(pct(0.0243)).toBe("+2.4%");
    expect(pct(-0.121)).toBe("−12.1%");
    expect(pct(0)).toBe("0.0%");
    expect(pctPoints(17.64)).toBe("+17.6%");
    expect(pctPoints(-4)).toBe("−4.0%");
  });

  it("formats dates and 12-hour times in India time", () => {
    expect(day("2026-12-12")).toBe("12 Dec 2026");
    expect(time("2026-12-14T11:00:00Z")).toBe("4:30 pm");
    expect(dayTime("2026-12-14T11:00:00Z")).toBe("14 Dec 2026, 4:30 pm");
  });

  it("shows a dash for missing values", () => {
    expect(pct(null)).toBe("–");
    expect(inr(undefined)).toBe("–");
  });
});

describe("share", () => {
  it("is an unsigned percentage with no decimals", () => {
    expect(share(0.4412)).toBe("44%");
    expect(share(1)).toBe("100%");
    expect(share(null)).toBe("–");
  });
});
