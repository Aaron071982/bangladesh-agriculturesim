"""Pure-stdlib deterministic 10-stage policy & climate simulation engine (mirrors bdtwin_models).

Runs inside the API & Redis background worker without requiring NumPy in the API container,
guaranteeing byte-identical reproducibility for any `(baseline, parameters, seed)` (REPRO-01).
"""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

SIMULATION_MODEL_SLUG = "bdtwin-policy-sim-fao33-v1"
SIMULATION_MC_DRAWS = 1000
DEFAULT_SIM_SEED = 20261228

FAO33_RICE_KY = 1.20
ET0_TEMP_ELASTICITY_PER_C = 0.045
HEAT_YIELD_PENALTY_PER_C = 0.040
PADDY_TO_MILLED_RATIO = 0.67
BASELINE_YIELD_RMSE_T_HA = 0.2134
M3_PER_MCM_MM_HA = 1e5  # million m3 over 1 ha, as a depth in mm
CORRELATED_ERRORS_NOTE = (
    "The national interval adds the districts draw by draw, so district errors are treated as "
    "fully correlated. This makes the interval wide rather than narrow."
)
UNIFORM_COEFFICIENTS_NOTE = (
    "The current engine uses mostly uniform national coefficients (heat, subsidy, area, price), "
    "so differences between districts mainly reflect baseline production and water balance."
)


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
    # No percentage of a baseline that is shown as zero.
    delta_pct = round((delta / abs(baseline)) * 100.0, 2) if round(baseline, 4) != 0 else None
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


# code, label, unit, name of its Monte Carlo draws (None: no interval is modelled)
METRIC_SPECS: tuple[tuple[str, str, str, str | None], ...] = (
    ("yield_t_ha", "{crop} yield", "t/ha", "yield"),
    ("area_ha", "{crop} harvested area", "ha", None),
    ("production_mt", "{crop} milled production", "t", "prod"),
    ("gross_irrigation_mm", "Gross seasonal irrigation depth", "mm", "gir"),
    ("irrigation_volume_mcm", "Gross seasonal irrigation volume", "10^6 m3", "vol"),
    (
        "gross_margin_bdt_ha",
        "Estimated farm gross margin (user-assumed costs)",
        "BDT/ha",
        "margin",
    ),
    (
        "fiscal_subsidy_outlay_m_bdt",
        "Hypothetical public fertilizer subsidy outlay",
        "10^6 BDT",
        None,
    ),
    (
        "national_rice_import_need_kt",
        "Implied national rice import need (paddy eq., FBS {year})",
        "1000 t",
        "import",
    ),
    ("national_rice_ssr_pct", "National rice self-sufficiency ratio (SSR)", "%", "ssr"),
    ("national_rice_idr_pct", "National rice import dependency ratio (IDR)", "%", None),
)

LIMITATIONS = (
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
)


def _metric_rows(
    baseline: SimBaseline,
    base: dict[str, float],
    scenario: dict[str, float],
    draws: dict[str, list[float]],
) -> list[dict[str, Any]]:
    return [
        _metric_row(
            code=code,
            label=label.format(crop=baseline.crop_name, year=baseline.fbs_year),
            unit=unit,
            baseline=base[code],
            scenario=scenario[code],
            draws=draws[key] if key else None,
        )
        for code, label, unit, key in METRIC_SPECS
    ]


def _risk_level(scen_idr_pct: float, scen_prod_mt: float, base_prod_mt: float) -> str:
    if scen_idr_pct >= 5.0 or scen_prod_mt < base_prod_mt * 0.92:
        return "elevated"
    if scen_idr_pct >= 2.0 or scen_prod_mt < base_prod_mt * 0.97:
        return "moderate"
    return "low"


