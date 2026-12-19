import { describe, expect, test } from "vitest";

import { dayTicks } from "./TimeChart";

describe("dayTicks", () => {
  test("a month of days is labelled by day, never as 'Dec 26'", () => {
    const tick = dayTicks("2026-11-18", "2026-12-18");
    expect(tick("2026-11-18")).toBe("18 Nov");
    expect(tick("2026-12-18")).toBe("18 Dec");
  });

  test("three months is still labelled by day", () => {
    expect(dayTicks("2026-09-18", "2026-12-18")("2026-10-01")).toBe("1 Oct");
  });

  test("longer ranges are labelled by month and the full year", () => {
    const tick = dayTicks("2025-12-18", "2026-12-18");
    expect(tick("2025-12-18")).toBe("Dec 2025");
    expect(tick("2026-06-01")).toBe("Jun 2026");
  });
});
