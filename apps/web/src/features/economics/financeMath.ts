/**
 * Pure deterministic gross margin (ECON-03/04/06) and investment NPV (FIN-02/05) calculators.
 * Mirrors `models/bdtwin_models/economics.py` for interactive client-side assumption exploration.
 * Every input is explicitly labelled as a user assumption because ECON-02 (district input costs)
 * and FIN-01 (MoF iBAS++ budgets) have no open machine-readable API.
 */

export interface GrossMarginInput {
  yieldTHa: number;
  farmGatePriceBdtPerKg: number;
  seedCostBdtHa: number;
  fertilizerCostBdtHa: number;
  irrigationCostBdtHa: number;
  labourCostBdtHa: number;
  otherCostBdtHa: number;
}

export interface SensitivityRow {
  driver: string;
  minus15Margin: number;
  plus15Margin: number;
  spreadBdtHa: number;
}

export interface GrossMarginResult {
  revenueBdtHa: number;
  totalCostBdtHa: number;
  grossMarginBdtHa: number;
  unitCostBdtPerKg: number | null;
  benefitCostRatio: number | null;
  breakevenPriceBdtPerKg: number | null;
  breakevenYieldTHa: number | null;
  sensitivity: SensitivityRow[];
}

export function computeGrossMargin(input: GrossMarginInput): GrossMarginResult {
  const y = Math.max(0, input.yieldTHa);
  const p = Math.max(0, input.farmGatePriceBdtPerKg);
  const seed = Math.max(0, input.seedCostBdtHa);
  const fert = Math.max(0, input.fertilizerCostBdtHa);
  const irr = Math.max(0, input.irrigationCostBdtHa);
  const lab = Math.max(0, input.labourCostBdtHa);
  const other = Math.max(0, input.otherCostBdtHa);

  const revenue = Math.round(y * 1000 * p);
  const totalCost = Math.round(seed + fert + irr + lab + other);
  const margin = revenue - totalCost;
  const unitCost = y > 0 ? Number((totalCost / (y * 1000)).toFixed(2)) : null;
  const bcr = totalCost > 0 ? Number((revenue / totalCost).toFixed(3)) : null;
  const breakevenPrice = unitCost;
  const breakevenYield = p > 0 ? Number((totalCost / (p * 1000)).toFixed(2)) : null;

  const evalMargin = (overrides: Partial<GrossMarginInput>) => {
    const m = { ...input, ...overrides };
    const rev = Math.max(0, m.yieldTHa) * 1000 * Math.max(0, m.farmGatePriceBdtPerKg);
    const cost =
      Math.max(0, m.seedCostBdtHa) +
      Math.max(0, m.fertilizerCostBdtHa) +
      Math.max(0, m.irrigationCostBdtHa) +
      Math.max(0, m.labourCostBdtHa) +
      Math.max(0, m.otherCostBdtHa);
    return Math.round(rev - cost);
  };

  const rows: SensitivityRow[] = [
    {
      driver: "Farm-gate price (±15%)",
      minus15Margin: evalMargin({ farmGatePriceBdtPerKg: p * 0.85 }),
      plus15Margin: evalMargin({ farmGatePriceBdtPerKg: p * 1.15 }),
      spreadBdtHa: 0,
    },
    {
      driver: "Yield (±15%)",
      minus15Margin: evalMargin({ yieldTHa: y * 0.85 }),
      plus15Margin: evalMargin({ yieldTHa: y * 1.15 }),
      spreadBdtHa: 0,
    },
    {
      driver: "Labour cost (±15%)",
      minus15Margin: evalMargin({ labourCostBdtHa: lab * 0.85 }),
      plus15Margin: evalMargin({ labourCostBdtHa: lab * 1.15 }),
      spreadBdtHa: 0,
    },
    {
      driver: "Irrigation cost (±15%)",
      minus15Margin: evalMargin({ irrigationCostBdtHa: irr * 0.85 }),
      plus15Margin: evalMargin({ irrigationCostBdtHa: irr * 1.15 }),
      spreadBdtHa: 0,
    },
    {
      driver: "Fertilizer cost (±15%)",
      minus15Margin: evalMargin({ fertilizerCostBdtHa: fert * 0.85 }),
      plus15Margin: evalMargin({ fertilizerCostBdtHa: fert * 1.15 }),
      spreadBdtHa: 0,
    },
  ].map((r) => ({ ...r, spreadBdtHa: Math.abs(r.plus15Margin - r.minus15Margin) }));

  rows.sort((a, b) => b.spreadBdtHa - a.spreadBdtHa);

  return {
    revenueBdtHa: revenue,
    totalCostBdtHa: totalCost,
    grossMarginBdtHa: margin,
    unitCostBdtPerKg: unitCost,
    benefitCostRatio: bcr,
    breakevenPriceBdtPerKg: breakevenPrice,
    breakevenYieldTHa: breakevenYield,
    sensitivity: rows,
  };
}

export interface InvestmentNpvInput {
  initialCapexBdt: number;
  annualOpexBdt: number;
  annualBenefitBdt: number;
  horizonYears: number;
  discountRate: number; // decimal, e.g. 0.08 for 8%
}

export interface InvestmentNpvResult {
  npvBdt: number;
  pvBenefitsBdt: number;
  pvCostsBdt: number;
  bcr: number | null;
  paybackYear: number | null;
  discountCurve: { ratePct: number; npvBdt: number }[];
}

export function computeInvestmentNpv(input: InvestmentNpvInput): InvestmentNpvResult {
  const capex = Math.max(0, input.initialCapexBdt);
  const opex = Math.max(0, input.annualOpexBdt);
  const benefit = Math.max(0, input.annualBenefitBdt);
  const horizon = Math.max(1, Math.min(30, Math.round(input.horizonYears)));
  const r = Math.max(0, Math.min(0.5, input.discountRate));

  const evalAtRate = (rate: number) => {
    let pvB = 0;
    let pvC = capex;
    let cum = -capex;
    let payback: number | null = capex === 0 ? 0 : null;
    for (let t = 1; t <= horizon; t++) {
      const df = (1 + rate) ** t;
      pvB += benefit / df;
      pvC += opex / df;
      cum += (benefit - opex) / df;
      if (payback === null && cum >= 0) {
        payback = t;
      }
    }
    return { pvB, pvC, npv: pvB - pvC, payback };
  };

  const base = evalAtRate(r);
  const rates = [0.04, 0.06, 0.08, 0.1, 0.12];
  return {
    npvBdt: Math.round(base.npv),
    pvBenefitsBdt: Math.round(base.pvB),
    pvCostsBdt: Math.round(base.pvC),
    bcr: base.pvC > 0 ? Number((base.pvB / base.pvC).toFixed(3)) : null,
    paybackYear: base.payback,
    discountCurve: rates.map((rate) => ({
      ratePct: Math.round(rate * 100),
      npvBdt: Math.round(evalAtRate(rate).npv),
    })),
  };
}
