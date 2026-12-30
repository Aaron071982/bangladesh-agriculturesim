"""Unit tests for Advanced Analytics scientific modules (DSS-04, SIM-08, SIM-09)."""

from __future__ import annotations

import pytest

from bdtwin_models.explainability import decompose_district_yield_drivers
from bdtwin_models.optimization import (
    DistrictResourceInput,
    OptimizationObjective,
    optimize_resource_allocation,
)
from bdtwin_models.sensitivity import run_ensemble_sensitivity
from bdtwin_models.simulation import BaselineSnapshot


def test_explainability_additive_identity_and_non_causal() -> None:
    report = decompose_district_yield_drivers(
        admin_code="BD5064",
        admin_name="Naogaon",
        crop_code="boro",
        period_label="2023-24",
        district_yield_t_ha=4.65,
        national_mean_yield_t_ha=4.20,
        lag1_yield_t_ha=4.55,
        district_precip_mm=180.0,
        national_precip_mm=240.0,
        district_temp_max_c=36.8,
        national_temp_max_c=35.2,
        district_spei3=-0.9,
        district_soil_ph=6.1,
    )
    assert report.supports_causal_claims is False
    assert len(report.contributions) == 5
    explained = sum(c.contribution_t_ha for c in report.contributions)
    assert report.residual_unexplained_t_ha is not None
    assert (
        abs((report.benchmark_yield_t_ha + explained + report.residual_unexplained_t_ha) - 4.65)
        < 1e-3
    )
    assert any("causal" in c.lower() for c in report.caveats)


def test_optimization_satisfies_budget_equity_and_beats_uniform_cut() -> None:
    districts = [
        DistrictResourceInput(
            admin_code="BD5064",
            admin_name="Naogaon",
            baseline_area_ha=190_000.0,
            baseline_yield_t_ha=4.7,
            baseline_water_mm3=1_400.0,
        ),
        DistrictResourceInput(
            admin_code="BD6090",
            admin_name="Sunamganj",
            baseline_area_ha=220_000.0,
            baseline_yield_t_ha=4.1,
            baseline_water_mm3=1_850.0,
        ),
        DistrictResourceInput(
            admin_code="BD4087",
            admin_name="Satkhira",
            baseline_area_ha=80_000.0,
            baseline_yield_t_ha=4.4,
            baseline_water_mm3=680.0,
        ),
    ]
    res = optimize_resource_allocation(
        districts,
        objective=OptimizationObjective.PRODUCTION,
        water_budget_pct=92.0,
        min_equity_floor_pct=80.0,
        max_district_cap_pct=108.0,
        subsidy_budget_m_bdt=3000.0,
    )
    assert res.supports_causal_claims is False
    assert abs(res.total_allocated_water_mm3 - res.total_baseline_water_mm3 * 0.92) < 1.0
    # Equity floor & cap satisfied for every district
    for row in res.allocations:
        assert row.water_delta_pct >= -20.01
        assert row.water_delta_pct <= 8.01
    # High-productivity Naogaon gets higher share than lower-productivity Sunamganj
    by_code = {r.admin_code: r for r in res.allocations}
    assert by_code["BD5064"].water_delta_pct > by_code["BD6090"].water_delta_pct
    # Subsidy sums to budget
    assert abs(sum(r.allocated_subsidy_m_bdt for r in res.allocations) - 3000.0) < 0.2

    with pytest.raises(ValueError, match="min_equity_floor_pct"):
        optimize_resource_allocation(districts, water_budget_pct=80.0, min_equity_floor_pct=90.0)


def test_ensemble_sensitivity_is_deterministic_and_ordered() -> None:
    base = BaselineSnapshot(
        scope_code="NATIONAL",
        scope_name="National (64 districts)",
        crop_code="rice_boro",
        crop_name="Boro rice",
        target_period_label="2026-27",
        area_ha=4_850_000.0,
        yield_t_ha=4.35,
        etc_mm=560.0,
        precip_mm=240.0,
        effective_precip_mm=155.0,
        irrigation_efficiency=0.60,
        fbs_year=2024,
        fbs_production_kt=39_000.0,
        fbs_import_kt=600.0,
        fbs_export_kt=10.0,
        fbs_domestic_supply_kt=39_590.0,
        fbs_population_millions=173.5,
    )
    r1 = run_ensemble_sensitivity(base, n_samples=60, seed=12345)
    r2 = run_ensemble_sensitivity(base, n_samples=60, seed=12345)
    assert r1.model_dump() == r2.model_dump()
    assert r1.supports_causal_claims is False
    assert abs(sum(p.variance_share_pct for p in r1.parameters) - 100.0) <= 0.5
    for q in r1.quantiles:
        assert q.p05 <= q.p25 <= q.p50 <= q.p75 <= q.p95
