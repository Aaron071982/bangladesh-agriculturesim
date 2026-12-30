"""Pure-stdlib deterministic 10-stage policy & climate simulation engine (mirrors bdtwin_models).

Runs inside the API & Redis background worker without requiring NumPy in the API container,
guaranteeing byte-identical reproducibility for any `(baseline, parameters, seed)` (REPRO-01).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

SIMULATION_MODEL_SLUG = "bdtwin-policy-sim-fao33-v1"
SIMULATION_MC_DRAWS = 1000
DEFAULT_SIM_SEED = 20261228

FAO33_RICE_KY = 1.20
ET0_TEMP_ELASTICITY_PER_C = 0.045
HEAT_YIELD_PENALTY_PER_C = 0.040
PADDY_TO_MILLED_RATIO = 0.67
BASELINE_YIELD_RMSE_T_HA = 0.2134


@dataclass(frozen=True)
class SimParameters:
    rainfall_delta_pct: float = 0.0
    temp_delta_c: float = 0.0
    irrigation_efficiency_target: float = 0.60
    irrigated_area_change_pct: float = 0.0
    fertilizer_subsidy_pct: float = 0.0
    farm_gate_price_shock_pct: float = 0.0
    baseline_farm_gate_price_bdt_kg: float = 32.0
    baseline_fertilizer_cost_bdt_ha: float = 18500.0
    baseline_other_input_cost_bdt_ha: float = 84000.0


@dataclass(frozen=True)
class SimBaseline:
    scope_code: str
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
    fbs_year: int
    fbs_production_kt: float
    fbs_import_kt: float
    fbs_export_kt: float
    fbs_domestic_supply_kt: float


def _usda_scs_eff_rain(precip_mm: float) -> float:
    p = max(0.0, precip_mm)
    if p <= 250.0:
        return round(p * (125.0 - 0.2 * p) / 125.0, 2)
    return round(125.0 + 0.1 * p, 2)


def _scaled_effective_precip(
    base_precip_mm: float, base_peff_mm: float, rainfall_delta_pct: float
) -> tuple[float, float]:
    scen_precip = max(0.0, base_precip_mm * (1.0 + rainfall_delta_pct / 100.0))
    if abs(rainfall_delta_pct) < 1e-9:
        return scen_precip, base_peff_mm
    base_scs = 5.0 * _usda_scs_eff_rain(max(0.0, base_precip_mm) / 5.0)
    scen_scs = 5.0 * _usda_scs_eff_rain(scen_precip / 5.0)
    if base_scs > 1e-6 and base_peff_mm > 0.0:
        return scen_precip, min(scen_precip, base_peff_mm * (scen_scs / base_scs))
    return scen_precip, scen_scs


def _quantile(sorted_vals: list[float], q: float) -> float:
    n = len(sorted_vals)
    pos = q * (n - 1)
    lo = int(pos)
    hi = min(n - 1, lo + 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _interval_stats(point: float, draws: list[float]) -> tuple[float, float, float, float]:
    s = sorted(draws)
    q025 = _quantile(s, 0.025)
    q10 = _quantile(s, 0.10)
    q90 = _quantile(s, 0.90)
    q975 = _quantile(s, 0.975)
    lo95 = min(q025, point)
    lo80 = min(max(q10, lo95), point)
    hi80 = max(q90, point)
    hi95 = max(q975, hi80)
    return round(lo80, 4), round(hi80, 4), round(lo95, 4), round(hi95, 4)


def _metric_row(
    *,
    code: str,
    label: str,
    unit: str,
    baseline: float,
    scenario: float,
    draws: list[float] | None = None,
) -> dict[str, Any]:
    delta = round(scenario - baseline, 4)
    delta_pct = round((delta / abs(baseline)) * 100.0, 2) if abs(baseline) > 1e-9 else None
    lo80 = hi80 = lo95 = hi95 = None
    if draws:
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


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _run_mc_draws(
    *,
    rng: random.Random,
    baseline: SimBaseline,
    params: SimParameters,
    rel_et_deficit: float,
    subsidy_yield_factor: float,
    scen_area: float,
    scen_nir: float,
    scen_price: float,
    scen_cost_ha: float,
    base_prod_mt: float,
) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {
        k: [] for k in ("yield", "prod", "gir", "vol", "margin", "import", "ssr")
    }
    for _ in range(SIMULATION_MC_DRAWS):
        ky = _clamp(rng.gauss(FAO33_RICE_KY, FAO33_RICE_KY * 0.25), 0.5, 2.0)
        hp = _clamp(
            rng.gauss(HEAT_YIELD_PENALTY_PER_C, HEAT_YIELD_PENALTY_PER_C * 0.25), 0.01, 0.10
        )
        resid = rng.gauss(0.0, BASELINE_YIELD_RMSE_T_HA)
        wf = max(0.45, 1.0 - ky * rel_et_deficit)
        hf = max(0.55, 1.0 - hp * max(0.0, params.temp_delta_c))
        yd = max(0.5, baseline.yield_t_ha * wf * hf * subsidy_yield_factor + resid)
        pd = scen_area * yd
        eff_d = _clamp(rng.gauss(params.irrigation_efficiency_target, 0.03), 0.40, 0.90)
        gd = scen_nir / eff_d
        vd = (gd / 1000.0) * (scen_area * 10_000.0) / 1_000_000.0
        md = yd * 1000.0 * scen_price - scen_cost_ha
        dp_kt = ((pd - base_prod_mt) / PADDY_TO_MILLED_RATIO) / 1000.0
        imp_d = max(0.0, baseline.fbs_import_kt - dp_kt)
        prod_d_kt = max(0.0, baseline.fbs_production_kt + dp_kt)
        den_d = max(1.0, prod_d_kt + imp_d - baseline.fbs_export_kt)

        out["yield"].append(yd)
        out["prod"].append(pd)
        out["gir"].append(gd)
        out["vol"].append(vd)
        out["margin"].append(md)
        out["import"].append(imp_d)
        out["ssr"].append((prod_d_kt / den_d) * 100.0)
    return out


def execute_simulation(
    baseline: SimBaseline,
    params: SimParameters,
    *,
    seed: int = DEFAULT_SIM_SEED,
) -> dict[str, Any]:
    """Run deterministic 10-stage simulation pipeline returning metrics, intervals, and caveats."""
    rng = random.Random(seed)  # noqa: S311 - deterministic scientific PRNG, not cryptographic

    base_etc = max(100.0, baseline.etc_mm)
    base_peff = max(0.0, baseline.effective_precip_mm)
    base_nir = max(0.0, base_etc - base_peff)
    base_eff = max(0.3, baseline.irrigation_efficiency)
    base_gir = base_nir / base_eff
    base_vol_mcm = (base_gir / 1000.0) * (baseline.area_ha * 10_000.0) / 1_000_000.0

    _scen_precip, scen_peff = _scaled_effective_precip(
        baseline.precip_mm, base_peff, params.rainfall_delta_pct
    )
    scen_etc = base_etc * (1.0 + ET0_TEMP_ELASTICITY_PER_C * params.temp_delta_c)
    scen_nir = max(0.0, scen_etc - scen_peff)
    scen_gir = scen_nir / params.irrigation_efficiency_target

    irr_buffer = 0.75 if baseline.crop_code == "rice_boro" else 0.25
    unmet_water_mm = max(0.0, (scen_nir - base_nir) * (1.0 - irr_buffer))
    rel_et_deficit = min(0.5, unmet_water_mm / max(1.0, scen_etc))

    water_factor = max(0.45, 1.0 - FAO33_RICE_KY * rel_et_deficit)
    heat_factor = max(0.55, 1.0 - HEAT_YIELD_PENALTY_PER_C * max(0.0, params.temp_delta_c))
    subsidy_yield_factor = 1.0 + min(0.06, 0.0012 * params.fertilizer_subsidy_pct)

    scen_yield = max(0.5, baseline.yield_t_ha * water_factor * heat_factor * subsidy_yield_factor)
    scen_area = max(0.0, baseline.area_ha * (1.0 + params.irrigated_area_change_pct / 100.0))

    base_prod_mt = baseline.area_ha * baseline.yield_t_ha
    scen_prod_mt = scen_area * scen_yield
    scen_vol_mcm = (scen_gir / 1000.0) * (scen_area * 10_000.0) / 1_000_000.0

    base_price = params.baseline_farm_gate_price_bdt_kg
    scen_price = max(1.0, base_price * (1.0 + params.farm_gate_price_shock_pct / 100.0))
    base_cost_ha = params.baseline_fertilizer_cost_bdt_ha + params.baseline_other_input_cost_bdt_ha
    subsidy_per_ha = params.baseline_fertilizer_cost_bdt_ha * (
        params.fertilizer_subsidy_pct / 100.0
    )
    scen_cost_ha = max(0.0, base_cost_ha - subsidy_per_ha)

    base_margin_ha = baseline.yield_t_ha * 1000.0 * base_price - base_cost_ha
    scen_margin_ha = scen_yield * 1000.0 * scen_price - scen_cost_ha
    fiscal_subsidy_m_bdt = (subsidy_per_ha * scen_area) / 1_000_000.0

    delta_paddy_kt = ((scen_prod_mt - base_prod_mt) / PADDY_TO_MILLED_RATIO) / 1000.0
    scen_fbs_prod_kt = max(0.0, baseline.fbs_production_kt + delta_paddy_kt)
    scen_fbs_import_kt = max(0.0, baseline.fbs_import_kt - delta_paddy_kt)
    base_denom = max(
        1.0, baseline.fbs_production_kt + baseline.fbs_import_kt - baseline.fbs_export_kt
    )
    scen_denom = max(1.0, scen_fbs_prod_kt + scen_fbs_import_kt - baseline.fbs_export_kt)
    base_ssr_pct = (baseline.fbs_production_kt / base_denom) * 100.0
    scen_ssr_pct = (scen_fbs_prod_kt / scen_denom) * 100.0
    base_idr_pct = (baseline.fbs_import_kt / base_denom) * 100.0
    scen_idr_pct = (scen_fbs_import_kt / scen_denom) * 100.0

    mc = _run_mc_draws(
        rng=rng,
        baseline=baseline,
        params=params,
        rel_et_deficit=rel_et_deficit,
        subsidy_yield_factor=subsidy_yield_factor,
        scen_area=scen_area,
        scen_nir=scen_nir,
        scen_price=scen_price,
        scen_cost_ha=scen_cost_ha,
        base_prod_mt=base_prod_mt,
    )

    metrics = [
        _metric_row(
            code="yield_t_ha",
            label=f"{baseline.crop_name} yield",
            unit="t/ha",
            baseline=baseline.yield_t_ha,
            scenario=scen_yield,
            draws=mc["yield"],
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
            draws=mc["prod"],
        ),
        _metric_row(
            code="gross_irrigation_mm",
            label="Gross seasonal irrigation depth",
            unit="mm",
            baseline=base_gir,
            scenario=scen_gir,
            draws=mc["gir"],
        ),
        _metric_row(
            code="irrigation_volume_mcm",
            label="Gross seasonal irrigation volume",
            unit="10^6 m3",
            baseline=base_vol_mcm,
            scenario=scen_vol_mcm,
            draws=mc["vol"],
        ),
        _metric_row(
            code="gross_margin_bdt_ha",
            label="Estimated farm gross margin (user-assumed costs)",
            unit="BDT/ha",
            baseline=base_margin_ha,
            scenario=scen_margin_ha,
            draws=mc["margin"],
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
            draws=mc["import"],
        ),
        _metric_row(
            code="national_rice_ssr_pct",
            label="National rice self-sufficiency ratio (SSR)",
            unit="%",
            baseline=base_ssr_pct,
            scenario=scen_ssr_pct,
            draws=mc["ssr"],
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
