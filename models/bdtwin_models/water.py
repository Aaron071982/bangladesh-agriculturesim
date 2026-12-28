"""FAO-56 Penman-Monteith ET0, crop water requirement (ETc), irrigation demand, and 30-yr SPI/SPEI.

Implements WATER-01, WATER-02, WATER-03, ENV-03, and ENV-04 using pure scientific functions:
- FAO Irrigation and Drainage Paper 56 (Allen et al., 1998) monthly Penman-Monteith ET0.
- Published FAO-56 Table 12 single crop coefficients (Kc) for Boro, Aman, and Aus rice.
- USDA SCS effective monthly precipitation and gross irrigation demand (documented efficiency).
- 30-year (1996-2025) calendar-month-conditioned SPI-3 and SPEI-3 drought indices.
- Agronomic rice heat-stress indicator (T_max > 35.0 C flowering sterility threshold).
"""

from __future__ import annotations

import calendar
import math
from typing import Any

import numpy as np
from scipy.stats import norm  # type: ignore[import-untyped]

# Published FAO-56 single crop coefficients (Kc) across rice growth stages (Allen et al., 1998).
RICE_KC_BY_SEASON: dict[str, tuple[tuple[int, float], ...]] = {
    # Boro: Dec (year y) -> May (year y+1)
    "rice_boro": ((12, 1.05), (1, 1.10), (2, 1.20), (3, 1.20), (4, 1.10), (5, 0.90)),
    # Aman: Jul -> Nov (year y)
    "rice_aman": ((7, 1.05), (8, 1.15), (9, 1.20), (10, 1.10), (11, 0.90)),
    # Aus: Apr -> Aug (year y)
    "rice_aus": ((4, 1.05), (5, 1.15), (6, 1.20), (7, 1.10), (8, 0.90)),
}

DEFAULT_IRRIGATION_EFFICIENCY = 0.60
HEAT_STRESS_THRESHOLD_C = 35.0
CHT_HILL_DISTRICTS: frozenset[str] = frozenset({"BD2003", "BD2046", "BD2084"})


def fao56_et0_mm_day(
    *,
    t_mean_c: float,
    t_min_c: float,
    t_max_c: float,
    rh_mean_pct: float,
    solar_rad_mj_m2_d: float,
    wind_2m_m_s: float,
    latitude_deg: float,
    month: int,
    elevation_m: float = 12.0,
) -> float:
    """FAO-56 Penman-Monteith reference evapotranspiration ET0 (mm/day)."""
    # Mid-month day of year (FAO-56 Eq. 24-27)
    mid_doy = round(30.4 * month - 15)
    lat_rad = math.radians(latitude_deg)
    dr = 1.0 + 0.033 * math.cos(2.0 * math.pi * mid_doy / 365.0)
    delta_sun = 0.409 * math.sin(2.0 * math.pi * mid_doy / 365.0 - 1.39)
    ws = math.acos(max(-1.0, min(1.0, -math.tan(lat_rad) * math.tan(delta_sun))))

    # Extraterrestrial radiation Ra (MJ m-2 day-1), FAO-56 Eq. 21
    gsc = 0.0820
    ra = (
        (24.0 * 60.0 / math.pi)
        * gsc
        * dr
        * (
            ws * math.sin(lat_rad) * math.sin(delta_sun)
            + math.cos(lat_rad) * math.cos(delta_sun) * math.sin(ws)
        )
    )
    rso = max(0.1, (0.75 + 2e-5 * elevation_m) * ra)

    # Atmospheric pressure P (kPa) & psychrometric constant gamma (kPa/C), FAO-56 Eq. 7-8
    p_kpa = 101.3 * ((293.0 - 0.0065 * elevation_m) / 293.0) ** 5.26
    gamma = 0.000665 * p_kpa

    # Saturation vapour pressure es & actual vapour pressure ea (kPa), FAO-56 Eq. 11-12, 19
    e_tmax = 0.6108 * math.exp(17.27 * t_max_c / (t_max_c + 237.3))
    e_tmin = 0.6108 * math.exp(17.27 * t_min_c / (t_min_c + 237.3))
    es = 0.5 * (e_tmax + e_tmin)
    rh_clamped = max(1.0, min(100.0, rh_mean_pct))
    ea = es * (rh_clamped / 100.0)

    # Slope of saturation vapour pressure curve Delta (kPa/C), FAO-56 Eq. 13
    delta_vp = (
        4098.0
        * (0.6108 * math.exp(17.27 * t_mean_c / (t_mean_c + 237.3)))
        / ((t_mean_c + 237.3) ** 2)
    )

    # Net shortwave & longwave radiation Rn (MJ m-2 day-1), FAO-56 Eq. 38-40
    rs = max(0.0, solar_rad_mj_m2_d)
    rns = (1.0 - 0.23) * rs
    sigma = 4.903e-9
    tmax_k4 = (t_max_c + 273.16) ** 4
    tmin_k4 = (t_min_c + 273.16) ** 4
    rs_rso = max(0.3, min(1.0, rs / rso))
    rnl = (
        sigma
        * 0.5
        * (tmax_k4 + tmin_k4)
        * (0.34 - 0.14 * math.sqrt(max(0.0, ea)))
        * (1.35 * rs_rso - 0.35)
    )
    rn = rns - rnl

    # Soil heat flux G ~ 0 for monthly climatology approximation (FAO-56 Eq. 42)
    u2 = max(0.2, wind_2m_m_s)
    num = 0.408 * delta_vp * rn + gamma * (900.0 / (t_mean_c + 273.0)) * u2 * max(0.0, es - ea)
    den = delta_vp + gamma * (1.0 + 0.34 * u2)
    return float(max(0.0, round(num / den, 4)))


