import { describe, expect, it } from "vitest";

import {
  day,
  clockText,
  dayTime,
  inr,
  level,
  paise,
  pct,
  pct2f,
  pctPoints,
  price,
  rupeesToPaise,
  share,
  signedInr,
  signedPaise,
  time,
} from "./format";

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

  it("shows prices with paise and index levels without ₹", () => {
    expect(price(1284.5)).toBe("₹1,284.50");
    expect(price(125000.5)).toBe("₹1,25,000.50");
    expect(level(24612.3)).toBe("24,612.30");
    expect(signedInr(15.2)).toBe("+₹15.20");
    expect(signedInr(-109)).toBe("−₹109.00");
    expect(signedInr(null)).toBe("–");
    expect(price(undefined)).toBe("–");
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

describe("paise helpers", () => {
  it("formats paise with Indian grouping and a real minus", () => {
    expect(paise(1284500)).toBe("₹12,845.00");
    expect(paise(50000000)).toBe("₹5,00,000.00");
    expect(paise(null)).toBe("–");
    expect(signedPaise(15200)).toBe("+₹152.00");
    expect(signedPaise(-10900)).toBe("−₹109.00");
    expect(signedPaise(0)).toBe("₹0.00");
  });

  it("reads typed rupees as paise", () => {
    expect(rupeesToPaise("1,280.5")).toBe(128050);
    expect(rupeesToPaise("₹500")).toBe(50000);
    expect(rupeesToPaise(" 1,00,000 ")).toBe(10000000);
    expect(rupeesToPaise("0.07")).toBe(7);
    for (const bad of ["", "abc", "-5", "1.234", "1..2", "1e3", "12 000", "."]) {
      expect(rupeesToPaise(bad)).toBeNull();
    }
  });
});

describe("clockText", () => {
  it("writes 12-hour times", () => {
    expect(clockText("15:20")).toBe("3:20 pm");
    expect(clockText("09:05")).toBe("9:05 am");
    expect(clockText("12:00")).toBe("12:00 pm");
    expect(clockText("00:30")).toBe("12:30 am");
  });
});

describe("pct2f", () => {
  it("signs and keeps two decimals", () => {
    expect(pct2f(0.0276)).toBe("+2.76%");
    expect(pct2f(-0.0109)).toBe("−1.09%");
    expect(pct2f(null)).toBe("–");
  });
});
