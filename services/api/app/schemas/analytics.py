"""Pydantic response schemas for Advanced Analytics (DSS-04, DSS-06, GEO-14, SIM-08, SIM-09)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from app.domain import DataNature
from app.schemas.base import ApiModel

AlertSeverity = Literal["critical", "warning", "advisory"]
AlertCategory = Literal["drought", "heat_stress", "flood_exposure", "price_surge", "model_drift"]
OptimizationObjectiveLiteral = Literal["production", "water_productivity", "farm_income"]


class EarlyWarningAlertOut(ApiModel):
    alert_id: str
    category: AlertCategory
    severity: AlertSeverity
    admin_code: str | None = None
    admin_name_en: str
    admin_name_bn: str | None = None
    period_label: str
    metric_label: str
    observed_value: float
    threshold_value: float
    unit: str
    data_nature: DataNature
    dataset_slug: str | None = None
    summary: str


class AlertsSummaryOut(ApiModel):
    generated_at: datetime
    total_alerts: int
    critical_count: int
    warning_count: int
    advisory_count: int
    by_category: dict[str, int]
    alerts: list[EarlyWarningAlertOut]
    unmonitored_domains: list[str]
    disclaimer: str


class DriverContributionOut(ApiModel):
    driver_code: str
    driver_label: str
    feature_value: float | None = None
    benchmark_value: float | None = None
    unit: str
    contribution_t_ha: float
    share_of_explained_pct: float
    direction: Literal["positive", "negative", "neutral"]
    caveat: str


class ExplainabilityOut(ApiModel):
    admin_code: str
    admin_name_en: str
    admin_name_bn: str | None = None
    crop_code: str
    crop_name_en: str
    period_label: str
    observed_yield_t_ha: float | None = None
    benchmark_yield_t_ha: float
    residual_unexplained_t_ha: float | None = None
    contributions: list[DriverContributionOut]
    supports_causal_claims: bool = False
    caveats: list[str]


class TimelineDistrictPointOut(ApiModel):
    admin_code: str
    admin_name_en: str
    admin_name_bn: str | None = None
    yield_t_ha: float | None = None
    area_ha: float | None = None
    production_mt: float | None = None
    irrigation_volume_mcm: float | None = None
    min_spei3: float | None = None
    max_temp_c: float | None = None
    peak_flooded_cropland_ha: float | None = None


class TimelineYearOut(ApiModel):
    period_label: str
    national_area_ha: float
    national_production_mt: float
    national_weighted_yield_t_ha: float | None = None
    national_irrigation_mcm: float | None = None
    districts_reporting: int
    top_districts: list[TimelineDistrictPointOut]


class TimelineSeriesOut(ApiModel):
    crop_code: str
    crop_name_en: str
    years: list[TimelineYearOut]
    data_nature: DataNature
    notes: list[str]


class DistrictAllocationItemOut(ApiModel):
    admin_code: str
    admin_name_en: str
    admin_name_bn: str | None = None
    baseline_water_mm3: float
    allocated_water_mm3: float
    water_delta_pct: float
    baseline_production_t: float
    optimized_production_t: float
    production_delta_t: float
    allocated_subsidy_m_bdt: float
    marginal_return_t_per_mm3: float


class ResourceOptimizationOut(ApiModel):
    objective: OptimizationObjectiveLiteral
    crop_code: str
    period_label: str
    water_budget_pct: float
    min_equity_floor_pct: float
    max_district_cap_pct: float
    subsidy_budget_m_bdt: float
    total_baseline_water_mm3: float
    total_allocated_water_mm3: float
    total_baseline_production_t: float
    total_optimized_production_t: float
    production_delta_t: float
    production_delta_pct: float
    water_saved_mm3: float
    shadow_price_t_per_mm3: float
    districts_count: int
    allocations: list[DistrictAllocationItemOut]
    data_nature: DataNature = DataNature.SCENARIO
    is_hypothetical: bool = True
    supports_causal_claims: bool = False
    assumptions: list[str]


class SensitivityParameterOut(ApiModel):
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


class EnsembleQuantileOut(ApiModel):
    metric_code: str
    metric_label: str
    unit: str
    baseline: float
    p05: float
    p25: float
    p50: float
    p75: float
    p95: float


class EnsembleSensitivityOut(ApiModel):
    scope_code: str
    scope_name_en: str
    crop_code: str
    crop_name_en: str
    n_samples: int
    seed: int
    parameters: list[SensitivityParameterOut]
    quantiles: list[EnsembleQuantileOut]
    data_nature: DataNature = DataNature.SCENARIO
    is_hypothetical: bool = True
    supports_causal_claims: bool = False
    methodology_note: str
