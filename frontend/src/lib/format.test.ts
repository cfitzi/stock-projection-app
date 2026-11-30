import { describe, expect, it } from "vitest";

import {
  addDays,
  at,
  clockTime,
  compact,
  dayLabel,
  days,
  isoWeek,
  monthLabel,
  parseQuantity,
  quantity,
  weekdayLabel,
  weekIndex,
  wholeDays,
} from "@/lib/format";

describe("quantities", () => {
  it.each([
    [950, "950"],
    [12400, "12.4k"],
    [64000, "64k"],
    [3100000, "3.1m"],
    [-1500, "−1.5k"],
  ])("writes %d as %s", (value, text) => {
    expect(compact(value)).toBe(text);
  });

  it("writes no quantity as a dash", () => {
    expect(quantity(0)).toBe("–");
    expect(quantity(500)).toBe("500");
  });

  it("never shows fewer than no days on hand", () => {
    expect(wholeDays(-4.7)).toBe("0");
    expect(days(13.4)).toBe("13 d");
    expect(days(null)).toBe("–");
    expect(wholeDays(null)).toBe("–");
  });
});

describe("dates", () => {
  it("names days, weeks and months", () => {
    expect(dayLabel("2027-01-04")).toBe("4 Jan");
    expect(weekdayLabel("2026-11-29")).toBe("Sun 29 Nov");
    expect(monthLabel("2027-01-01")).toBe("Jan 2027");
    expect(isoWeek("2026-12-28")).toBe(53);
    expect(isoWeek("2027-01-03")).toBe(53);
    expect(addDays("2026-12-28", 7)).toBe("2027-01-04");
    expect(clockTime("2026-11-30T08:05:00")).toBe("08:05");
  });

  it("finds the week a day falls in, counting earlier days as the first week", () => {
    const weeks = ["2026-11-30", "2026-12-07", "2026-12-14"];

    expect(weekIndex(weeks, "2026-12-09")).toBe(1);
    expect(weekIndex(weeks, "2026-11-01")).toBe(0);
    expect(weekIndex(weeks, "2027-03-01")).toBe(2);
  });
});

describe("typed quantities", () => {
  it.each([
    ["30000", 30000],
    ["30k", 30000],
    ["1.2m", 1200000],
    ["1,500", 1500],
    ["+10%", 110],
    ["-25%", 75],
    ["−200%", 0],
  ])("reads %s", (text, value) => {
    expect(parseQuantity(text, 100)).toBeCloseTo(value);
  });

  it("tells an empty cell from text that is no quantity", () => {
    expect(parseQuantity("  ", 100)).toBeNull();
    expect(parseQuantity("soon", 100)).toBeUndefined();
  });
});

describe("at", () => {
  it("returns the element or refuses a position that does not exist", () => {
    expect(at(["a", "b"], 1)).toBe("b");
    expect(() => at(["a"], 3)).toThrow(RangeError);
  });
});
