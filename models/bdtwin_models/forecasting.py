"""Chronologically validated district panel forecasting for Bangladesh Boro rice.

Implements FCST-01 through FCST-05, CROP-07, and SCI-01/SCI-03/SCI-04:
- Strict expanding-window chronological cross-validation (no future leakage).
- Seasonal-naive and Ridge regression baselines compared on identical folds against
  regularized tree-ensemble ML (deterministic seed).
- Empirical residual-bootstrap 80% and 95% prediction intervals widened by sqrt(h)
  for multi-step horizons, with observed empirical coverage diagnostics.
- Complete validated `ModelCard` for every model (`supports_causal_claims=False`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from bdtwin_models.model_card import Metric, ModelCard, OutputNature, SplitStrategy, Variable

SEED = 42
PILOT_DISTRICTS: dict[str, str] = {
    "BD5064": "Naogaon",
    "BD6090": "Sunamganj",
    "BD4087": "Satkhira",
    "BD2003": "Bandarban",
}
BACKTEST_YEARS: tuple[str, ...] = (
    "2019-20",
    "2020-21",
    "2021-22",
    "2022-23",
    "2023-24",
)
FORWARD_YEARS: tuple[str, ...] = ("2024-25", "2025-26", "2026-27")

FEATURE_NAMES: tuple[str, ...] = (
    "lag1_yield_t_ha",
    "lag2_yield_t_ha",
    "expanding_district_mean",
    "crop_year_index",
    "boro_precip_mm",
    "boro_temp_mean_c",
    "boro_heat_max_c",
    "boro_soil_wetness",
    "boro_solar_rad",
    "pre_monsoon_rain_mm",
)

AREA_FEATURE_NAMES: tuple[str, ...] = (
    "lag1_area_ha",
    "lag2_area_ha",
    "expanding_district_mean_area",
    "crop_year_index",
    "boro_precip_mm",
    "boro_soil_wetness",
)


@dataclass(frozen=True)
class SeasonClimate:
    boro_precip_mm: float
    boro_temp_mean_c: float
    boro_heat_max_c: float
    boro_soil_wetness: float
    boro_solar_rad: float
    pre_monsoon_rain_mm: float


def crop_year_start(label: str) -> int:
    return int(label.split("-", maxsplit=1)[0])


def crop_year_dates(label: str) -> tuple[str, str]:
    yr = crop_year_start(label)
    return f"{yr:04d}-07-01", f"{yr + 1:04d}-06-30"


def aggregate_boro_climate(
    climate_rows: list[dict[str, Any]],
) -> tuple[dict[tuple[str, str], SeasonClimate], dict[str, SeasonClimate]]:
    """Aggregate monthly NASA POWER climate into Boro growing-season (Dec-May) features.

    Also computes per-district climatology (historical normal) for future horizons where
    growing-season weather has not yet occurred.
    """
    by_code_ym: dict[tuple[str, int, int], dict[str, Any]] = {}
    codes: set[str] = set()
    years: set[int] = set()
    for r in climate_rows:
        code = str(r["admin_code"])
        yr = int(r["year"])
        mo = int(r["month"])
        by_code_ym[(code, yr, mo)] = r
        codes.add(code)
        years.add(yr)

    by_season: dict[tuple[str, str], SeasonClimate] = {}
    by_code_list: dict[str, list[SeasonClimate]] = {c: [] for c in codes}

    for code in sorted(codes):
        for start_yr in range(min(years), max(years)):
            label = f"{start_yr}-{str(start_yr + 1)[-2:]}"
            months_needed = [
                (start_yr, 12),
                (start_yr + 1, 1),
                (start_yr + 1, 2),
                (start_yr + 1, 3),
                (start_yr + 1, 4),
                (start_yr + 1, 5),
            ]
            recs = [by_code_ym.get((code, y, m)) for y, m in months_needed]
            if any(x is None for x in recs):
                continue
            valid = [x for x in recs if x is not None]
            if any(
                x.get("precip_mm") is None
                or x.get("temp_mean_c") is None
                or x.get("temp_max_c") is None
                or x.get("soil_wetness_root") is None
                or x.get("solar_rad_mj_m2_d") is None
                for x in valid
            ):
                continue
            precip = sum(float(x["precip_mm"]) for x in valid)
            temp_mean = float(np.mean([float(x["temp_mean_c"]) for x in valid]))
            heat_max = max(float(x["temp_max_c"]) for x in valid[3:])  # Mar-May
            soil_wet = float(np.mean([float(x["soil_wetness_root"]) for x in valid]))
            solar = float(np.mean([float(x["solar_rad_mj_m2_d"]) for x in valid]))
            pre_monsoon = sum(float(x["precip_mm"]) for x in valid[4:])  # Apr-May
            sc = SeasonClimate(
                boro_precip_mm=round(precip, 2),
                boro_temp_mean_c=round(temp_mean, 3),
                boro_heat_max_c=round(heat_max, 3),
                boro_soil_wetness=round(soil_wet, 4),
                boro_solar_rad=round(solar, 3),
                pre_monsoon_rain_mm=round(pre_monsoon, 2),
            )
            by_season[(code, label)] = sc
            by_code_list[code].append(sc)

    climatology: dict[str, SeasonClimate] = {}
    for code, items in by_code_list.items():
        if not items:
            continue
        climatology[code] = SeasonClimate(
            boro_precip_mm=round(float(np.mean([i.boro_precip_mm for i in items])), 2),
            boro_temp_mean_c=round(float(np.mean([i.boro_temp_mean_c for i in items])), 3),
            boro_heat_max_c=round(float(np.mean([i.boro_heat_max_c for i in items])), 3),
            boro_soil_wetness=round(float(np.mean([i.boro_soil_wetness for i in items])), 4),
            boro_solar_rad=round(float(np.mean([i.boro_solar_rad for i in items])), 3),
            pre_monsoon_rain_mm=round(float(np.mean([i.pre_monsoon_rain_mm for i in items])), 2),
        )
    return by_season, climatology


def _mae_rmse(actual: np.ndarray, pred: np.ndarray) -> tuple[float, float]:
    diff = actual - pred
    mae = float(np.mean(np.abs(diff)))
    rmse = float(np.sqrt(np.mean(diff**2)))
    return round(mae, 4), round(rmse, 4)


def _residual_quantiles(
    residuals: np.ndarray, *, seed: int, horizon_step: int = 1
) -> tuple[float, float, float, float]:
    """Deterministic residual-bootstrap 80% and 95% error quantiles, scaled by sqrt(h)."""
    rng = np.random.default_rng(seed + horizon_step * 97)
    n = len(residuals)
    if n == 0:
        return 0.0, 0.0, 0.0, 0.0
    draws = rng.choice(residuals, size=2000, replace=True) * float(np.sqrt(horizon_step))
    q025, q10, q90, q975 = np.quantile(draws, [0.025, 0.10, 0.90, 0.975])
    # Ensure monotonicity around 0 so lower_95 <= lower_80 <= pt <= upper_80 <= upper_95.
    lo95 = min(float(q025), float(q10), 0.0)
    lo80 = min(float(q10), 0.0)
    hi80 = max(float(q90), 0.0)
    hi95 = max(float(q975), float(q90), 0.0)
    return lo95, lo80, hi80, hi95


def _build_intervals(
    point: float,
    quantiles: tuple[float, float, float, float],
    *,
    floor: float = 0.0,
) -> tuple[float, float, float, float, float]:
    lo95_d, lo80_d, hi80_d, hi95_d = quantiles
    pt = max(floor, float(point))
    lo80 = max(floor, min(pt, pt + lo80_d))
    lo95 = max(floor, min(lo80, pt + lo95_d))
    hi80 = max(pt, pt + hi80_d)
    hi95 = max(hi80, pt + hi95_d)
    return round(pt, 4), round(lo80, 4), round(hi80, 4), round(lo95, 4), round(hi95, 4)


def _yield_feature_vector(
    *,
    lag1: float,
    lag2: float,
    district_mean: float,
    year_idx: int,
    clim: SeasonClimate,
) -> list[float]:
    return [
        lag1,
        lag2,
        district_mean,
        float(year_idx),
        clim.boro_precip_mm,
        clim.boro_temp_mean_c,
        clim.boro_heat_max_c,
        clim.boro_soil_wetness,
        clim.boro_solar_rad,
        clim.pre_monsoon_rain_mm,
    ]


def _area_feature_vector(
    *,
    lag1: float,
    lag2: float,
    district_mean: float,
    year_idx: int,
    clim: SeasonClimate,
) -> list[float]:
    return [
        lag1,
        lag2,
        district_mean,
        float(year_idx),
        clim.boro_precip_mm,
        clim.boro_soil_wetness,
    ]


def _make_estimator(kind: str, seed: int) -> Pipeline | None:
    if kind == "seasonal-naive":
        return None
    if kind == "ridge":
        return Pipeline([("scaler", StandardScaler()), ("reg", Ridge(alpha=10.0))])
    if kind == "random-forest":
        return Pipeline(
            [
                (
                    "reg",
                    RandomForestRegressor(
                        n_estimators=200,
                        max_depth=6,
                        min_samples_leaf=4,
                        random_state=seed,
                    ),
                )
            ]
        )
    raise ValueError(f"Unknown model kind: {kind}")


def _evaluate_and_forecast_series(
    *,
    kind: str,
    slug: str,
    name: str,
    algorithm_label: str,
    target_variable: str,
    target_unit: str,
    is_baseline: bool,
    series_by_code: dict[str, dict[str, float]],
    sorted_years: list[str],
    season_climate: dict[tuple[str, str], SeasonClimate],
    climatology: dict[str, SeasonClimate],
    dataset_checksums: dict[str, str],
    seed: int,
    use_area_features: bool = False,
) -> dict[str, Any]:
    """Run expanding-window chronological backtest and near-term multi-step forecast."""
    year_to_idx = {yr: i for i, yr in enumerate(sorted_years)}
    codes = sorted(series_by_code.keys())

    # Collect strictly out-of-sample predictions across chronological folds.
    fold_records: list[dict[str, Any]] = []
    fold_metrics: list[dict[str, Any]] = []

    for test_yr in BACKTEST_YEARS:
        if test_yr not in year_to_idx:
            continue
        test_idx = year_to_idx[test_yr]
        train_years = [yr for yr in sorted_years if year_to_idx[yr] < test_idx]
        # Need at least 2 lag years before a training target row.
        if len(train_years) < 3:
            continue

        # Compute district means strictly from training years (< test_yr) to prevent leakage.
        train_dist_means: dict[str, float] = {}
        for code in codes:
            vals = [series_by_code[code][y] for y in train_years if y in series_by_code[code]]
            if vals:
                train_dist_means[code] = float(np.mean(vals))

        x_train: list[list[float]] = []
        y_train: list[float] = []
        for yr in train_years[2:]:
            yi = year_to_idx[yr]
            prev1 = sorted_years[yi - 1]
            prev2 = sorted_years[yi - 2]
            for code in codes:
                s = series_by_code[code]
                if yr not in s or prev1 not in s or prev2 not in s:
                    continue
                clim = season_climate.get((code, yr)) or climatology.get(code)
                if clim is None:
                    continue
                # Expanding mean strictly prior to `yr` within training window.
                prior_vals = [s[py] for py in sorted_years[:yi] if py in s]
                d_mean = float(np.mean(prior_vals))
                vec = (
                    _area_feature_vector(
                        lag1=s[prev1],
                        lag2=s[prev2],
                        district_mean=d_mean,
                        year_idx=yi,
                        clim=clim,
                    )
                    if use_area_features
                    else _yield_feature_vector(
                        lag1=s[prev1],
                        lag2=s[prev2],
                        district_mean=d_mean,
                        year_idx=yi,
                        clim=clim,
                    )
                )
                x_train.append(vec)
                y_train.append(s[yr])

        estimator = _make_estimator(kind, seed)
        if estimator is not None:
            estimator.fit(np.asarray(x_train, dtype=float), np.asarray(y_train, dtype=float))

        # Predict strictly out-of-sample test year.
        prev1 = sorted_years[test_idx - 1]
        prev2 = sorted_years[test_idx - 2]
        f_actuals: list[float] = []
        f_preds: list[float] = []
        for code in codes:
            s = series_by_code[code]
            if test_yr not in s or prev1 not in s or prev2 not in s:
                continue
            clim = season_climate.get((code, test_yr)) or climatology.get(code)
            if clim is None:
                continue
            if estimator is None:
                pred = s[prev1]
            else:
                vec = (
                    _area_feature_vector(
                        lag1=s[prev1],
                        lag2=s[prev2],
                        district_mean=train_dist_means[code],
                        year_idx=test_idx,
                        clim=clim,
                    )
                    if use_area_features
                    else _yield_feature_vector(
                        lag1=s[prev1],
                        lag2=s[prev2],
                        district_mean=train_dist_means[code],
                        year_idx=test_idx,
                        clim=clim,
                    )
                )
                pred = float(estimator.predict(np.asarray([vec], dtype=float))[0])
            actual = s[test_yr]
            f_actuals.append(actual)
            f_preds.append(pred)
            fold_records.append(
                {
                    "admin_code": code,
                    "period_label": test_yr,
                    "actual": actual,
                    "pred": pred,
                    "residual": actual - pred,
                }
            )
        f_mae, f_rmse = _mae_rmse(np.asarray(f_actuals), np.asarray(f_preds))
        fold_metrics.append(
            {
                "test_period": test_yr,
                "train_periods": f"{train_years[0]} to {train_years[-1]}",
                "n_districts": len(f_actuals),
                "mae": f_mae,
                "rmse": f_rmse,
            }
        )

    all_actuals = np.asarray([r["actual"] for r in fold_records], dtype=float)
    all_preds = np.asarray([r["pred"] for r in fold_records], dtype=float)
    all_residuals = np.asarray([r["residual"] for r in fold_records], dtype=float)
    overall_mae, overall_rmse = _mae_rmse(all_actuals, all_preds)
    q_1step = _residual_quantiles(all_residuals, seed=seed, horizon_step=1)

    # Per-pilot-district metrics (CROP-02: Naogaon, Sunamganj, Satkhira, Bandarban).
    pilot_metrics: dict[str, dict[str, Any]] = {}
    for pcode, pname in PILOT_DISTRICTS.items():
        sub = [r for r in fold_records if r["admin_code"] == pcode]
        if not sub:
            continue
        p_mae, p_rmse = _mae_rmse(
            np.asarray([r["actual"] for r in sub], dtype=float),
            np.asarray([r["pred"] for r in sub], dtype=float),
        )
        pilot_metrics[pcode] = {
            "name_en": pname,
            "n_folds": len(sub),
            "mae": p_mae,
            "rmse": p_rmse,
        }

    # Build backtest forecast rows + empirical interval coverage diagnostics.
    forecasts_out: list[dict[str, Any]] = []
    in_80 = 0
    in_95 = 0
    for rec in fold_records:
        pt, lo80, hi80, lo95, hi95 = _build_intervals(rec["pred"], q_1step, floor=0.0)
        act = float(rec["actual"])
        if lo80 <= act <= hi80:
            in_80 += 1
        if lo95 <= act <= hi95:
            in_95 += 1
        p_start, p_end = crop_year_dates(rec["period_label"])
        forecasts_out.append(
            {
                "admin_code": rec["admin_code"],
                "variable_code": target_variable,
                "unit": target_unit,
                "period_label": rec["period_label"],
                "period_start": p_start,
                "period_end": p_end,
                "horizon_type": "near_term_2026_2028",
                "data_nature": "forecast",
                "point_estimate": pt,
                "lower_80": lo80,
                "upper_80": hi80,
                "lower_95": lo95,
                "upper_95": hi95,
                "actual_value": round(act, 4),
                "is_backtest": True,
                "is_pilot_district": rec["admin_code"] in PILOT_DISTRICTS,
            }
        )

    cov_80 = round(in_80 / len(fold_records), 4) if fold_records else 0.0
    cov_95 = round(in_95 / len(fold_records), 4) if fold_records else 0.0

    # Refit on full historical record (2012-13..2023-24) for forward forecasts (2024-25..2026-27).
    x_full: list[list[float]] = []
    y_full: list[float] = []
    for yi in range(2, len(sorted_years)):
        yr = sorted_years[yi]
        prev1 = sorted_years[yi - 1]
        prev2 = sorted_years[yi - 2]
        for code in codes:
            s = series_by_code[code]
            if yr not in s or prev1 not in s or prev2 not in s:
                continue
            clim = season_climate.get((code, yr)) or climatology.get(code)
            if clim is None:
                continue
            prior_vals = [s[py] for py in sorted_years[:yi] if py in s]
            d_mean = float(np.mean(prior_vals))
            vec = (
                _area_feature_vector(
                    lag1=s[prev1], lag2=s[prev2], district_mean=d_mean, year_idx=yi, clim=clim
                )
                if use_area_features
                else _yield_feature_vector(
                    lag1=s[prev1], lag2=s[prev2], district_mean=d_mean, year_idx=yi, clim=clim
                )
            )
            x_full.append(vec)
            y_full.append(s[yr])

    full_estimator = _make_estimator(kind, seed)
    if full_estimator is not None:
        full_estimator.fit(np.asarray(x_full, dtype=float), np.asarray(y_full, dtype=float))

    # Iterative multi-step forecasts: 2024-25 (h=1, observed NASA POWER), 2025-26, 2026-27.
    last_idx = len(sorted_years) - 1
    for code in codes:
        s = dict(series_by_code[code])
        hist_vals = [s[y] for y in sorted_years if y in s]
        running_mean = float(np.mean(hist_vals))
        prev2_val = s[sorted_years[-2]]
        prev1_val = s[sorted_years[-1]]
        for step, fut_yr in enumerate(FORWARD_YEARS, start=1):
            clim = season_climate.get((code, fut_yr)) or climatology.get(code)
            if clim is None:
                continue
            if full_estimator is None:
                pred = prev1_val
            else:
                vec = (
                    _area_feature_vector(
                        lag1=prev1_val,
                        lag2=prev2_val,
                        district_mean=running_mean,
                        year_idx=last_idx + step,
                        clim=clim,
                    )
                    if use_area_features
                    else _yield_feature_vector(
                        lag1=prev1_val,
                        lag2=prev2_val,
                        district_mean=running_mean,
                        year_idx=last_idx + step,
                        clim=clim,
                    )
                )
                pred = float(full_estimator.predict(np.asarray([vec], dtype=float))[0])
            q_h = _residual_quantiles(all_residuals, seed=seed, horizon_step=step)
            pt, lo80, hi80, lo95, hi95 = _build_intervals(pred, q_h, floor=0.0)
            p_start, p_end = crop_year_dates(fut_yr)
            forecasts_out.append(
                {
                    "admin_code": code,
                    "variable_code": target_variable,
                    "unit": target_unit,
                    "period_label": fut_yr,
                    "period_start": p_start,
                    "period_end": p_end,
                    "horizon_type": "near_term_2026_2028",
                    "data_nature": "forecast",
                    "point_estimate": pt,
                    "lower_80": lo80,
                    "upper_80": hi80,
                    "lower_95": lo95,
                    "upper_95": hi95,
                    "actual_value": None,
                    "is_backtest": False,
                    "is_pilot_district": code in PILOT_DISTRICTS,
                }
            )
            prev2_val, prev1_val = prev1_val, pt
            hist_vals.append(pt)
            running_mean = float(np.mean(hist_vals))

    # Build and strictly validate ModelCard (SCI-01, DSS-08).
    brri_slug = "brri-bbs-district-rice-2012-2024"
    nasa_slug = "nasa-power-ag-monthly-2012-2025"
    feature_vars = (
        [
            Variable(name="lag1_area_ha", unit="ha", source_dataset_slug=brri_slug),
            Variable(name="lag2_area_ha", unit="ha", source_dataset_slug=brri_slug),
            Variable(name="expanding_district_mean_area", unit="ha", source_dataset_slug=brri_slug),
            Variable(name="boro_precip_mm", unit="mm", source_dataset_slug=nasa_slug),
            Variable(name="boro_soil_wetness", unit="1", source_dataset_slug=nasa_slug),
        ]
        if use_area_features
        else [
            Variable(name="lag1_yield_t_ha", unit="t/ha", source_dataset_slug=brri_slug),
            Variable(name="lag2_yield_t_ha", unit="t/ha", source_dataset_slug=brri_slug),
            Variable(name="expanding_district_mean", unit="t/ha", source_dataset_slug=brri_slug),
            Variable(name="boro_precip_mm", unit="mm", source_dataset_slug=nasa_slug),
            Variable(name="boro_temp_mean_c", unit="Cel", source_dataset_slug=nasa_slug),
            Variable(name="boro_heat_max_c", unit="Cel", source_dataset_slug=nasa_slug),
            Variable(name="boro_soil_wetness", unit="1", source_dataset_slug=nasa_slug),
            Variable(name="boro_solar_rad", unit="MJ/m2/d", source_dataset_slug=nasa_slug),
            Variable(name="pre_monsoon_rain_mm", unit="mm", source_dataset_slug=nasa_slug),
        ]
    )
    if kind == "seasonal-naive":
        feature_vars = [
            Variable(name="lag1_yield_t_ha", unit="t/ha", source_dataset_slug=brri_slug)
        ]

    eval_window = f"{BACKTEST_YEARS[0]} to {BACKTEST_YEARS[-1]} (5 expanding-origin folds)"
    card_metrics = [
        Metric(name="MAE", value=overall_mae, unit=target_unit, evaluation_period=eval_window),
        Metric(name="RMSE", value=overall_rmse, unit=target_unit, evaluation_period=eval_window),
        Metric(
            name="Empirical_80pct_Coverage",
            value=cov_80,
            unit="1",
            evaluation_period=eval_window,
        ),
        Metric(
            name="Empirical_95pct_Coverage",
            value=cov_95,
            unit="1",
            evaluation_period=eval_window,
        ),
    ]
    for pcode, pm in pilot_metrics.items():
        card_metrics.append(
            Metric(
                name=f"RMSE_{pm['name_en']}_{pcode}",
                value=float(pm["rmse"]),
                unit=target_unit,
                evaluation_period=eval_window,
            )
        )

    card = ModelCard(
        model_id=slug,
        version="1.0.0",
        algorithm=algorithm_label,
        output_nature=OutputNature.FORECAST,
        target=Variable(name=target_variable, unit=target_unit, source_dataset_slug=brri_slug),
        features=feature_vars,
        training_start=date(2012, 7, 1),
        training_end=date(2024, 6, 30),
        split_strategy=SplitStrategy.EXPANDING_WINDOW,
        metrics=card_metrics,
        uncertainty_method=(
            "Empirical out-of-sample residual bootstrap (2,000 draws, deterministic seed) "
            "computing 80% [q10, q90] and 95% [q2.5, q97.5] intervals widened by sqrt(h) "
            "for multi-step horizons h=1..3."
        ),
        limitations=[
            "Trained on 12 crop-years (2012-13 to 2023-24) pooled across 64 districts; "
            "single-district time series are too short for standalone district ML models.",
            "Climate inputs are NASA POWER 0.5-degree satellite/reanalysis estimates sampled "
            "at district centroids, not BMD synoptic station gauges.",
            "Forward horizons 2025-26 and 2026-27 substitute district historical climate normals "
            "because future growing-season weather is unknown (2024-25 uses observed NASA POWER "
            "Dec 2024-May 2025 weather).",
            "Correlational/predictive model only: does not establish causal agronomic effects, "
            "does not include BADC irrigation pump or SRDI salinity observations yet, and is "
            "not scientifically peer-reviewed or government-certified.",
        ],
        supports_causal_claims=False,
        causal_identification_evidence=[],
    )

    return {
        "slug": slug,
        "name": name,
        "algorithm": algorithm_label,
        "crop_code": "rice_boro",
        "target_variable": target_variable,
        "target_unit": target_unit,
        "training_start": "2012-07-01",
        "training_end": "2024-06-30",
        "split_strategy": SplitStrategy.EXPANDING_WINDOW.value,
        "horizon_type": "near_term_2026_2028",
        "seed": seed,
        "is_baseline": is_baseline,
        "beats_baselines": False,  # updated after comparing all models on identical folds
        "dataset_checksums": dataset_checksums,
        "model_card": card.model_dump(mode="json"),
        "backtest_metrics": {
            "evaluation_window": eval_window,
            "n_oos_observations": len(fold_records),
            "overall": {
                "mae": overall_mae,
                "rmse": overall_rmse,
                "empirical_coverage_80": cov_80,
                "empirical_coverage_95": cov_95,
            },
            "by_fold": fold_metrics,
            "by_pilot_district": pilot_metrics,
        },
        "forecasts": forecasts_out,
    }


def run_boro_forecast_suite(panel: dict[str, Any], *, seed: int = SEED) -> dict[str, Any]:
    """Train, backtest, compare, and forecast Boro rice yield (3 models) and area (1 model)."""
    rice_rows: list[dict[str, Any]] = panel["rice"]
    climate_rows: list[dict[str, Any]] = panel["climate"]
    dataset_checksums: dict[str, str] = dict(panel.get("dataset_checksums", {}))

    boro_yield: dict[str, dict[str, float]] = {}
    boro_area: dict[str, dict[str, float]] = {}
    years_set: set[str] = set()

    for r in rice_rows:
        if r.get("crop_code") != "rice_boro":
            continue
        code = str(r["admin_code"])
        yr = str(r["period_label"])
        years_set.add(yr)
        if r.get("yield_t_ha") is not None:
            boro_yield.setdefault(code, {})[yr] = float(r["yield_t_ha"])
        if r.get("area_ha") is not None:
            boro_area.setdefault(code, {})[yr] = float(r["area_ha"])

    sorted_years = sorted(years_set, key=crop_year_start)
    season_climate, climatology = aggregate_boro_climate(climate_rows)

    naive = _evaluate_and_forecast_series(
        kind="seasonal-naive",
        slug="boro-yield-seasonal-naive-v1",
        name="Boro Yield — Seasonal Naive Baseline",
        algorithm_label="Seasonal Naive Persistence (y_hat[t] = y[t-1])",
        target_variable="yield_t_ha",
        target_unit="t/ha",
        is_baseline=True,
        series_by_code=boro_yield,
        sorted_years=sorted_years,
        season_climate=season_climate,
        climatology=climatology,
        dataset_checksums=dataset_checksums,
        seed=seed,
    )
    ridge = _evaluate_and_forecast_series(
        kind="ridge",
        slug="boro-yield-ridge-v1",
        name="Boro Yield — Regularized Ridge Regression",
        algorithm_label="Ridge Regression (alpha=10.0, StandardScaler) on lagged yields & climate",
        target_variable="yield_t_ha",
        target_unit="t/ha",
        is_baseline=True,
        series_by_code=boro_yield,
        sorted_years=sorted_years,
        season_climate=season_climate,
        climatology=climatology,
        dataset_checksums=dataset_checksums,
        seed=seed,
    )
    rf = _evaluate_and_forecast_series(
        kind="random-forest",
        slug="boro-yield-random-forest-v1",
        name="Boro Yield — Panel Random Forest (ML)",
        algorithm_label="RandomForestRegressor (200 trees, max_depth=6, min_samples_leaf=4)",
        target_variable="yield_t_ha",
        target_unit="t/ha",
        is_baseline=False,
        series_by_code=boro_yield,
        sorted_years=sorted_years,
        season_climate=season_climate,
        climatology=climatology,
        dataset_checksums=dataset_checksums,
        seed=seed,
    )

    # Honest baseline comparison (FCST-01 / FCST-02):
    # Ridge vs seasonal-naive, and RF vs both baselines.
    naive_rmse = float(naive["backtest_metrics"]["overall"]["rmse"])
    ridge_rmse = float(ridge["backtest_metrics"]["overall"]["rmse"])
    rf_rmse = float(rf["backtest_metrics"]["overall"]["rmse"])
    ridge["beats_baselines"] = ridge_rmse < naive_rmse
    rf["beats_baselines"] = rf_rmse < min(naive_rmse, ridge_rmse)

    # Seasonal harvested-area model (CROP-07).
    area_naive = _evaluate_and_forecast_series(
        kind="seasonal-naive",
        slug="boro-area-seasonal-naive-v1",
        name="Boro Harvested Area — Seasonal Naive Baseline",
        algorithm_label="Seasonal Naive Persistence (area[t] = area[t-1])",
        target_variable="area_ha",
        target_unit="ha",
        is_baseline=True,
        series_by_code=boro_area,
        sorted_years=sorted_years,
        season_climate=season_climate,
        climatology=climatology,
        dataset_checksums=dataset_checksums,
        seed=seed,
        use_area_features=True,
    )
    area_ridge = _evaluate_and_forecast_series(
        kind="ridge",
        slug="boro-area-ridge-v1",
        name="Boro Harvested Area — Ridge Panel Model (CROP-07)",
        algorithm_label="Ridge Regression (alpha=10.0) on lagged area & pre-season wetness",
        target_variable="area_ha",
        target_unit="ha",
        is_baseline=False,
        series_by_code=boro_area,
        sorted_years=sorted_years,
        season_climate=season_climate,
        climatology=climatology,
        dataset_checksums=dataset_checksums,
        seed=seed,
        use_area_features=True,
    )
    area_ridge["beats_baselines"] = float(
        area_ridge["backtest_metrics"]["overall"]["rmse"]
    ) < float(area_naive["backtest_metrics"]["overall"]["rmse"])

    return {
        "schema_version": "1.0.0",
        "seed": seed,
        "pilot_districts": PILOT_DISTRICTS,
        "models": [naive, ridge, rf, area_naive, area_ridge],
    }
