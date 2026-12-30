"""Deterministic 10-stage policy & climate scenario simulation engine (SIM-01..07, REPRO-01/02).

Scientific-integrity & reproducibility invariants:
- Strictly deterministic given `(baseline, parameters, seed)` via `numpy.random.default_rng`.
- Every output carries `data_nature = "scenario"`, `is_hypothetical = True`, and
  `supports_causal_claims = False` unless backed by peer-reviewed causal identification evidence.
- Uncertainty intervals (80% and 95%) propagate BOTH historical baseline yield RMSE and
  parameter uncertainty (+/-25% on FAO-33 water-response factor Ky and heat-stress slope) via
  1,000-draw seeded Monte Carlo (`lower_95 <= lower_80 <= point <= upper_80 <= upper_95`).
- National food balance propagation uses real FAOSTAT Bangladesh Rice Food Balance accounting
  (paddy-to-milled conversion ratio 0.67, domestic supply, import dependency, self-sufficiency).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from bdtwin_models.water import usda_scs_effective_rain_mm

SIMULATION_MODEL_SLUG = "bdtwin-policy-sim-fao33-v1"
SIMULATION_MC_DRAWS = 1000
DEFAULT_SIM_SEED = 20261228

# Documented biophysical response parameters (FAO Irrigation & Drainage Paper 33 + rice agronomy).
FAO33_RICE_KY = 1.20  # Yield response factor to relative ET deficit
ET0_TEMP_ELASTICITY_PER_C = 0.045  # ~4.5% ET0 increase per +1 C warming
HEAT_YIELD_PENALTY_PER_C = 0.040  # ~4.0% rice yield loss per +1 C above baseline T_max
PADDY_TO_MILLED_RATIO = 0.67
BASELINE_YIELD_RMSE_T_HA = 0.2134  # From Phase 3 boro-yield-ridge-v1 out-of-sample CV


@dataclass(frozen=True)
class ScenarioParameters:
    rainfall_delta_pct: float = 0.0  # -40 to +40
    temp_delta_c: float = 0.0  # -1.0 to +3.5
    irrigation_efficiency_target: float = 0.60  # 0.45 to 0.85 (baseline 0.60)
    irrigated_area_change_pct: float = 0.0  # -25 to +25
    fertilizer_subsidy_pct: float = 0.0  # 0 to 50 (% of baseline fertilizer cost)
    farm_gate_price_shock_pct: float = 0.0  # -30 to +30
    baseline_farm_gate_price_bdt_kg: float = 32.0
    baseline_fertilizer_cost_bdt_ha: float = 18500.0
    baseline_other_input_cost_bdt_ha: float = 84000.0

    def validate(self) -> None:
        if not (-40.0 <= self.rainfall_delta_pct <= 40.0):
            raise ValueError("rainfall_delta_pct must be between -40 and +40")
        if not (-1.0 <= self.temp_delta_c <= 3.5):
            raise ValueError("temp_delta_c must be between -1.0 and +3.5")
        if not (0.45 <= self.irrigation_efficiency_target <= 0.85):
            raise ValueError("irrigation_efficiency_target must be between 0.45 and 0.85")
        if not (-25.0 <= self.irrigated_area_change_pct <= 25.0):
            raise ValueError("irrigated_area_change_pct must be between -25 and +25")
        if not (0.0 <= self.fertilizer_subsidy_pct <= 50.0):
            raise ValueError("fertilizer_subsidy_pct must be between 0 and 50")
        if not (-30.0 <= self.farm_gate_price_shock_pct <= 30.0):
            raise ValueError("farm_gate_price_shock_pct must be between -30 and +30")


@dataclass(frozen=True)
class BaselineSnapshot:
    scope_code: str  # District code e.g. 'BD5064' or 'NATIONAL'
    scope_name: str
    crop_code: str
    crop_name: str
    target_period_label: str
    area_ha: float
    yield_t_ha: float
    etc_mm: float
    precip_mm: float
    effective_precip_mm: float
    irrigation_efficiency: float
    # National FAOSTAT Rice Food Balance baseline (1000 t paddy-equivalent)
    fbs_year: int
    fbs_production_kt: float
    fbs_import_kt: float
    fbs_export_kt: float
    fbs_domestic_supply_kt: float
    fbs_population_millions: float


def _interval_stats(point: float, draws: np.ndarray) -> tuple[float, float, float, float]:
    """Return ordered (lower_80, upper_80, lower_95, upper_95) bracketing `point`."""
    q025, q10, q90, q975 = np.quantile(draws, [0.025, 0.10, 0.90, 0.975])
    lo95 = min(float(q025), point)
    lo80 = min(max(float(q10), lo95), point)
    hi80 = max(float(q90), point)
    hi95 = max(float(q975), hi80)
    return round(lo80, 4), round(hi80, 4), round(lo95, 4), round(hi95, 4)


def _metric_row(
    *,
    code: str,
    label: str,
    unit: str,
    baseline: float,
    scenario: float,
    draws: np.ndarray | None = None,
) -> dict[str, Any]:
    delta = round(scenario - baseline, 4)
    delta_pct = round((delta / abs(baseline)) * 100.0, 2) if abs(baseline) > 1e-9 else None
    lo80 = hi80 = lo95 = hi95 = None
    if draws is not None and draws.size > 0:
        lo80, hi80, lo95, hi95 = _interval_stats(scenario, draws)
    return {
        "metric_code": code,
        "metric_label": label,
        "unit": unit,
        "baseline_value": round(baseline, 4),
        "scenario_value": round(scenario, 4),
        "delta_value": delta,
        "delta_pct": delta_pct,
        "lower_80": lo80,
        "upper_80": hi80,
        "lower_95": lo95,
        "upper_95": hi95,
        "data_nature": "scenario",
        "is_hypothetical": True,
    }


def run_policy_simulation(
    baseline: BaselineSnapshot,
    params: ScenarioParameters,
    *,
    seed: int = DEFAULT_SIM_SEED,
) -> dict[str, Any]:
    """Execute the deterministic 10-stage simulation pipeline (blueprint §8)."""
    params.validate()
    rng = np.random.default_rng(seed)

    # Stage 3: Weather & FAO-56 water-balance shock
    base_etc = max(100.0, baseline.etc_mm)
    base_peff = max(0.0, baseline.effective_precip_mm)
    base_nir = max(0.0, base_etc - base_peff)
    base_eff = max(0.3, baseline.irrigation_efficiency)
    base_gir = base_nir / base_eff
    base_vol_mcm = (base_gir / 1000.0) * (baseline.area_ha * 10_000.0) / 1_000_000.0

    scen_precip = max(0.0, baseline.precip_mm * (1.0 + params.rainfall_delta_pct / 100.0))
    # Preserve exact monthly-summed baseline effective precipitation at zero rainfall shock,
    # and scale nonlinearly by the USDA SCS ratio when rainfall deviates from baseline.
    if abs(params.rainfall_delta_pct) < 1e-9:
        scen_peff = base_peff
    else:
        base_scs = 5.0 * usda_scs_effective_rain_mm(max(0.0, baseline.precip_mm) / 5.0)
        scen_scs = 5.0 * usda_scs_effective_rain_mm(scen_precip / 5.0)
        if base_scs > 1e-6 and base_peff > 0.0:
            scen_peff = min(scen_precip, base_peff * (scen_scs / base_scs))
        else:
            scen_peff = scen_scs
    scen_etc = base_etc * (1.0 + ET0_TEMP_ELASTICITY_PER_C * params.temp_delta_c)
    scen_nir = max(0.0, scen_etc - scen_peff)
    scen_gir = scen_nir / params.irrigation_efficiency_target

    # Stage 4: Crop yield & area response (FAO-33 water stress + flowering heat stress)
    # Irrigated Boro buffers 75% of rainfall deficit via pumping; rainfed Aus/Aman buffers 25%.
    irr_buffer = 0.75 if baseline.crop_code == "rice_boro" else 0.25
    unmet_water_mm = max(0.0, (scen_nir - base_nir) * (1.0 - irr_buffer))
    rel_et_deficit = min(0.5, unmet_water_mm / max(1.0, scen_etc))

    water_factor = max(0.45, 1.0 - FAO33_RICE_KY * rel_et_deficit)
    heat_factor = max(0.55, 1.0 - HEAT_YIELD_PENALTY_PER_C * max(0.0, params.temp_delta_c))
    # Modest positive fertilizer-access response (0.12% yield per 1% subsidy, capped at +6%)
    subsidy_yield_factor = 1.0 + min(0.06, 0.0012 * params.fertilizer_subsidy_pct)

    scen_yield = max(0.5, baseline.yield_t_ha * water_factor * heat_factor * subsidy_yield_factor)
    scen_area = max(0.0, baseline.area_ha * (1.0 + params.irrigated_area_change_pct / 100.0))

    # Stage 5: Production & water volume accounting (identities: Prod = Area * Yield)
    base_prod_mt = baseline.area_ha * baseline.yield_t_ha
    scen_prod_mt = scen_area * scen_yield
    scen_vol_mcm = (scen_gir / 1000.0) * (scen_area * 10_000.0) / 1_000_000.0

    # Stage 9: Seeded Monte Carlo uncertainty propagation (baseline RMSE + parameter spread)
    ky_draws = rng.normal(FAO33_RICE_KY, FAO33_RICE_KY * 0.25, SIMULATION_MC_DRAWS).clip(0.5, 2.0)
    heat_draws = rng.normal(
        HEAT_YIELD_PENALTY_PER_C, HEAT_YIELD_PENALTY_PER_C * 0.25, SIMULATION_MC_DRAWS
    ).clip(0.01, 0.10)
    resid_draws = rng.normal(0.0, BASELINE_YIELD_RMSE_T_HA, SIMULATION_MC_DRAWS)

    w_draws = np.maximum(0.45, 1.0 - ky_draws * rel_et_deficit)
    h_draws = np.maximum(0.55, 1.0 - heat_draws * max(0.0, params.temp_delta_c))
    yield_draws = np.maximum(
        0.5, baseline.yield_t_ha * w_draws * h_draws * subsidy_yield_factor + resid_draws
    )
    prod_draws = scen_area * yield_draws

    eff_draws = rng.normal(params.irrigation_efficiency_target, 0.03, SIMULATION_MC_DRAWS).clip(
        0.40, 0.90
    )
    gir_draws = scen_nir / eff_draws
    vol_draws = (gir_draws / 1000.0) * (scen_area * 10_000.0) / 1_000_000.0

    # Stage 7: Farm economics & public subsidy outlay (user-assumed costs; ECON-02/FIN-01 gap)
    base_price = params.baseline_farm_gate_price_bdt_kg
    scen_price = max(1.0, base_price * (1.0 + params.farm_gate_price_shock_pct / 100.0))
    base_cost_ha = params.baseline_fertilizer_cost_bdt_ha + params.baseline_other_input_cost_bdt_ha
    subsidy_per_ha = params.baseline_fertilizer_cost_bdt_ha * (
        params.fertilizer_subsidy_pct / 100.0
    )
    scen_cost_ha = max(0.0, base_cost_ha - subsidy_per_ha)

    base_margin_ha = baseline.yield_t_ha * 1000.0 * base_price - base_cost_ha
    scen_margin_ha = scen_yield * 1000.0 * scen_price - scen_cost_ha
    margin_draws = yield_draws * 1000.0 * scen_price - scen_cost_ha
    fiscal_subsidy_m_bdt = (subsidy_per_ha * scen_area) / 1_000_000.0

    # Stage 8: National FAOSTAT Rice Food Balance propagation (FOOD-02 / FOOD-03)
    # Convert milled rice delta (t) -> paddy-equivalent (1000 t) to match FAOSTAT FBS units.
    delta_paddy_kt = ((scen_prod_mt - base_prod_mt) / PADDY_TO_MILLED_RATIO) / 1000.0
    scen_fbs_prod_kt = max(0.0, baseline.fbs_production_kt + delta_paddy_kt)
    # Import gap adjusts to maintain baseline domestic supply when production drops/rises.
    scen_fbs_import_kt = max(0.0, baseline.fbs_import_kt - delta_paddy_kt)
    base_denom = max(
        1.0, baseline.fbs_production_kt + baseline.fbs_import_kt - baseline.fbs_export_kt
    )
    scen_denom = max(1.0, scen_fbs_prod_kt + scen_fbs_import_kt - baseline.fbs_export_kt)
    base_ssr_pct = (baseline.fbs_production_kt / base_denom) * 100.0
    scen_ssr_pct = (scen_fbs_prod_kt / scen_denom) * 100.0
    base_idr_pct = (baseline.fbs_import_kt / base_denom) * 100.0
    scen_idr_pct = (scen_fbs_import_kt / scen_denom) * 100.0

    delta_paddy_draws_kt = ((prod_draws - base_prod_mt) / PADDY_TO_MILLED_RATIO) / 1000.0
    import_draws_kt = np.maximum(0.0, baseline.fbs_import_kt - delta_paddy_draws_kt)
    ssr_draws_pct = (
        np.maximum(0.0, baseline.fbs_production_kt + delta_paddy_draws_kt)
        / np.maximum(
            1.0,
            baseline.fbs_production_kt
            + delta_paddy_draws_kt
            + import_draws_kt
            - baseline.fbs_export_kt,
        )
    ) * 100.0

    metrics = [
        _metric_row(
            code="yield_t_ha",
            label=f"{baseline.crop_name} yield",
            unit="t/ha",
            baseline=baseline.yield_t_ha,
            scenario=scen_yield,
            draws=yield_draws,
        ),
        _metric_row(
            code="area_ha",
            label=f"{baseline.crop_name} harvested area",
            unit="ha",
            baseline=baseline.area_ha,
            scenario=scen_area,
        ),
        _metric_row(
            code="production_mt",
            label=f"{baseline.crop_name} milled production",
            unit="t",
            baseline=base_prod_mt,
            scenario=scen_prod_mt,
            draws=prod_draws,
        ),
        _metric_row(
            code="gross_irrigation_mm",
            label="Gross seasonal irrigation depth",
            unit="mm",
            baseline=base_gir,
            scenario=scen_gir,
            draws=gir_draws,
        ),
        _metric_row(
            code="irrigation_volume_mcm",
            label="Gross seasonal irrigation volume",
            unit="10^6 m3",
            baseline=base_vol_mcm,
            scenario=scen_vol_mcm,
            draws=vol_draws,
        ),
        _metric_row(
            code="gross_margin_bdt_ha",
            label="Estimated farm gross margin (user-assumed costs)",
            unit="BDT/ha",
            baseline=base_margin_ha,
            scenario=scen_margin_ha,
            draws=margin_draws,
        ),
        _metric_row(
            code="fiscal_subsidy_outlay_m_bdt",
            label="Hypothetical public fertilizer subsidy outlay",
            unit="10^6 BDT",
            baseline=0.0,
            scenario=fiscal_subsidy_m_bdt,
        ),
        _metric_row(
            code="national_rice_import_need_kt",
            label=f"Implied national rice import need (paddy eq., FBS {baseline.fbs_year})",
            unit="1000 t",
            baseline=baseline.fbs_import_kt,
            scenario=scen_fbs_import_kt,
            draws=import_draws_kt,
        ),
        _metric_row(
            code="national_rice_ssr_pct",
            label="National rice self-sufficiency ratio (SSR)",
            unit="%",
            baseline=base_ssr_pct,
            scenario=scen_ssr_pct,
            draws=ssr_draws_pct,
        ),
        _metric_row(
            code="national_rice_idr_pct",
            label="National rice import dependency ratio (IDR)",
            unit="%",
            baseline=base_idr_pct,
            scenario=scen_idr_pct,
        ),
    ]

    risk_level = (
        "elevated"
        if scen_idr_pct >= 5.0 or (scen_prod_mt < base_prod_mt * 0.92)
        else ("moderate" if scen_idr_pct >= 2.0 or scen_prod_mt < base_prod_mt * 0.97 else "low")
    )

    assumptions = [
        (
            f"Rainfall shock: {params.rainfall_delta_pct:+.1f}%; "
            f"Temperature shift: {params.temp_delta_c:+.1f} C."
        ),
        (
            f"Irrigation efficiency target: {params.irrigation_efficiency_target:.2f} "
            f"(baseline {base_eff:.2f})."
        ),
        f"Harvested area adjustment: {params.irrigated_area_change_pct:+.1f}%.",
        (
            f"Fertilizer subsidy: {params.fertilizer_subsidy_pct:.1f}% of user-assumed "
            f"{params.baseline_fertilizer_cost_bdt_ha:,.0f} BDT/ha."
        ),
        (
            f"Farm-gate price shock: {params.farm_gate_price_shock_pct:+.1f}% on user-assumed "
            f"{base_price:.1f} BDT/kg."
        ),
        (
            f"Biophysical approximations: FAO-33 Ky={FAO33_RICE_KY}, "
            f"ET0={ET0_TEMP_ELASTICITY_PER_C * 100:.1f}%/C, "
            f"heat={HEAT_YIELD_PENALTY_PER_C * 100:.1f}%/C."
        ),
        (
            f"National food balance propagated on FAOSTAT {baseline.fbs_year} Rice & Products "
            f"sheet (milled/paddy={PADDY_TO_MILLED_RATIO})."
        ),
    ]
    limitations = [
        "HYPOTHETICAL SCENARIO - NOT a causal policy estimate (supports_causal_claims=false).",
        (
            "Uses deterministic FAO-33 & agronomic approximations; not calibrated with "
            "DSSAT/APSIM or BWDB aquifer limits."
        ),
        (
            "Farm input costs (ECON-02) and MoF budget baselines (FIN-01) are user assumptions "
            "pending official agency APIs."
        ),
        (
            "Coastal soil salinity (SRDI) and hydraulic flood depth (BWDB) remain excluded "
            "pending agency agreements."
        ),
        "Not scientifically peer-reviewed (SCI-08) or government-certified.",
    ]

    return {
        "model_version_slug": SIMULATION_MODEL_SLUG,
        "seed": seed,
        "mc_draws": SIMULATION_MC_DRAWS,
        "data_nature": "scenario",
        "is_hypothetical": True,
        "supports_causal_claims": False,
        "scope_code": baseline.scope_code,
        "scope_name": baseline.scope_name,
        "crop_code": baseline.crop_code,
        "crop_name": baseline.crop_name,
        "target_period_label": baseline.target_period_label,
        "food_security_risk": risk_level,
        "water_balance_comparison": {
            "baseline_etc_mm": round(base_etc, 2),
            "scenario_etc_mm": round(scen_etc, 2),
            "baseline_effective_precip_mm": round(base_peff, 2),
            "scenario_effective_precip_mm": round(scen_peff, 2),
            "baseline_gross_irrigation_mm": round(base_gir, 2),
            "scenario_gross_irrigation_mm": round(scen_gir, 2),
        },
        "assumptions": assumptions,
        "limitations": limitations,
        "metrics": metrics,
    }
