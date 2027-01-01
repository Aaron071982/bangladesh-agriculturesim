"""Pydantic response schemas for Phase 3 crops, climate (ENV-01), forecasts, and reports."""

from datetime import date, datetime
from typing import Any

from pydantic import Field

from app.domain import CropSeason, DataNature, ForecastHorizonType, ObservationQualityFlag
from app.schemas.base import ApiModel


class CropOut(ApiModel):
    code: str
    name_en: str
    name_bn: str | None = None
    season: CropSeason
    growing_window: str | None = None
    description: str | None = None
    is_pilot: bool


class CropObservationOut(ApiModel):
    admin_code: str
    admin_name_en: str
    admin_name_bn: str | None = None
    crop_code: str
    crop_name_en: str
    variable_code: str
    unit: str
    period_label: str
    period_start: date
    period_end: date
    value: float | None = None
    data_nature: DataNature
    quality_flag: ObservationQualityFlag
    quality_notes: str | None = None
    dataset_slug: str
    citation: str | None = None
    source_page: str | None = None
    source_url: str | None = None
    is_demo: bool


class CropNationalYearRow(ApiModel):
    period_label: str
    crop_code: str
    crop_name_en: str
    total_area_ha: float
    total_production_mt: float
    weighted_yield_t_ha: float | None = None
    districts_reporting: int
    flagged_districts: int


class PilotDistrictSummaryOut(ApiModel):
    code: str
    name_en: str
    name_bn: str | None = None
    agro_regime: str
    latest_period: str
    boro_area_ha: float | None = None
    boro_production_mt: float | None = None
    boro_yield_t_ha: float | None = None
    mean_yield_2012_2024_t_ha: float | None = None


class FaostatReconciliationRow(ApiModel):
    crop_year: str
    faostat_calendar_year: int
    brri_total_area_ha: float
    faostat_area_ha: float | None = None
    area_difference_pct: float | None = None
    brri_milled_production_mt: float
    faostat_paddy_production_mt: float | None = None
    implied_milled_to_paddy_ratio: float | None = None
    note: str


class CropSummaryOut(ApiModel):
    latest_crop_year: str | None = None
    national_totals_by_crop: list[CropNationalYearRow]
    annual_series: list[CropNationalYearRow]
    pilot_districts: list[PilotDistrictSummaryOut]
    reconciliation: list[FaostatReconciliationRow]
    dataset_slug: str | None = None
    citation: str | None = None
    license_name: str | None = None
    data_nature: DataNature = DataNature.OBSERVED
    is_demo: bool = False


class ClimateMonthOut(ApiModel):
    admin_code: str
    admin_name_en: str
    admin_name_bn: str | None = None
    period_label: str
    period_start: date
    period_end: date
    precip_mm: float | None = None
    temp_mean_c: float | None = None
    temp_min_c: float | None = None
    temp_max_c: float | None = None
    rh_mean_pct: float | None = None
    soil_wetness_root: float | None = None
    solar_rad_mj_m2_d: float | None = None
    data_nature: DataNature
    dataset_slug: str
    citation: str | None = None


class ModelVersionOut(ApiModel):
    slug: str
    name: str
    algorithm: str
    crop_code: str
    crop_name_en: str
    target_variable: str
    target_unit: str
    training_start: date
    training_end: date
    split_strategy: str
    horizon_type: ForecastHorizonType
    seed: int
    is_baseline: bool
    beats_baselines: bool
    model_card: dict[str, Any]
    backtest_metrics: dict[str, Any]
    dataset_checksums: dict[str, Any]
    is_active: bool
    is_demo: bool


class ForecastPointOut(ApiModel):
    model_slug: str
    model_name: str
    admin_code: str
    admin_name_en: str
    admin_name_bn: str | None = None
    crop_code: str
    variable_code: str
    unit: str
    period_label: str
    period_start: date
    period_end: date
    horizon_type: ForecastHorizonType
    data_nature: DataNature
    point_estimate: float
    lower_80: float
    upper_80: float
    lower_95: float
    upper_95: float
    actual_value: float | None = None
    is_backtest: bool
    is_pilot_district: bool
    is_demo: bool


class ReportDatasetCitationOut(ApiModel):
    slug: str
    title: str
    publisher: str
    data_nature: DataNature
    license_name: str | None = None
    license_status: str
    citation: str | None = None
    checksum_sha256: str | None = None
    source_url: str | None = None


class DistrictClimateSummaryOut(ApiModel):
    period_start: str
    period_end: str
    months_count: int
    mean_annual_precip_mm: float | None = None
    mean_temp_c: float | None = None
    max_temp_c: float | None = None
    mean_soil_wetness: float | None = None
    dataset_slug: str | None = None
    data_nature: DataNature = DataNature.ESTIMATED


class DistrictCropSnapshotOut(ApiModel):
    crop_code: str
    crop_name_en: str
    crop_name_bn: str | None = None
    period_label: str
    area_ha: float | None = None
    yield_t_ha: float | None = None
    production_mt: float | None = None
    quality_flag: ObservationQualityFlag
    quality_notes: str | None = None


class DistrictReportOut(ApiModel):
    generated_at: datetime
    admin_code: str
    admin_name_en: str
    admin_name_bn: str | None = None
    division_name_en: str | None = None
    division_name_bn: str | None = None
    boundary_version: str
    is_demo: bool = Field(description="True for a synthetic demo district")
    source_area_sqkm: float | None = None
    is_pilot_district: bool
    pilot_agro_regime: str | None = None
    latest_crop_year: str | None = None
    crop_latest: list[DistrictCropSnapshotOut]
    boro_history: list[DistrictCropSnapshotOut]
    climate_summary: DistrictClimateSummaryOut | None = None
    forecasts: list[ForecastPointOut]
    models: list[ModelVersionOut]
    datasets: list[ReportDatasetCitationOut]
    disclaimers: list[str]
