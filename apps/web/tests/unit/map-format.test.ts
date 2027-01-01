import { describe, expect, it } from "vitest";

import { formatPeriod, formatValue } from "@/features/map/format";

describe("map number and period labels", () => {
  it("spells out periods", () => {
    expect(formatPeriod("2023-24", "en")).toBe("2023-24");
    expect(formatPeriod("2025", "en")).toBe("2025");
    expect(formatPeriod("2025-12", "en")).toBe("Dec 2025");
    expect(formatPeriod("2026-10-D1", "en")).toBe("1–10 Oct 2026");
    expect(formatPeriod("2026-10-D2", "en")).toBe("11–20 Oct 2026");
    expect(formatPeriod("2026-02-D3", "en")).toBe("21–28 Feb 2026");
    expect(formatPeriod("static", "en")).toBe("undated");
  });

  it("tells a crop season from a month", () => {
    expect(formatPeriod("2011-12", "en", "crops")).toBe("2011-12");
    expect(formatPeriod("2011-12", "en", "prices")).toBe("Dec 2011");
  });

  it("writes Bangla digits and month names", () => {
    expect(formatPeriod("2025-12", "bn")).toMatch(/ডিসেম্বর|ডিসে/);
    expect(formatValue(1234.5, "bn")).toBe("১,২৩৪.৫");
  });

  it("keeps small values readable and never shows a small value as zero", () => {
    expect(formatValue(4.3193, "en")).toBe("4.32");
    expect(formatValue(1191234.4, "en")).toBe("1,191,234");
    expect(formatValue(0.00042, "en")).toBe("0.00042");
    expect(formatValue(0, "en")).toBe("0");
    expect(formatValue(-0.004, "en")).toBe("-0.004");
  });
});