def usda_scs_effective_rain_mm(precip_mm: float) -> float:
    """USDA SCS monthly effective precipitation (mm/month)."""
    p = max(0.0, precip_mm)
    if p <= 250.0:
        return round(p * (125.0 - 0.2 * p) / 125.0, 2)
    return round(125.0 + 0.1 * p, 2)


def compute_standardized_index_3m(
    monthly_series: list[tuple[int, int, float | None]],
) -> dict[tuple[int, int], float | None]:
    """Compute calendar-month-conditioned 3-month standardized index (SPI-3 / SPEI-3).

    Uses empirical Weibull plotting positions mapped through the standard normal inverse CDF
    strictly within each calendar month across the 30-year baseline (1996-2025), clipped to
    [-3.0, +3.0]. Missing inputs stay NULL.
    """
    ordered = sorted(monthly_series, key=lambda x: (x[0], x[1]))
    rolling: list[tuple[int, int, float | None]] = []
    for idx, (yr, mo, _val) in enumerate(ordered):
        if idx < 2:
            rolling.append((yr, mo, None))
            continue
        window = [ordered[idx - 2][2], ordered[idx - 1][2], ordered[idx][2]]
        if any(v is None for v in window):
            rolling.append((yr, mo, None))
        else:
            rolling.append((yr, mo, float(sum(v for v in window if v is not None))))

    by_month: dict[int, list[tuple[int, float]]] = {m: [] for m in range(1, 13)}
    for yr, mo, s3 in rolling:
        if s3 is not None:
            by_month[mo].append((yr, s3))

    out: dict[tuple[int, int], float | None] = {(yr, mo): None for yr, mo, _ in ordered}
    for mo, pairs in by_month.items():
        n = len(pairs)
        if n < 5:
            continue
        vals = np.asarray([p[1] for p in pairs], dtype=float)
        # Average ranks for ties -> Weibull probability p = rank / (n + 1)
        order = np.argsort(vals)
        ranks = np.empty(n, dtype=float)
        i = 0
        while i < n:
            j = i
            while j + 1 < n and vals[order[j + 1]] == vals[order[i]]:
                j += 1
            avg_rank = 0.5 * (i + j) + 1.0
            for k in range(i, j + 1):
                ranks[order[k]] = avg_rank
            i = j + 1
        probs = ranks / (n + 1.0)
        z_scores = np.clip(norm.ppf(probs), -3.0, 3.0)
        for (yr, _), z in zip(pairs, z_scores, strict=True):
            out[(yr, mo)] = round(float(z), 3)
    return out