def _assumptions(baseline: SimBaseline, params: SimParameters) -> list[str]:
    return [
        (
            f"Rainfall shock: {params.rainfall_delta_pct:+.1f}%; "
            f"Temperature shift: {params.temp_delta_c:+.1f} C."
        ),
        (
            f"Irrigation efficiency target: {params.irrigation_efficiency_target:.2f} "
            f"(baseline {max(0.3, baseline.irrigation_efficiency):.2f})."
        ),
        f"Harvested area adjustment: {params.irrigated_area_change_pct:+.1f}%.",
        (
            f"Fertilizer subsidy: {params.fertilizer_subsidy_pct:.1f}% of user-assumed "
            f"{params.baseline_fertilizer_cost_bdt_ha:,.0f} BDT/ha."
        ),
        (
            f"Farm-gate price shock: {params.farm_gate_price_shock_pct:+.1f}% on user-assumed "
            f"{params.baseline_farm_gate_price_bdt_kg:.1f} BDT/kg."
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


def _rice_balance(baseline: SimBaseline, delta_paddy_kt: float) -> tuple[float, float, float]:
    """Import need (kt), self-sufficiency (%) and import dependency (%) after a change in crop."""
    production = max(0.0, baseline.fbs_production_kt + delta_paddy_kt)
    imports = max(0.0, baseline.fbs_import_kt - delta_paddy_kt)
    supply = max(1.0, production + imports - baseline.fbs_export_kt)
    return imports, (production / supply) * 100.0, (imports / supply) * 100.0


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
        imp_d, ssr_d, _idr_d = _rice_balance(baseline, dp_kt)

        out["yield"].append(yd)
        out["prod"].append(pd)
        out["gir"].append(gd)
        out["vol"].append(vd)
        out["margin"].append(md)
        out["import"].append(imp_d)
        out["ssr"].append(ssr_d)
    return out


def execute_simulation(
    baseline: SimBaseline,
    params: SimParameters,
    *,
    seed: int = DEFAULT_SIM_SEED,
    include_draws: bool = False,
) -> dict[str, Any]:
    """Run deterministic 10-stage simulation pipeline returning metrics, intervals, and caveats.

    `include_draws` adds the raw Monte Carlo draws, for adding districts up draw by draw.
    """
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
    _base_import_kt, base_ssr_pct, base_idr_pct = _rice_balance(baseline, 0.0)
    scen_fbs_import_kt, scen_ssr_pct, scen_idr_pct = _rice_balance(baseline, delta_paddy_kt)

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

    base_values = {
        "yield_t_ha": baseline.yield_t_ha,
        "area_ha": baseline.area_ha,
        "production_mt": base_prod_mt,
        "gross_irrigation_mm": base_gir,
        "irrigation_volume_mcm": base_vol_mcm,
        "gross_margin_bdt_ha": base_margin_ha,
        "fiscal_subsidy_outlay_m_bdt": 0.0,
        "national_rice_import_need_kt": baseline.fbs_import_kt,
        "national_rice_ssr_pct": base_ssr_pct,
        "national_rice_idr_pct": base_idr_pct,
    }
    scen_values = {
        "yield_t_ha": scen_yield,
        "area_ha": scen_area,
        "production_mt": scen_prod_mt,
        "gross_irrigation_mm": scen_gir,
        "irrigation_volume_mcm": scen_vol_mcm,
        "gross_margin_bdt_ha": scen_margin_ha,
        "fiscal_subsidy_outlay_m_bdt": fiscal_subsidy_m_bdt,
        "national_rice_import_need_kt": scen_fbs_import_kt,
        "national_rice_ssr_pct": scen_ssr_pct,
        "national_rice_idr_pct": scen_idr_pct,
    }
    metrics = _metric_rows(baseline, base_values, scen_values, mc)

    out: dict[str, Any] = {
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
        "food_security_risk": _risk_level(scen_idr_pct, scen_prod_mt, base_prod_mt),
        "water_balance_comparison": {
            "baseline_etc_mm": round(base_etc, 2),
            "scenario_etc_mm": round(scen_etc, 2),
            "baseline_effective_precip_mm": round(base_peff, 2),
            "scenario_effective_precip_mm": round(scen_peff, 2),
            "baseline_gross_irrigation_mm": round(base_gir, 2),
            "scenario_gross_irrigation_mm": round(scen_gir, 2),
        },
        "assumptions": _assumptions(baseline, params),
        "limitations": list(LIMITATIONS),
        "metrics": metrics,
    }
    if include_draws:
        out["draws"] = mc
    return out


def _weighted(total: float, weight: float) -> float:
    return total / weight if weight > 0 else 0.0


def aggregate_districts(
    districts: Iterable[tuple[SimBaseline, dict[str, Any]]], params: SimParameters
) -> dict[str, Any]:
    """National result from district results that carry their draws.

    Area, production, water volume and subsidy are summed. Yield, irrigation depth and margin
    follow from those sums. The food balance is worked out once from the summed production.
    Draw i of the country is the sum of draw i of every district.
    """
    base: dict[str, float] = defaultdict(float)
    scen: dict[str, float] = defaultdict(float)
    draws = {key: [0.0] * SIMULATION_MC_DRAWS for key in ("prod", "vol", "margin")}
    first: SimBaseline | None = None
    for baseline, result in districts:
        first = first or baseline
        rows = {m["metric_code"]: m for m in result["metrics"]}
        water = result["water_balance_comparison"]
        for totals, side in ((base, "baseline"), (scen, "scenario")):
            values = {code: row[f"{side}_value"] for code, row in rows.items()}
            area = values["area_ha"]
            totals["area"] += area
            totals["prod"] += values["production_mt"]
            totals["vol"] += values["irrigation_volume_mcm"]
            totals["subsidy"] += values["fiscal_subsidy_outlay_m_bdt"]
            totals["margin"] += values["gross_margin_bdt_ha"] * area
            totals["etc"] += water[f"{side}_etc_mm"] * area
            totals["peff"] += water[f"{side}_effective_precip_mm"] * area
        base["efficiency"] += baseline.irrigation_efficiency * baseline.area_ha
        scen_area = rows["area_ha"]["scenario_value"]
        for key, weight in (("prod", 1.0), ("vol", 1.0), ("margin", scen_area)):
            summed = draws[key]
            for i, value in enumerate(result["draws"][key]):
                summed[i] += value * weight
    if first is None:
        raise ValueError("no district results to add up")

    def side_values(totals: dict[str, float], delta_kt: float) -> dict[str, float]:
        need, ssr, idr = _rice_balance(first, delta_kt)
        return {
            "yield_t_ha": _weighted(totals["prod"], totals["area"]),
            "area_ha": totals["area"],
            "production_mt": totals["prod"],
            "gross_irrigation_mm": _weighted(totals["vol"] * M3_PER_MCM_MM_HA, totals["area"]),
            "irrigation_volume_mcm": totals["vol"],
            "gross_margin_bdt_ha": _weighted(totals["margin"], totals["area"]),
            "fiscal_subsidy_outlay_m_bdt": totals["subsidy"],
            "national_rice_import_need_kt": need,
            "national_rice_ssr_pct": ssr,
            "national_rice_idr_pct": idr,
        }

    def paddy_kt(production_mt: float) -> float:
        return ((production_mt - base["prod"]) / PADDY_TO_MILLED_RATIO) / 1000.0

    base_values, scen_values = side_values(base, 0.0), side_values(scen, paddy_kt(scen["prod"]))
    balances = [_rice_balance(first, paddy_kt(p)) for p in draws["prod"]]
    national = replace(
        first,
        scope_code="NATIONAL",
        scope_name="National (all 64 districts)",
        area_ha=base["area"],
        yield_t_ha=base_values["yield_t_ha"],
        irrigation_efficiency=_weighted(base["efficiency"], base["area"]),
    )
    metrics = _metric_rows(
        national,
        base_values,
        scen_values,
        {
            "yield": [_weighted(p, scen["area"]) for p in draws["prod"]],
            "prod": draws["prod"],
            "gir": [_weighted(v * M3_PER_MCM_MM_HA, scen["area"]) for v in draws["vol"]],
            "vol": draws["vol"],
            "margin": [_weighted(m, scen["area"]) for m in draws["margin"]],
            "import": [b[0] for b in balances],
            "ssr": [b[1] for b in balances],
        },
    )
    return {
        "metrics": metrics,
        "food_security_risk": _risk_level(
            scen_values["national_rice_idr_pct"], scen["prod"], base["prod"]
        ),
        "water_balance_comparison": {
            "baseline_etc_mm": round(_weighted(base["etc"], base["area"]), 2),
            "scenario_etc_mm": round(_weighted(scen["etc"], scen["area"]), 2),
            "baseline_effective_precip_mm": round(_weighted(base["peff"], base["area"]), 2),
            "scenario_effective_precip_mm": round(_weighted(scen["peff"], scen["area"]), 2),
            "baseline_gross_irrigation_mm": round(base_values["gross_irrigation_mm"], 2),
            "scenario_gross_irrigation_mm": round(scen_values["gross_irrigation_mm"], 2),
        },
        "assumptions": [*_assumptions(national, params), CORRELATED_ERRORS_NOTE],
        "limitations": list(LIMITATIONS),
    }
