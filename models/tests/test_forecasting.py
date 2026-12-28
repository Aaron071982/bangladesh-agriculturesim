"""Tests for chronological Boro rice forecasting (FCST-01..05, CROP-07, SCI-01..04)."""

from __future__ import annotations

from typing import Any

from bdtwin_models.forecasting import PILOT_DISTRICTS, run_boro_forecast_suite
from bdtwin_models.model_card import ModelCard


def _synthetic_panel() -> dict[str, Any]:
    """Deterministic multi-district panel with 12 crop-years for unit testing."""
    years = [f"{y}-{str(y + 1)[-2:]}" for y in range(2012, 2024)]
    codes = [*sorted(PILOT_DISTRICTS.keys()), "BD3026", "BD5010", "BD1006", "BD2015"]
    rice: list[dict[str, Any]] = []
    climate: list[dict[str, Any]] = []
    for ci, code in enumerate(codes):
        base_yield = 3.5 + ci * 0.12
        base_area = 40000.0 + ci * 15000.0
        for yi, yr in enumerate(years):
            rice.append(
                {
                    "admin_code": code,
                    "district_en": PILOT_DISTRICTS.get(code, code),
                    "crop_code": "rice_boro",
                    "period_label": yr,
                    "area_ha": round(base_area + yi * 350.0, 2),
                    "yield_t_ha": round(base_yield + yi * 0.05 + ((yi + ci) % 3) * 0.04, 3),
                    "production_mt": round((base_area + yi * 350.0) * (base_yield + yi * 0.05), 2),
                    "quality_flag": "ok",
                    "is_pilot_district": code in PILOT_DISTRICTS,
                }
            )
        for cal_yr in range(2012, 2026):
            for mo in range(1, 13):
                climate.append(
                    {
                        "admin_code": code,
                        "period_label": f"{cal_yr:04d}-{mo:02d}",
                        "year": cal_yr,
                        "month": mo,
                        "precip_mm": 25.0 + (mo * 8.0) + (ci * 2.0),
                        "temp_mean_c": 21.0 + (mo % 6) * 1.5,
                        "temp_min_c": 16.0 + (mo % 6) * 1.2,
                        "temp_max_c": 27.0 + (mo % 6) * 1.8,
                        "rh_mean_pct": 72.0,
                        "soil_wetness_root": 0.45 + (mo % 4) * 0.05,
                        "solar_rad_mj_m2_d": 17.5 + (mo % 5) * 0.6,
                    }
                )
    return {
        "dataset_checksums": {"test-rice": "a" * 64, "test-climate": "b" * 64},
        "rice": rice,
        "climate": climate,
    }


def test_forecast_suite_is_deterministic_and_validates_model_cards() -> None:
    panel = _synthetic_panel()
    r1 = run_boro_forecast_suite(panel, seed=42)
    r2 = run_boro_forecast_suite(panel, seed=42)
    assert r1 == r2
    assert len(r1["models"]) == 5

    for model in r1["models"]:
        card = ModelCard.model_validate(model["model_card"])
        assert card.supports_causal_claims is False
        assert len(card.limitations) >= 2
        assert model["backtest_metrics"]["n_oos_observations"] == 8 * 5
        assert set(model["backtest_metrics"]["by_pilot_district"].keys()) == set(
            PILOT_DISTRICTS.keys()
        )
        for f in model["forecasts"]:
            assert f["lower_95"] <= f["lower_80"] <= f["point_estimate"]
            assert f["point_estimate"] <= f["upper_80"] <= f["upper_95"]
            assert f["lower_95"] >= 0.0


def test_no_future_leakage_in_expanding_window_folds() -> None:
    """Perturbing the final year (2023-24) must NOT change predictions for 2019-20..2022-23."""
    p1 = _synthetic_panel()
    p2 = _synthetic_panel()
    for row in p2["rice"]:
        if row["period_label"] == "2023-24":
            row["yield_t_ha"] = 9.999
            row["area_ha"] = 999999.0

    r1 = run_boro_forecast_suite(p1, seed=42)
    r2 = run_boro_forecast_suite(p2, seed=42)
    for m1, m2 in zip(r1["models"], r2["models"], strict=True):
        earlier1 = [
            (f["admin_code"], f["period_label"], f["point_estimate"])
            for f in m1["forecasts"]
            if f["is_backtest"] and f["period_label"] != "2023-24"
        ]
        earlier2 = [
            (f["admin_code"], f["period_label"], f["point_estimate"])
            for f in m2["forecasts"]
            if f["is_backtest"] and f["period_label"] != "2023-24"
        ]
        assert earlier1 == earlier2, f"Future leakage detected in {m1['slug']}!"
