"""Pydantic response schemas for Phase 4 (Economics/Finance) & Phase 5 (Water/Environment/Soil)."""

from datetime import date
from typing import Any

from app.domain import (
    DataNature,
    HazardType,
    ObservationQualityFlag,
    PriceStage,
    SuitabilityClass,
)
from app.schemas.base import ApiModel


class MarketPriceOut(ApiModel):
    admin_code: str | None = None
    admin_name_en: str | None = None
    admin_name_bn: str | None = None
    commodity_code: str
    commodity_name: str
    price_stage: PriceStage
    unit: str
    currency: str
    period_label: str
    period_start: date
    period_end: date
    value: float | None = None
    market_count: int
    data_nature: DataNature
    quality_flag: ObservationQualityFlag
    dataset_slug: str
    citation: str | None = None
    is_demo: bool = False


class CommoditySnapshotOut(ApiModel):
    commodity_code: str
    commodity_name: str
    price_stage: PriceStage
    unit: str
    latest_period: str
    latest_value: float | None = None
    yoy_change_pct: float | None = None
    observations_count: int
    dataset_slug: str


class EconomicsSummaryOut(ApiModel):
    wfp_latest_period: str | None = None
    wfp_districts_reporting: int
    wfp_missing_districts: list[str]
    faostat_latest_year: str | None = None
    commodities: list[CommoditySnapshotOut]
    data_gap_notices: list[str]
    wfp_citation: str | None = None
    faostat_citation: str | None = None
    data_nature: DataNature = DataNature.OBSERVED


class PriceForecastPointOut(ApiModel):
    period_label: str
    point_estimate: float
    lower_80: float
    upper_80: float
    lower_95: float
    upper_95: float
    actual_value: float | None = None
    is_backtest: bool = False


class PriceForecastModelOut(ApiModel):
    slug: str
    name: str
    algorithm: str
    target_variable: str
    target_unit: str
    price_stage: str
    is_baseline: bool
    beats_baselines: bool
    seed: int
    backtest_metrics: dict[str, Any]
    model_card: dict[str, Any]
    forecasts: list[PriceForecastPointOut]


class PriceHistoryPointOut(ApiModel):
    period_label: str
    year: int
    month: int
    value: float
    market_count: int


class PriceForecastSuiteOut(ApiModel):
    generated_at: str | None = None
    commodity_code: str
    commodity_name: str
    price_stage: str
    unit: str
    series_metadata: dict[str, Any]
    history: list[PriceHistoryPointOut]
    models: list[PriceForecastModelOut]


class WaterBalanceOut(ApiModel):
    admin_code: str
    admin_name_en: str
    admin_name_bn: str | None = None
    crop_code: str | None = None
    crop_name_en: str | None = None
    record_kind: str
    period_label: str
    period_start: date
    period_end: date
    et0_mm: float | None = None
    etc_mm: float | None = None
    precip_mm: float | None = None
    effective_precip_mm: float | None = None
    net_irrigation_mm: float | None = None
    gross_irrigation_mm: float | None = None
    irrigation_volume_mcm: float | None = None
    irrigation_efficiency: float | None = None
    spi_3: float | None = None
    spei_3: float | None = None
    heat_stress_months: int | None = None
    max_temp_c: float | None = None
    data_nature: DataNature
    method_note: str | None = None
    dataset_slug: str
    citation: str | None = None


class PilotWaterSnapshotOut(ApiModel):
    admin_code: str
    admin_name_en: str
    admin_name_bn: str | None = None
    agro_regime: str
    latest_crop_year: str
    boro_etc_mm: float | None = None
    boro_effective_precip_mm: float | None = None
    boro_gross_irrigation_mm: float | None = None
    boro_irrigation_volume_mcm: float | None = None
    latest_spi_3: float | None = None
    latest_spei_3: float | None = None
    latest_drought_period: str | None = None
    peak_flood_cropland_ha: float | None = None
    soil_ph: float | None = None
    suitability_boro: SuitabilityClass | None = None
    salinity_status: str | None = None


class WaterSummaryOut(ApiModel):
    latest_crop_year: str | None = None
    latest_drought_period: str | None = None
    national_boro_gross_irrigation_mcm: float | None = None
    mean_boro_gross_irrigation_mm: float | None = None
    irrigation_efficiency: float = 0.60
    districts_with_water_balance: int
    districts_with_flood_exposure: int
    districts_with_soil_profiles: int
    pilot_districts: list[PilotWaterSnapshotOut]
    data_gap_notices: list[str]
    water_citation: str | None = None
    flood_citation: str | None = None
    soil_citation: str | None = None


class HazardExposureOut(ApiModel):
    admin_code: str
    admin_name_en: str
    admin_name_bn: str | None = None
    hazard_type: HazardType
    period_label: str
    period_start: date
    period_end: date
    exposed_area_ha: float | None = None
    exposed_cropland_ha: float | None = None
    exposed_share_pct: float | None = None
    severity_index: float | None = None
    unit: str
    data_nature: DataNature
    source_notes: str | None = None
    dataset_slug: str
    citation: str | None = None


class SoilProfileOut(ApiModel):
    admin_code: str
    admin_name_en: str
    admin_name_bn: str | None = None
    depth_interval: str
    ph_h2o: float | None = None
    soc_g_kg: float | None = None
    clay_pct: float | None = None
    sand_pct: float | None = None
    silt_pct: float | None = None
    bulk_density_kg_dm3: float | None = None
    salinity_ec_ds_m: float | None = None
    salinity_status: str
    suitability_boro: SuitabilityClass
    suitability_aman: SuitabilityClass
    suitability_aus: SuitabilityClass
    suitability_notes: str | None = None
    data_nature: DataNature
    dataset_slug: str
    citation: str | None = None
