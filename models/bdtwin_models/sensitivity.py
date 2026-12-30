"""Monte Carlo & ensemble global sensitivity analysis (SIM-09).

Runs a deterministic, seeded Latin-Hypercube ensemble over key climatic, irrigation, and market
policy levers through the 10-stage agricultural simulator, computing:
- Standardized Spearman rank-correlation variance shares (first-order sensitivity proxy)
- One-at-a-time (OAT) tornado bounds per parameter
- Ensemble quantiles (p05, p25, p50, p75, p95) for yield, production, irrigation, and farm margin
"""

from __future__ import annotations

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from bdtwin_models.simulation import (
    BaselineSnapshot,
    ScenarioParameters,
    run_policy_simulation,
)


class ParameterSensitivityOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parameter: str
    label: str
    unit: str
    low_input: float
    high_input: float
    oat_low_production_delta_pct: float
    oat_high_production_delta_pct: float
    oat_swing_pct: float
    spearman_rank_corr: float
    variance_share_pct: float


class EnsembleMetricQuantiles(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric_code: str
    metric_label: str
    unit: str
    baseline: float
    p05: float
    p25: float
    p50: float
    p75: float
    p95: float


class EnsembleSensitivityResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope_code: str
    scope_name: str
    crop_code: str
    n_samples: int = Field(ge=20, le=2000)
    seed: int
    parameters: list[ParameterSensitivityOut]
    quantiles: list[EnsembleMetricQuantiles]
    supports_causal_claims: bool = False
    methodology_note: str


def _rankdata(arr: np.ndarray) -> np.ndarray:
    order = np.argsort(arr, kind="mergesort")
    ranks = np.empty_like(order, dtype=np.float64)
    ranks[order] = np.arange(1, arr.size + 1, dtype=np.float64)
    return ranks


def _spearman(x: np.ndarray, y: np.ndarray) -> float:
    rx = _rankdata(x)
    ry = _rankdata(y)
    rx = rx - rx.mean()
    ry = ry - ry.mean()
    denom = float(np.sqrt(np.sum(rx * rx) * np.sum(ry * ry)))
    if denom <= 1e-12:
        return 0.0
    return float(np.sum(rx * ry) / denom)


def _lhs(rng: np.random.Generator, n: int, dims: int) -> np.ndarray:
    """Deterministic Latin-Hypercube sample in [0, 1]^dims."""
    grid = np.empty((n, dims), dtype=np.float64)
    for d in range(dims):
        perm = rng.permutation(n)
        u = rng.uniform(0.0, 1.0, size=n)
        grid[:, d] = (perm + u) / n
    return grid


def _eval_point(baseline: BaselineSnapshot, params: ScenarioParameters) -> dict[str, float]:
    res = run_policy_simulation(baseline, params, seed=42)
    by_code = {o["metric_code"]: o for o in res["metrics"]}
    return {
        "yield_t_ha": float(by_code["yield_t_ha"]["scenario_value"] or 0.0),
        "production_mt": float(by_code["production_mt"]["scenario_value"] or 0.0),
        "production_delta_pct": float(by_code["production_mt"]["delta_pct"] or 0.0),
        "irrigation_volume_mcm": float(by_code["irrigation_volume_mcm"]["scenario_value"] or 0.0),
        "gross_margin_bdt_ha": float(by_code["gross_margin_bdt_ha"]["scenario_value"] or 0.0),
        "national_rice_ssr_pct": float(by_code["national_rice_ssr_pct"]["scenario_value"] or 0.0),
    }


def run_ensemble_sensitivity(
    baseline: BaselineSnapshot,
    *,
    n_samples: int = 120,
    seed: int = 20261230,
) -> EnsembleSensitivityResult:
    """Run deterministic Latin-Hypercube ensemble + OAT tornado sensitivity analysis."""
    if not (20 <= n_samples <= 2000):
        raise ValueError("n_samples must be between 20 and 2000.")

    rng = np.random.default_rng(seed)
    specs: list[tuple[str, str, str, float, float]] = [
        ("rainfall_delta_pct", "Seasonal rainfall anomaly", "%", -30.0, 30.0),
        ("temp_delta_c", "Growing-season warming", "°C", 0.0, 2.5),
        ("irrigation_efficiency_target", "Irrigation application efficiency", "ratio", 0.48, 0.78),
        ("irrigated_area_change_pct", "Irrigated Boro area change", "%", -10.0, 10.0),
        ("farm_gate_price_shock_pct", "Farm-gate rice price shock", "%", -20.0, 25.0),
    ]

    unit_lhs = _lhs(rng, n_samples, len(specs))
    scaled = np.empty_like(unit_lhs)
    for j, (_k, _lbl, _u, lo, hi) in enumerate(specs):
        scaled[:, j] = lo + unit_lhs[:, j] * (hi - lo)

    base_out = _eval_point(baseline, ScenarioParameters())

    y_prod = np.empty(n_samples, dtype=np.float64)
    y_yield = np.empty(n_samples, dtype=np.float64)
    y_water = np.empty(n_samples, dtype=np.float64)
    y_margin = np.empty(n_samples, dtype=np.float64)
    y_ssr = np.empty(n_samples, dtype=np.float64)

    for i in range(n_samples):
        p = ScenarioParameters(
            rainfall_delta_pct=float(scaled[i, 0]),
            temp_delta_c=float(scaled[i, 1]),
            irrigation_efficiency_target=float(scaled[i, 2]),
            irrigated_area_change_pct=float(scaled[i, 3]),
            farm_gate_price_shock_pct=float(scaled[i, 4]),
        )
        out = _eval_point(baseline, p)
        y_prod[i] = out["production_mt"]
        y_yield[i] = out["yield_t_ha"]
        y_water[i] = out["irrigation_volume_mcm"]
        y_margin[i] = out["gross_margin_bdt_ha"]
        y_ssr[i] = out["national_rice_ssr_pct"]

    raw_rhos: list[float] = []
    oat_results: list[tuple[float, float]] = []
    for j, (key, _lbl, _u, lo, hi) in enumerate(specs):
        target_vec = y_margin if key == "farm_gate_price_shock_pct" else y_prod
        rho = _spearman(scaled[:, j], target_vec)
        raw_rhos.append(rho)

        p_lo = ScenarioParameters(**{key: lo})
        p_hi = ScenarioParameters(**{key: hi})
        lo_out = _eval_point(baseline, p_lo)
        hi_out = _eval_point(baseline, p_hi)
        oat_results.append((lo_out["production_delta_pct"], hi_out["production_delta_pct"]))

    sq_sum = sum(r * r for r in raw_rhos) or 1.0
    param_rows: list[ParameterSensitivityOut] = []
    for j, (key, label, unit, lo, hi) in enumerate(specs):
        rho = raw_rhos[j]
        lo_pct, hi_pct = oat_results[j]
        param_rows.append(
            ParameterSensitivityOut(
                parameter=key,
                label=label,
                unit=unit,
                low_input=lo,
                high_input=hi,
                oat_low_production_delta_pct=round(lo_pct, 2),
                oat_high_production_delta_pct=round(hi_pct, 2),
                oat_swing_pct=round(abs(hi_pct - lo_pct), 2),
                spearman_rank_corr=round(rho, 4),
                variance_share_pct=round(100.0 * (rho * rho) / sq_sum, 1),
            )
        )
    param_rows.sort(key=lambda r: -r.variance_share_pct)

    def _qrow(
        code: str, label: str, unit: str, base_v: float, vec: np.ndarray
    ) -> EnsembleMetricQuantiles:
        qs = np.percentile(vec, [5, 25, 50, 75, 95])
        return EnsembleMetricQuantiles(
            metric_code=code,
            metric_label=label,
            unit=unit,
            baseline=round(base_v, 2),
            p05=round(float(qs[0]), 2),
            p25=round(float(qs[1]), 2),
            p50=round(float(qs[2]), 2),
            p75=round(float(qs[3]), 2),
            p95=round(float(qs[4]), 2),
        )

    quantiles = [
        _qrow("yield_t_ha", "Boro rice yield", "t/ha", base_out["yield_t_ha"], y_yield),
        _qrow("production_mt", "Milled rice production", "t", base_out["production_mt"], y_prod),
        _qrow(
            "irrigation_volume_mcm",
            "Gross seasonal irrigation volume",
            "10^6 m3",
            base_out["irrigation_volume_mcm"],
            y_water,
        ),
        _qrow(
            "gross_margin_bdt_ha",
            "Farm gross margin (user-assumed costs)",
            "BDT/ha",
            base_out["gross_margin_bdt_ha"],
            y_margin,
        ),
        _qrow(
            "national_rice_ssr_pct",
            "National rice self-sufficiency",
            "%",
            base_out["national_rice_ssr_pct"],
            y_ssr,
        ),
    ]

    return EnsembleSensitivityResult(
        scope_code=baseline.scope_code,
        scope_name=baseline.scope_name,
        crop_code=baseline.crop_code,
        n_samples=n_samples,
        seed=seed,
        parameters=param_rows,
        quantiles=quantiles,
        supports_causal_claims=False,
        methodology_note=(
            f"Deterministic {n_samples}-member Latin-Hypercube ensemble (seed={seed}) plus "
            "one-at-a-time tornado bounds over the 10-stage FAO-33 simulator. Rank-correlation "
            "variance shares quantify model sensitivity, not causal real-world elasticities."
        ),
    )
