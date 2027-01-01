"""Unit tests for Phase 4 & 5 scientific models (FAO-56 water, SPI/SPEI, economics, NPV, MKT-03)."""

from __future__ import annotations

import math

import numpy as np

from bdtwin_models.economics import (
    compute_gross_margin,
    compute_investment_npv,
    run_rice_price_forecast_suite,
)
from bdtwin_models.model_card import ModelCard
from bdtwin_models.water import (
    compute_district_water_and_drought,
    compute_standardized_index_3m,
    fao56_et0_mm_day,
    usda_scs_effective_rain_mm,
)


def test_fao56_et0_and_usda_scs_physical_bounds() -> None:
    # Typical Bangladesh dry-season April conditions (Naogaon, lat ~24.8N)
    et0_apr = fao56_et0_mm_day(
        t_mean_c=29.5,
        t_min_c=23.0,
        t_max_c=36.0,
        rh_mean_pct=62.0,
        solar_rad_mj_m2_d=21.5,
        wind_2m_m_s=2.2,
        latitude_deg=24.8,
        month=4,
        elevation_m=20.0,
    )
    # Typical Bangladesh cool January conditions
    et0_jan = fao56_et0_mm_day(
        t_mean_c=17.5,
        t_min_c=11.5,
        t_max_c=24.0,
        rh_mean_pct=75.0,
        solar_rad_mj_m2_d=14.5,
        wind_2m_m_s=1.4,
        latitude_deg=24.8,
        month=1,
        elevation_m=20.0,
    )
    assert 3.5 <= et0_apr <= 8.0
    assert 1.5 <= et0_jan <= 4.0
    assert et0_apr > et0_jan
    assert usda_scs_effective_rain_mm(0.0) == 0.0
    assert 0.0 < usda_scs_effective_rain_mm(100.0) < 100.0
    assert usda_scs_effective_rain_mm(400.0) == 165.0


def test_30yr_spi3_standardized_properties() -> None:
    rng = np.random.default_rng(7)
    series: list[tuple[int, int, float | None]] = []
    for yr in range(1996, 2026):
        for mo in range(1, 13):
            base = 250.0 if 6 <= mo <= 9 else 25.0
            series.append((yr, mo, max(0.0, float(base + rng.normal(0, base * 0.25)))))
    spi = compute_standardized_index_3m(series)
    valid = [v for v in spi.values() if v is not None]
    assert len(valid) == 30 * 12 - 2
    assert abs(float(np.mean(valid))) < 0.15
    assert 0.75 <= float(np.std(valid)) <= 1.15


def test_gross_margin_and_npv_identities() -> None:
    gm = compute_gross_margin(
        yield_t_ha=4.5,
        price_bdt_per_kg=30.0,
        input_costs_bdt_per_ha={
            "seed": 4000,
            "fertilizer": 18000,
            "irrigation": 22000,
            "labour": 46000,
        },
    )
    assert gm.revenue_bdt_per_ha == 135000.0
    assert gm.total_cost_bdt_per_ha == 90000.0
    assert gm.gross_margin_bdt_per_ha == 45000.0
    assert gm.unit_cost_bdt_per_kg == 20.0
    assert gm.benefit_cost_ratio == 1.5

    npv = compute_investment_npv(
        initial_capex_bdt=1_000_000.0,
        annual_operating_cost_bdt=100_000.0,
        annual_benefit_bdt=400_000.0,
        horizon_years=5,
        discount_rate=0.10,
    )
    # Net 300k/yr for 5 yrs at 10%: PV(net) = 300k * 3.79078677 = 1,137,236.03 -> NPV = +137,236.03
    assert math.isclose(npv.npv_bdt, 137236.03, abs_tol=1.0)
    assert npv.payback_year == 5
    assert npv.discount_sensitivity["4pct"] > npv.discount_sensitivity["12pct"]


def test_price_forecast_suite_has_no_future_leakage_and_validates_model_cards() -> None:
    def _make_series(spike_last: bool = False) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = []
        idx = 0
        for yr in range(2016, 2026):
            for mo in range(1, 13):
                val = 38.0 + idx * 0.14 + 2.2 * math.sin(2.0 * math.pi * mo / 12.0)
                if spike_last and yr == 2025 and mo == 12:
                    val = 250.0
                rows.append(
                    {
                        "period_label": f"{yr:04d}-{mo:02d}",
                        "year": yr,
                        "month": mo,
                        "value": round(val, 2),
                    }
                )
                idx += 1
        return rows

    r1 = run_rice_price_forecast_suite(_make_series(False), dataset_checksums={"wfp": "a" * 64})
    r2 = run_rice_price_forecast_suite(_make_series(True), dataset_checksums={"wfp": "a" * 64})
    assert len(r1["models"]) == 2
    for m1, m2 in zip(r1["models"], r2["models"], strict=True):
        card = ModelCard.model_validate(m1["model_card"])
        assert card.supports_causal_claims is False
        # Perturbing 2025-12 must not change any earlier backtest predictions!
        early1 = [
            (f["period_label"], f["point_estimate"])
            for f in m1["forecasts"]
            if f["is_backtest"] and f["period_label"] != "2025-12"
        ]
        early2 = [
            (f["period_label"], f["point_estimate"])
            for f in m2["forecasts"]
            if f["is_backtest"] and f["period_label"] != "2025-12"
        ]
        assert early1 == early2
        for f in m1["forecasts"]:
            assert (
                f["lower_95"]
                <= f["lower_80"]
                <= f["point_estimate"]
                <= f["upper_80"]
                <= f["upper_95"]
            )


def test_month_without_a_temperature_has_unknown_heat_stress() -> None:
    values = {
        "T2M": 30.0,
        "T2M_MIN": 24.0,
        "RH2M": 70.0,
        "WS2M": 2.0,
        "ALLSKY_SFC_SW_DWN": 20.0,
        "PRECTOTCORR": 5.0,
    }
    months = ["202403", "202404", "202405"]
    params = {name: dict.fromkeys(months, value) for name, value in values.items()}
    params["T2M_MAX"] = {"202403": 30.0, "202404": 38.0, "202405": -999.0}
    monthly, _ = compute_district_water_and_drought(
        admin_code="BD5064",
        latitude_deg=24.8,
        monthly_nasa_params=params,
        harvested_area_by_crop_year={},
    )
    flags = {r["period_label"]: (r["heat_stress_months"], r["max_temp_c"]) for r in monthly}
    assert flags == {"2024-03": (0, 30.0), "2024-04": (1, 38.0), "2024-05": (None, None)}