def compute_district_water_and_drought(
    *,
    admin_code: str,
    latitude_deg: float,
    monthly_nasa_params: dict[str, dict[str, float]],
    harvested_area_by_crop_year: dict[tuple[str, str], float | None],
    irrigation_efficiency: float = DEFAULT_IRRIGATION_EFFICIENCY,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute monthly FAO-56 ET0, 30-yr SPI-3/SPEI-3, and seasonal irrigation demand."""
    elev = 150.0 if admin_code in CHT_HILL_DISTRICTS else 12.0
    months = sorted(
        k
        for k in monthly_nasa_params.get("T2M", {})
        if len(k) == 6 and k.isdigit() and 1 <= int(k[4:6]) <= 12
    )

    monthly_lookup: dict[tuple[int, int], dict[str, float | None]] = {}
    precip_series: list[tuple[int, int, float | None]] = []
    balance_series: list[tuple[int, int, float | None]] = []

    def _clean(param: str, ym: str) -> float | None:
        raw = monthly_nasa_params.get(param, {}).get(ym)
        if raw is None or float(raw) <= -900.0:
            return None
        return float(raw)

    for ym in months:
        yr, mo = int(ym[:4]), int(ym[4:6])
        days = calendar.monthrange(yr, mo)[1]
        p_day = _clean("PRECTOTCORR", ym)
        t_mean = _clean("T2M", ym)
        t_min = _clean("T2M_MIN", ym)
        t_max = _clean("T2M_MAX", ym)
        rh = _clean("RH2M", ym)
        ws = _clean("WS2M", ym)
        rs = _clean("ALLSKY_SFC_SW_DWN", ym)

        precip_mm = round(p_day * days, 2) if p_day is not None else None
        et0_mm: float | None = None
        if all(v is not None for v in (t_mean, t_min, t_max, rh, ws, rs)):
            et0_day = fao56_et0_mm_day(
                t_mean_c=t_mean or 0.0,
                t_min_c=t_min or 0.0,
                t_max_c=t_max or 0.0,
                rh_mean_pct=rh or 70.0,
                solar_rad_mj_m2_d=rs or 15.0,
                wind_2m_m_s=ws or 1.5,
                latitude_deg=latitude_deg,
                month=mo,
                elevation_m=elev,
            )
            et0_mm = round(et0_day * days, 2)

        monthly_lookup[(yr, mo)] = {
            "precip_mm": precip_mm,
            "et0_mm": et0_mm,
            "t_max_c": t_max,
            "eff_precip_mm": usda_scs_effective_rain_mm(precip_mm)
            if precip_mm is not None
            else None,
        }
        precip_series.append((yr, mo, precip_mm))
        balance_series.append(
            (
                yr,
                mo,
                round(precip_mm - et0_mm, 2)
                if precip_mm is not None and et0_mm is not None
                else None,
            )
        )

    spi3 = compute_standardized_index_3m(precip_series)
    spei3 = compute_standardized_index_3m(balance_series)

    # Persist 2012-2025 monthly drought/ET0 records calibrated on the 30-yr baseline.
    monthly_records: list[dict[str, Any]] = []
    for yr, mo in sorted(monthly_lookup.keys()):
        if yr < 2012:
            continue
        days = calendar.monthrange(yr, mo)[1]
        mdata = monthly_lookup[(yr, mo)]
        tmax = mdata["t_max_c"]
        monthly_records.append(
            {
                "admin_code": admin_code,
                "crop_code": None,
                "record_kind": "monthly_drought",
                "period_label": f"{yr:04d}-{mo:02d}",
                "period_start": f"{yr:04d}-{mo:02d}-01",
                "period_end": f"{yr:04d}-{mo:02d}-{days:02d}",
                "et0_mm": mdata["et0_mm"],
                "etc_mm": None,
                "precip_mm": mdata["precip_mm"],
                "effective_precip_mm": mdata["eff_precip_mm"],
                "net_irrigation_mm": None,
                "gross_irrigation_mm": None,
                "irrigation_volume_mcm": None,
                "irrigation_efficiency": None,
                "spi_3": spi3.get((yr, mo)),
                "spei_3": spei3.get((yr, mo)),
                "heat_stress_months": (
                    1 if (tmax is not None and tmax > HEAT_STRESS_THRESHOLD_C) else 0
                ),
                "max_temp_c": round(tmax, 2) if tmax is not None else None,
                "method_note": (
                    "FAO-56 Penman-Monteith ET0; SPI-3 & SPEI-3 calibrated against "
                    "1996-2025 (30-yr) NASA POWER monthly baseline."
                ),
            }
        )

    # Seasonal irrigation water demand (WATER-01..03) for crop years 2012-13..2024-25.
    seasonal_records: list[dict[str, Any]] = []
    for start_yr in range(2012, 2025):
        label = f"{start_yr}-{str(start_yr + 1)[-2:]}"
        p_start = f"{start_yr:04d}-07-01"
        p_end = f"{start_yr + 1:04d}-06-30"
        for crop_code, schedule in RICE_KC_BY_SEASON.items():
            et0_sum = 0.0
            etc_sum = 0.0
            p_sum = 0.0
            peff_sum = 0.0
            heat_months = 0
            peak_tmax: float | None = None
            complete = True
            season_spi: list[float] = []
            season_spei: list[float] = []

            for mo, kc in schedule:
                cal_yr = (
                    start_yr
                    if (crop_code == "rice_boro" and mo == 12)
                    else (start_yr + 1 if crop_code == "rice_boro" else start_yr)
                )
                # Align Aus (Apr-Aug) and Aman (Jul-Nov) to calendar year start_yr; Boro spans
                # Dec(start_yr)..May(start_yr+1).
                sdata = monthly_lookup.get((cal_yr, mo))
                if not sdata or sdata["et0_mm"] is None or sdata["precip_mm"] is None:
                    complete = False
                    break
                et0_m = float(sdata["et0_mm"])
                p_m = float(sdata["precip_mm"])
                peff_m = float(sdata["eff_precip_mm"] or 0.0)
                et0_sum += et0_m
                etc_sum += et0_m * kc
                p_sum += p_m
                peff_sum += peff_m
                tmax = sdata["t_max_c"]
                if tmax is not None:
                    if tmax > HEAT_STRESS_THRESHOLD_C:
                        heat_months += 1
                    peak_tmax = tmax if peak_tmax is None else max(peak_tmax, tmax)
                s_val = spi3.get((cal_yr, mo))
                e_val = spei3.get((cal_yr, mo))
                if s_val is not None:
                    season_spi.append(s_val)
                if e_val is not None:
                    season_spei.append(e_val)

            if not complete:
                continue
            nir_mm = max(0.0, round(etc_sum - peff_sum, 2))
            gir_mm = round(nir_mm / irrigation_efficiency, 2)
            area_ha = harvested_area_by_crop_year.get((crop_code, label))
            # 1 mm over 1 ha = 10 m3; divide by 1e6 -> million m3 (MCM).
            vol_mcm = (
                round(gir_mm * 10.0 * float(area_ha) / 1_000_000.0, 3)
                if area_ha is not None
                else None
            )
            seasonal_records.append(
                {
                    "admin_code": admin_code,
                    "crop_code": crop_code,
                    "record_kind": "seasonal_irrigation",
                    "period_label": label,
                    "period_start": p_start,
                    "period_end": p_end,
                    "et0_mm": round(et0_sum, 2),
                    "etc_mm": round(etc_sum, 2),
                    "precip_mm": round(p_sum, 2),
                    "effective_precip_mm": round(peff_sum, 2),
                    "net_irrigation_mm": nir_mm,
                    "gross_irrigation_mm": gir_mm,
                    "irrigation_volume_mcm": vol_mcm,
                    "irrigation_efficiency": irrigation_efficiency,
                    "spi_3": round(float(np.mean(season_spi)), 3) if season_spi else None,
                    "spei_3": round(float(np.mean(season_spei)), 3) if season_spei else None,
                    "heat_stress_months": heat_months,
                    "max_temp_c": round(peak_tmax, 2) if peak_tmax is not None else None,
                    "method_note": (
                        f"FAO-56 ETc = Kc*ET0 minus USDA SCS effective rainfall; "
                        f"gross demand assumes eta={irrigation_efficiency:.2f}."
                    ),
                }
            )

    return monthly_records, seasonal_records
