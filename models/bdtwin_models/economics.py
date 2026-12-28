"""Agricultural economics, investment NPV, and chronological commodity price forecasting.

Implements:
- ECON-03 / ECON-04 / ECON-06: Transparent revenue, cost, gross margin, and sensitivity calculator.
- FIN-02: Multi-year investment NPV, BCR, payback period, and discount-rate sensitivity.
- MKT-03: Chronological expanding-window commodity price forecasting (Seasonal Naive vs
  Seasonal AR-Ridge regression) with residual-bootstrap 80%/95% intervals and validated ModelCard.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from bdtwin_models.model_card import Metric, ModelCard, OutputNature, SplitStrategy, Variable

PRICE_SEED = 42


@dataclass(frozen=True)
class GrossMarginResult:
    revenue_bdt_per_ha: float
    total_cost_bdt_per_ha: float
    gross_margin_bdt_per_ha: float
    unit_cost_bdt_per_kg: float | None
    benefit_cost_ratio: float | None
    sensitivity: dict[str, float]


def compute_gross_margin(
    *,
    yield_t_ha: float,
    price_bdt_per_kg: float,
    input_costs_bdt_per_ha: dict[str, float],
) -> GrossMarginResult:
    """Transparent crop gross margin calculator (ECON-03/04/06). Never invents official costs."""
    revenue = round(yield_t_ha * 1000.0 * price_bdt_per_kg, 2)
    total_cost = round(sum(max(0.0, float(v)) for v in input_costs_bdt_per_ha.values()), 2)
    margin = round(revenue - total_cost, 2)
    unit_cost = round(total_cost / (yield_t_ha * 1000.0), 2) if yield_t_ha > 0 else None
    bcr = round(revenue / total_cost, 3) if total_cost > 0 else None
    return GrossMarginResult(
        revenue_bdt_per_ha=revenue,
        total_cost_bdt_per_ha=total_cost,
        gross_margin_bdt_per_ha=margin,
        unit_cost_bdt_per_kg=unit_cost,
        benefit_cost_ratio=bcr,
        sensitivity={
            "yield_minus_15pct": round(revenue * 0.85 - total_cost, 2),
            "yield_plus_15pct": round(revenue * 1.15 - total_cost, 2),
            "price_minus_15pct": round(revenue * 0.85 - total_cost, 2),
            "price_plus_15pct": round(revenue * 1.15 - total_cost, 2),
            "cost_plus_15pct": round(revenue - total_cost * 1.15, 2),
            "cost_minus_15pct": round(revenue - total_cost * 0.85, 2),
        },
    )


@dataclass(frozen=True)
class NpvResult:
    npv_bdt: float
    pv_benefits_bdt: float
    pv_costs_bdt: float
    benefit_cost_ratio: float | None
    payback_year: int | None
    discount_sensitivity: dict[str, float]


def compute_investment_npv(
    *,
    initial_capex_bdt: float,
    annual_operating_cost_bdt: float,
    annual_benefit_bdt: float,
    horizon_years: int,
    discount_rate: float,
) -> NpvResult:
    """Exact discounted cash-flow NPV = sum((benefit_t - cost_t) / (1 + r)^t) (FIN-02)."""
    if horizon_years < 1:
        raise ValueError("horizon_years must be >= 1")
    if discount_rate <= -1.0:
        raise ValueError("discount_rate must be > -1.0")

    def _eval(rate: float) -> tuple[float, float, float, int | None]:
        pv_b = 0.0
        pv_c = float(initial_capex_bdt)
        cum = -float(initial_capex_bdt)
        payback: int | None = 0 if cum >= 0 else None
        for t in range(1, horizon_years + 1):
            df = (1.0 + rate) ** t
            pv_b += annual_benefit_bdt / df
            pv_c += annual_operating_cost_bdt / df
            cum += (annual_benefit_bdt - annual_operating_cost_bdt) / df
            if payback is None and cum >= 0:
                payback = t
        return round(pv_b - pv_c, 2), round(pv_b, 2), round(pv_c, 2), payback

    npv, pv_b, pv_c, payback = _eval(discount_rate)
    bcr = round(pv_b / pv_c, 3) if pv_c > 0 else None
    sens = {f"{int(r * 100)}pct": _eval(r)[0] for r in (0.04, 0.06, 0.08, 0.10, 0.12)}
    return NpvResult(
        npv_bdt=npv,
        pv_benefits_bdt=pv_b,
        pv_costs_bdt=pv_c,
        benefit_cost_ratio=bcr,
        payback_year=payback,
        discount_sensitivity=sens,
    )


def _price_features(series: list[float], idx: int, month: int) -> list[float]:
    return [
        series[idx - 1],
        series[idx - 2],
        series[idx - 3],
        series[idx - 12],
        math.sin(2.0 * math.pi * month / 12.0),
        math.cos(2.0 * math.pi * month / 12.0),
        float(idx),
    ]


def run_rice_price_forecast_suite(
    monthly_prices: list[dict[str, Any]],
    *,
    dataset_checksums: dict[str, str],
    seed: int = PRICE_SEED,
    horizon_months: int = 12,
    test_months: int = 24,
) -> dict[str, Any]:
    """Chronologically backtest Seasonal Naive vs Seasonal AR-Ridge on national monthly WFP rice.

    Input rows must be sorted chronologically with keys: `period_label` ('YYYY-MM'), `year`,
    `month`, and `value` (BDT/kg, retail). Zero future leakage across expanding-window origins.
    """
    clean = [r for r in monthly_prices if r.get("value") is not None]
    clean.sort(key=lambda r: (int(r["year"]), int(r["month"])))
    if len(clean) < 48:
        raise ValueError(f"Need at least 48 monthly price observations, got {len(clean)}")

    vals = [float(r["value"]) for r in clean]
    months = [int(r["month"]) for r in clean]
    years = [int(r["year"]) for r in clean]
    labels = [str(r["period_label"]) for r in clean]
    n = len(vals)
    start_test = max(24, n - test_months)

    def _run_model(kind: str, slug: str, name: str, algo: str, is_baseline: bool) -> dict[str, Any]:
        oos_actuals: list[float] = []
        oos_preds: list[float] = []
        oos_labels: list[str] = []

        for t in range(start_test, n):
            if kind == "seasonal-naive":
                pred = vals[t - 12]
            else:
                x_tr = [_price_features(vals, i, months[i]) for i in range(12, t)]
                y_tr = [vals[i] for i in range(12, t)]
                pipe = Pipeline([("scaler", StandardScaler()), ("reg", Ridge(alpha=5.0))])
                pipe.fit(np.asarray(x_tr, dtype=float), np.asarray(y_tr, dtype=float))
                pred = float(
                    pipe.predict(np.asarray([_price_features(vals, t, months[t])], dtype=float))[0]
                )
            oos_actuals.append(vals[t])
            oos_preds.append(pred)
            oos_labels.append(labels[t])

        act_arr = np.asarray(oos_actuals, dtype=float)
        pred_arr = np.asarray(oos_preds, dtype=float)
        residuals = act_arr - pred_arr
        mae = round(float(np.mean(np.abs(residuals))), 4)
        rmse = round(float(np.sqrt(np.mean(residuals**2))), 4)

        def _quantiles(step: int) -> tuple[float, float, float, float]:
            rng = np.random.default_rng(seed + step * 53)
            draws = rng.choice(residuals, size=2000, replace=True) * float(np.sqrt(step))
            q025, q10, q90, q975 = np.quantile(draws, [0.025, 0.10, 0.90, 0.975])
            return (
                min(float(q025), float(q10), 0.0),
                min(float(q10), 0.0),
                max(float(q90), 0.0),
                max(float(q975), float(q90), 0.0),
            )

        q1 = _quantiles(1)
        points: list[dict[str, Any]] = []
        in_80 = 0
        in_95 = 0
        for lbl, act, pr in zip(oos_labels, oos_actuals, oos_preds, strict=True):
            pt = max(0.0, round(pr, 2))
            lo80 = max(0.0, round(min(pt, pt + q1[1]), 2))
            lo95 = max(0.0, round(min(lo80, pt + q1[0]), 2))
            hi80 = round(max(pt, pt + q1[2]), 2)
            hi95 = round(max(hi80, pt + q1[3]), 2)
            if lo80 <= act <= hi80:
                in_80 += 1
            if lo95 <= act <= hi95:
                in_95 += 1
            points.append(
                {
                    "period_label": lbl,
                    "point_estimate": pt,
                    "lower_80": lo80,
                    "upper_80": hi80,
                    "lower_95": lo95,
                    "upper_95": hi95,
                    "actual_value": round(act, 2),
                    "is_backtest": True,
                }
            )

        cov80 = round(in_80 / len(oos_actuals), 4)
        cov95 = round(in_95 / len(oos_actuals), 4)

        # Fit full history and roll forward `horizon_months`.
        hist = list(vals)
        cur_yr, cur_mo = years[-1], months[-1]
        full_pipe: Pipeline | None = None
        if kind != "seasonal-naive":
            x_all = [_price_features(vals, i, months[i]) for i in range(12, n)]
            y_all = [vals[i] for i in range(12, n)]
            full_pipe = Pipeline([("scaler", StandardScaler()), ("reg", Ridge(alpha=5.0))])
            full_pipe.fit(np.asarray(x_all, dtype=float), np.asarray(y_all, dtype=float))

        for step in range(1, horizon_months + 1):
            cur_mo += 1
            if cur_mo > 12:
                cur_mo = 1
                cur_yr += 1
            fut_lbl = f"{cur_yr:04d}-{cur_mo:02d}"
            if full_pipe is None:
                pr = hist[-12]
            else:
                vec = _price_features(hist, len(hist), cur_mo)
                pr = float(full_pipe.predict(np.asarray([vec], dtype=float))[0])
            qh = _quantiles(step)
            pt = max(0.0, round(pr, 2))
            lo80 = max(0.0, round(min(pt, pt + qh[1]), 2))
            lo95 = max(0.0, round(min(lo80, pt + qh[0]), 2))
            hi80 = round(max(pt, pt + qh[2]), 2)
            hi95 = round(max(hi80, pt + qh[3]), 2)
            points.append(
                {
                    "period_label": fut_lbl,
                    "point_estimate": pt,
                    "lower_80": lo80,
                    "upper_80": hi80,
                    "lower_95": lo95,
                    "upper_95": hi95,
                    "actual_value": None,
                    "is_backtest": False,
                }
            )
            hist.append(pt)

        wfp_slug = "wfp-food-prices-bgd"
        eval_window = f"{oos_labels[0]} to {oos_labels[-1]} ({len(oos_labels)} expanding origins)"
        card = ModelCard(
            model_id=slug,
            version="1.0.0",
            algorithm=algo,
            output_nature=OutputNature.FORECAST,
            target=Variable(
                name="rice_coarse_retail_bdt_kg", unit="BDT/kg", source_dataset_slug=wfp_slug
            ),
            features=[
                Variable(name="lag_prices_1_2_3_12m", unit="BDT/kg", source_dataset_slug=wfp_slug),
                Variable(name="calendar_month_harmonics", unit="1", source_dataset_slug=wfp_slug),
            ],
            training_start=date(years[0], months[0], 1),
            training_end=date(years[-1], months[-1], 28),
            split_strategy=SplitStrategy.EXPANDING_WINDOW,
            metrics=[
                Metric(name="MAE", value=mae, unit="BDT/kg", evaluation_period=eval_window),
                Metric(name="RMSE", value=rmse, unit="BDT/kg", evaluation_period=eval_window),
                Metric(
                    name="Empirical_80pct_Coverage",
                    value=cov80,
                    unit="1",
                    evaluation_period=eval_window,
                ),
                Metric(
                    name="Empirical_95pct_Coverage",
                    value=cov95,
                    unit="1",
                    evaluation_period=eval_window,
                ),
            ],
            uncertainty_method=(
                "Empirical out-of-sample residual bootstrap (2,000 draws, deterministic seed) "
                "widened by sqrt(h) for h=1..12 months."
            ),
            limitations=[
                "Models WFP/DAM retail market prices (BDT/kg), NOT farm-gate prices.",
                "National monthly mean across reporting markets (Patuakhali BD1078 absent in WFP).",
                "Purely univariate seasonal autoregressive model; does not model import tariffs, "
                "PFDS procurement, fuel shocks, or exchange-rate policy.",
                "Not peer-reviewed or government-certified (supports_causal_claims=false).",
            ],
            supports_causal_claims=False,
            causal_identification_evidence=[],
        )
        return {
            "slug": slug,
            "name": name,
            "algorithm": algo,
            "target_variable": "rice_coarse_retail_bdt_kg",
            "target_unit": "BDT/kg",
            "price_stage": "retail",
            "is_baseline": is_baseline,
            "beats_baselines": False,
            "seed": seed,
            "dataset_checksums": dataset_checksums,
            "model_card": card.model_dump(mode="json"),
            "backtest_metrics": {
                "evaluation_window": eval_window,
                "n_oos_observations": len(oos_actuals),
                "overall": {
                    "mae": mae,
                    "rmse": rmse,
                    "empirical_coverage_80": cov80,
                    "empirical_coverage_95": cov95,
                },
            },
            "forecasts": points,
        }

    naive = _run_model(
        "seasonal-naive",
        "rice-price-seasonal-naive-v1",
        "Coarse Rice Retail Price — Seasonal Naive (12-Month Lag)",
        "Seasonal Naive Persistence (p_hat[t] = p[t-12])",
        is_baseline=True,
    )
    ar_ridge = _run_model(
        "ar-ridge",
        "rice-price-seasonal-ar-ridge-v1",
        "Coarse Rice Retail Price — Seasonal AR-Ridge (MKT-03)",
        "Seasonal Autoregressive Ridge (lags 1,2,3,12 + Fourier harmonics, alpha=5.0)",
        is_baseline=False,
    )
    ar_ridge["beats_baselines"] = float(ar_ridge["backtest_metrics"]["overall"]["rmse"]) < float(
        naive["backtest_metrics"]["overall"]["rmse"]
    )

    return {
        "schema_version": "1.0.0",
        "seed": seed,
        "commodity_code": "rice_coarse",
        "price_stage": "retail",
        "unit": "BDT/kg",
        "models": [naive, ar_ridge],
    }
