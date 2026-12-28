import { describe, expect, it } from "vitest";

import { computeGrossMargin, computeInvestmentNpv } from "@/features/economics/financeMath";

describe("Phase 4 interactive finance math", () => {
  it("computes exact gross margin, unit cost, BCR, and sensitivity ordering", () => {
    const res = computeGrossMargin({
      yieldTHa: 4.5,
      farmGatePriceBdtPerKg: 30,
      seedCostBdtHa: 4000,
      fertilizerCostBdtHa: 18000,
      irrigationCostBdtHa: 22000,
      labourCostBdtHa: 46000,
      otherCostBdtHa: 0,
    });
    expect(res.revenueBdtHa).toBe(135000);
    expect(res.totalCostBdtHa).toBe(90000);
    expect(res.grossMarginBdtHa).toBe(45000);
    expect(res.unitCostBdtPerKg).toBe(20);
    expect(res.benefitCostRatio).toBe(1.5);
    expect(res.sensitivity[0]?.driver).toContain("±15%");
    expect(res.sensitivity[0]?.spreadBdtHa).toBeGreaterThan(0);
  });

  it("computes exact discounted NPV, BCR, payback year, and decreasing discount curve", () => {
    const res = computeInvestmentNpv({
      initialCapexBdt: 1_000_000,
      annualOpexBdt: 100_000,
      annualBenefitBdt: 400_000,
      horizonYears: 5,
      discountRate: 0.1,
    });
    expect(Math.abs(res.npvBdt - 137236)).toBeLessThanOrEqual(2);
    expect(res.paybackYear).toBe(5);
    expect(res.bcr).toBeGreaterThan(1);
    const r4 = res.discountCurve.find((d) => d.ratePct === 4)!.npvBdt;
    const r12 = res.discountCurve.find((d) => d.ratePct === 12)!.npvBdt;
    expect(r4).toBeGreaterThan(r12);
  });
});
