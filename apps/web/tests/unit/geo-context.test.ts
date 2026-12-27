import { describe, expect, it } from "vitest";

import { COUNTRY_ISO3, isCountryCode, isCountrySelection } from "@/features/map/geo-context";

describe("country geographic context", () => {
  it("recognises BGD as the national ISO3 code", () => {
    expect(COUNTRY_ISO3).toBe("BGD");
    expect(isCountryCode("BGD")).toBe(true);
    expect(isCountryCode("bgd")).toBe(true);
    expect(isCountryCode(" BD2003 ")).toBe(false);
    expect(isCountryCode(null)).toBe(false);
  });

  it("recognises tile features with level=country without requiring ADM codes", () => {
    expect(isCountrySelection({ code: "BGD", level: "country" })).toBe(true);
    expect(isCountrySelection({ code: "BGD", level: "district" })).toBe(true);
    expect(isCountrySelection({ code: "X", level: "country" })).toBe(true);
    expect(isCountrySelection({ code: "BD2003", level: "district" })).toBe(false);
  });
});
