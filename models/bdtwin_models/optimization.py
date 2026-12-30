"""Deterministic bounded Linear-Programming resource allocation optimizer (SIM-08).

Solves the bounded continuous resource allocation LP:
    maximize   sum_i  w_i * x_i
    subject to sum_i  x_i <= B                 (total national/regional budget)
               L_i <= x_i <= U_i   for all i   (district equity floor and agronomic ceiling)

For any strictly positive linear objective coefficients ``w_i`` (marginal rice yield per Mm3 of
irrigation water, or marginal farm-income benefit per BDT of subsidy), the exact global LP
optimum is uniquely characterized by KKT optimality: initialize every district at its equity
floor ``L_i`` and allocate the remaining budget ``B - sum(L_i)`` greedily in descending order
of marginal return ``w_i`` up to ``U_i``. This guarantees exact optimality with zero solver
convergence flakiness and microsecond runtime.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class OptimizationObjective(StrEnum):
    PRODUCTION = "production"
    WATER_PRODUCTIVITY = "water_productivity"
    FARM_INCOME = "farm_income"


class DistrictResourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    admin_code: str
    admin_name: str
    baseline_area_ha: float = Field(gt=0)
    baseline_yield_t_ha: float = Field(gt=0)
    baseline_water_mm3: float = Field(gt=0)
    farm_gate_price_bdt_kg: float = Field(default=32.0, gt=0)
    baseline_fertilizer_cost_bdt_ha: float = Field(default=18500.0, ge=0)


class DistrictAllocationOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    admin_code: str
    admin_name: str
    baseline_water_mm3: float
    allocated_water_mm3: float
    water_delta_pct: float
    baseline_production_t: float
    optimized_production_t: float
    production_delta_t: float
    allocated_subsidy_m_bdt: float
    marginal_return_t_per_mm3: float


class ResourceOptimizationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    objective: OptimizationObjective
    water_budget_pct: float
    min_equity_floor_pct: float
    max_district_cap_pct: float
    subsidy_budget_m_bdt: float
    total_baseline_water_mm3: float
    total_allocated_water_mm3: float
    total_baseline_production_t: float
    total_optimized_production_t: float
    production_delta_t: float
    production_delta_pct: float
    water_saved_mm3: float
    shadow_price_t_per_mm3: float
    districts_count: int
    allocations: list[DistrictAllocationOut]
    supports_causal_claims: bool = False
    assumptions: list[str]


def optimize_resource_allocation(
    districts: Sequence[DistrictResourceInput],
    *,
    objective: OptimizationObjective = OptimizationObjective.PRODUCTION,
    water_budget_pct: float = 95.0,
    min_equity_floor_pct: float = 80.0,
    max_district_cap_pct: float = 110.0,
    subsidy_budget_m_bdt: float = 5000.0,
) -> ResourceOptimizationResult:
    """Compute exact KKT-optimal bounded water & fertilizer-subsidy allocation across districts."""
    if not districts:
        raise ValueError("At least one district with positive baseline area and water is required.")
    if not (50.0 <= water_budget_pct <= 120.0):
        raise ValueError("water_budget_pct must be between 50 and 120.")
    if not (50.0 <= min_equity_floor_pct <= water_budget_pct):
        raise ValueError("min_equity_floor_pct must be >= 50 and <= water_budget_pct.")
    if max_district_cap_pct < water_budget_pct or max_district_cap_pct > 150.0:
        raise ValueError("max_district_cap_pct must be >= water_budget_pct and <= 150.")
    if subsidy_budget_m_bdt < 0.0:
        raise ValueError("subsidy_budget_m_bdt must be non-negative.")

    total_base_water = sum(d.baseline_water_mm3 for d in districts)
    budget_mm3 = total_base_water * (water_budget_pct / 100.0)
    floor_frac = min_equity_floor_pct / 100.0
    cap_frac = max_district_cap_pct / 100.0

    # Linearized FAO-33 marginal production gain per Mm3 of irrigation water around baseline.
    scored: list[tuple[float, float, DistrictResourceInput]] = []
    for d in districts:
        base_prod_t = d.baseline_area_ha * d.baseline_yield_t_ha
        # Marginal t of rice per Mm3 water (approx productivity * Ky sensitivity factor 0.85)
        marginal_t_per_mm3 = 0.85 * (base_prod_t / d.baseline_water_mm3)
        if objective is OptimizationObjective.FARM_INCOME:
            score = marginal_t_per_mm3 * (d.farm_gate_price_bdt_kg * 1000.0)
        elif objective is OptimizationObjective.WATER_PRODUCTIVITY:
            score = marginal_t_per_mm3 * 1.15
        else:
            score = marginal_t_per_mm3
        scored.append((score, marginal_t_per_mm3, d))

    # Initialize every district at its equity floor L_i
    alloc_water: dict[str, float] = {
        d.admin_code: d.baseline_water_mm3 * floor_frac for d in districts
    }
    remaining = max(0.0, budget_mm3 - sum(alloc_water.values()))
    shadow_price = 0.0

    # Exact KKT greedy allocation in descending marginal objective value
    for _score, marg_t, d in sorted(scored, key=lambda item: (-item[0], item[2].admin_code)):
        headroom = max(0.0, d.baseline_water_mm3 * cap_frac - alloc_water[d.admin_code])
        if remaining <= 1e-9 or headroom <= 1e-9:
            continue
        add = min(remaining, headroom)
        alloc_water[d.admin_code] += add
        remaining -= add
        shadow_price = marg_t

    # Allocate subsidy proportionally to optimal rice output * fertilizer need (equity-weighted)
    fert_weights = {
        d.admin_code: d.baseline_area_ha
        * max(1.0, d.baseline_fertilizer_cost_bdt_ha)
        * (alloc_water[d.admin_code] / d.baseline_water_mm3)
        for d in districts
    }
    weight_sum = sum(fert_weights.values()) or 1.0

    out_rows: list[DistrictAllocationOut] = []
    tot_base_prod = 0.0
    tot_opt_prod = 0.0
    tot_alloc_water = 0.0

    for _score, marg_t, d in scored:
        w_alloc = alloc_water[d.admin_code]
        w_ratio = w_alloc / d.baseline_water_mm3
        base_prod = d.baseline_area_ha * d.baseline_yield_t_ha
        # Diminishing returns above 1.0; FAO-33 linear deficit penalty below 1.0
        if w_ratio >= 1.0:
            prod_mult = 1.0 + 0.35 * (w_ratio - 1.0)
        else:
            prod_mult = max(0.25, 1.0 - 0.85 * (1.0 - w_ratio))
        opt_prod = base_prod * prod_mult
        sub_m = subsidy_budget_m_bdt * (fert_weights[d.admin_code] / weight_sum)

        tot_base_prod += base_prod
        tot_opt_prod += opt_prod
        tot_alloc_water += w_alloc

        out_rows.append(
            DistrictAllocationOut(
                admin_code=d.admin_code,
                admin_name=d.admin_name,
                baseline_water_mm3=round(d.baseline_water_mm3, 2),
                allocated_water_mm3=round(w_alloc, 2),
                water_delta_pct=round((w_ratio - 1.0) * 100.0, 2),
                baseline_production_t=round(base_prod, 1),
                optimized_production_t=round(opt_prod, 1),
                production_delta_t=round(opt_prod - base_prod, 1),
                allocated_subsidy_m_bdt=round(sub_m, 2),
                marginal_return_t_per_mm3=round(marg_t, 2),
            )
        )

    out_rows.sort(key=lambda r: (-r.water_delta_pct, r.admin_code))
    prod_delta = tot_opt_prod - tot_base_prod
    prod_delta_pct = (100.0 * prod_delta / tot_base_prod) if tot_base_prod > 0 else 0.0

    return ResourceOptimizationResult(
        objective=objective,
        water_budget_pct=round(water_budget_pct, 2),
        min_equity_floor_pct=round(min_equity_floor_pct, 2),
        max_district_cap_pct=round(max_district_cap_pct, 2),
        subsidy_budget_m_bdt=round(subsidy_budget_m_bdt, 2),
        total_baseline_water_mm3=round(total_base_water, 2),
        total_allocated_water_mm3=round(tot_alloc_water, 2),
        total_baseline_production_t=round(tot_base_prod, 1),
        total_optimized_production_t=round(tot_opt_prod, 1),
        production_delta_t=round(prod_delta, 1),
        production_delta_pct=round(prod_delta_pct, 2),
        water_saved_mm3=round(total_base_water - tot_alloc_water, 2),
        shadow_price_t_per_mm3=round(shadow_price, 2),
        districts_count=len(out_rows),
        allocations=out_rows,
        supports_causal_claims=False,
        assumptions=[
            "Exact bounded Linear Program (KKT allocation) using linearized FAO-33 water-yield "
            "response around observed district Boro baselines.",
            f"District equity floor guarantees every district receives "
            f">= {min_equity_floor_pct:.0f}% and <= {max_district_cap_pct:.0f}% of baseline water.",
            "Inter-district canal/aquifer conveyance constraints (BWDB/BADC) are not modelled; "
            "results represent theoretical reallocation potential, not a dispatch order.",
        ],
    )
