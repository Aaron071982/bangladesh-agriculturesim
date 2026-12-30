"""Explainable driver attribution with strict non-causal caveats (DSS-04, SCI-05).

Decomposes how a district's crop yield differs from the national benchmark (or how a scenario
differs from baseline) into additive, unit-labelled feature contributions using standardized
elasticities / linear model weights. Explicitly marks ``supports_causal_claims = False``.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class DriverContribution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    driver_code: str
    driver_label: str
    feature_value: float | None = None
    benchmark_value: float | None = None
    unit: str
    contribution_t_ha: float
    share_of_explained_pct: float
    direction: str  # "positive" | "negative" | "neutral"
    caveat: str


class ExplainabilityReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    admin_code: str
    admin_name: str
    crop_code: str
    period_label: str
    observed_yield_t_ha: float | None
    benchmark_yield_t_ha: float
    residual_unexplained_t_ha: float | None
    contributions: list[DriverContribution]
    supports_causal_claims: bool = False
    caveats: list[str] = Field(default_factory=list)


def decompose_district_yield_drivers(
    *,
    admin_code: str,
    admin_name: str,
    crop_code: str,
    period_label: str,
    district_yield_t_ha: float | None,
    national_mean_yield_t_ha: float,
    lag1_yield_t_ha: float | None,
    district_precip_mm: float | None,
    national_precip_mm: float,
    district_temp_max_c: float | None,
    national_temp_max_c: float,
    district_spei3: float | None,
    district_soil_ph: float | None,
) -> ExplainabilityReport:
    """Compute additive, transparent statistical driver attributions for a district yield.

    Uses documented linear sensitivities consistent with the Boro Ridge forecasting model and
    FAO-33/agronomic reference curves. Any unexplained gap is reported explicitly in
    ``residual_unexplained_t_ha`` rather than hidden or absorbed into noise.
    """
    raw_items: list[tuple[str, str, float | None, float | None, str, float, str]] = []

    # 1. Local productivity persistence (lagged district yield relative to national mean)
    lag_contrib = 0.0
    if lag1_yield_t_ha is not None:
        lag_contrib = 0.65 * (lag1_yield_t_ha - national_mean_yield_t_ha)
    raw_items.append(
        (
            "historical_persistence",
            "Prior-season district productivity",
            round(lag1_yield_t_ha, 3) if lag1_yield_t_ha is not None else None,
            round(national_mean_yield_t_ha, 3),
            "t/ha",
            lag_contrib,
            "Captures persistent local management, cultivar mix, and infrastructure — associative.",
        )
    )

    # 2. Growing-season rainfall anomaly relative to national mean
    rain_contrib = 0.0
    if district_precip_mm is not None and national_precip_mm > 0:
        rel_rain = max(
            -0.5, min(0.5, (district_precip_mm - national_precip_mm) / national_precip_mm)
        )
        rain_contrib = 0.18 * rel_rain * national_mean_yield_t_ha
    raw_items.append(
        (
            "rainfall_anomaly",
            "Seasonal rainfall vs national mean",
            round(district_precip_mm, 1) if district_precip_mm is not None else None,
            round(national_precip_mm, 1),
            "mm",
            rain_contrib,
            "NASA POWER gridded reanalysis (estimated, not BMD gauge measurements).",
        )
    )

    # 3. Flowering heat exposure (peak T_max vs national mean / 35C agronomic threshold)
    heat_contrib = 0.0
    if district_temp_max_c is not None:
        excess = max(0.0, district_temp_max_c - 35.0) - max(0.0, national_temp_max_c - 35.0)
        heat_contrib = -0.04 * excess * national_mean_yield_t_ha
    raw_items.append(
        (
            "heat_stress_tmax",
            "Peak flowering temperature (T_max > 35°C)",
            round(district_temp_max_c, 2) if district_temp_max_c is not None else None,
            round(national_temp_max_c, 2),
            "°C",
            heat_contrib,
            "Threshold association above 35°C; not a calibrated crop-physiology heat model.",
        )
    )

    # 4. Dry-season water balance / drought index (SPEI-3)
    drought_contrib = 0.0
    if district_spei3 is not None:
        clamped = max(-2.5, min(2.0, district_spei3))
        drought_contrib = 0.06 * clamped
    raw_items.append(
        (
            "drought_spei3",
            "Water balance & drought index (SPEI-3)",
            round(district_spei3, 2) if district_spei3 is not None else None,
            0.0,
            "index",
            drought_contrib,
            "30-yr calibrated SPEI-3 anomaly; excludes BWDB groundwater & canal availability.",
        )
    )

    # 5. Topsoil pH suitability proximity to optimal rice pH (6.2)
    soil_contrib = 0.0
    if district_soil_ph is not None:
        deviation = abs(district_soil_ph - 6.2)
        soil_contrib = -0.05 * max(0.0, deviation - 0.5)
    raw_items.append(
        (
            "topsoil_ph",
            "ISRIC SoilGrids 2.0 topsoil pH (0-30 cm)",
            round(district_soil_ph, 2) if district_soil_ph is not None else None,
            6.2,
            "pH",
            soil_contrib,
            "ISRIC 0-30 cm topsoil estimate; SRDI coastal salinity remains NULL/blocked.",
        )
    )

    abs_total = sum(abs(x[5]) for x in raw_items)
    contributions: list[DriverContribution] = []
    for code, label, fval, bval, unit, contrib, caveat in raw_items:
        share = round(100.0 * abs(contrib) / abs_total, 1) if abs_total > 1e-9 else 0.0
        direction = "positive" if contrib > 0.005 else "negative" if contrib < -0.005 else "neutral"
        contributions.append(
            DriverContribution(
                driver_code=code,
                driver_label=label,
                feature_value=fval,
                benchmark_value=bval,
                unit=unit,
                contribution_t_ha=round(contrib, 4),
                share_of_explained_pct=share,
                direction=direction,
                caveat=caveat,
            )
        )

    explained_sum = sum(c.contribution_t_ha for c in contributions)
    residual: float | None = None
    if district_yield_t_ha is not None:
        residual = round(district_yield_t_ha - (national_mean_yield_t_ha + explained_sum), 4)

    contributions.sort(key=lambda c: abs(c.contribution_t_ha), reverse=True)

    return ExplainabilityReport(
        admin_code=admin_code,
        admin_name=admin_name,
        crop_code=crop_code,
        period_label=period_label,
        observed_yield_t_ha=(
            round(district_yield_t_ha, 4) if district_yield_t_ha is not None else None
        ),
        benchmark_yield_t_ha=round(national_mean_yield_t_ha, 4),
        residual_unexplained_t_ha=residual,
        contributions=contributions,
        supports_causal_claims=False,
        caveats=[
            "Statistical association and sensitivity decomposition only (DSS-04, SCI-05); "
            "must NOT be interpreted as a causal policy effect.",
            "SRDI coastal salinity, BWDB groundwater/canal flows, and farm-level fertilizer "
            "rates are omitted due to agency data gaps and appear inside the unexplained residual.",
        ],
    )
