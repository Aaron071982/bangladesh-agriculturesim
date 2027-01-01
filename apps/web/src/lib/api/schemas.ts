/**
 * Runtime validation for API responses. The static types come from the OpenAPI-generated
 * `./generated/schema.ts` (`npm run gen:api`); the assertions at the bottom of this file make
 * `tsc` fail if a Zod schema drifts from the contract FastAPI publishes.
 */
import { z } from "zod";

import type { components } from "./generated/schema";

type Schemas = components["schemas"];

export const dataNatureSchema = z.enum(["observed", "estimated", "forecast", "scenario", "reference"]);
export type DataNature = Schemas["DataNature"];

export const adminLevelSchema = z.enum(["division", "district", "upazila"]);
export type AdminLevel = Schemas["AdminLevel"];

export const codeSystemSchema = z.enum(["ocha_pcode", "bbs_geocode", "source_native", "demo"]);
export type CodeSystem = Schemas["CodeSystem"];

export const aliasTypeSchema = z.enum(["official", "alternate_spelling", "historical"]);
export type AliasType = Schemas["AliasType"];

export const publicationAudienceSchema = z.enum(["internal", "public"]);
export const publicationStatusSchema = z.enum(["active", "superseded", "withdrawn"]);
export const accessClassificationSchema = z.enum(["open", "restricted", "confidential"]);
export const layerKindSchema = z.enum(["vector", "raster", "terrain", "basemap"]);
export const layerTemporalTypeSchema = z.enum([
  "static",
  "reference_year",
  "time_series",
  "forecast",
  "scenario",
]);
export const layerCategorySchema = z.enum([
  "administrative",
  "basemap",
  "hydrology",
  "land_cover",
  "terrain",
  "agriculture",
  "soil",
  "water",
  "climate",
  "simulation",
]);

export const licenseStatusSchema = z.enum(["unverified", "verified", "restricted", "rejected"]);
export const ingestionStatusSchema = z.enum([
  "planned",
  "registered",
  "ingesting",
  "ingested",
  "failed",
  "deprecated",
]);
export type IngestionStatus = Schemas["IngestionStatus"];

export const responseMetaSchema = z.object({
  request_id: z.string().nullable(),
  api_version: z.string(),
  generated_at: z.string(),
});

export const pageMetaSchema = responseMetaSchema.extend({
  total: z.number().int().nonnegative(),
  limit: z.number().int().positive(),
  offset: z.number().int().nonnegative(),
});

export type PageMeta = Schemas["PageMeta"];
export interface Page<T> {
  data: T[];
  meta: PageMeta;
}

export const envelope = <T extends z.ZodTypeAny>(data: T) =>
  z.object({ data, meta: responseMetaSchema });

export const pageEnvelope = <T extends z.ZodTypeAny>(item: T) =>
  z.object({ data: z.array(item), meta: pageMetaSchema });

export const errorResponseSchema = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    details: z.array(
      z.object({ field: z.string().nullable(), message: z.string(), type: z.string().nullable() }),
    ),
    request_id: z.string().nullable(),
  }),
});

// --- Health ---------------------------------------------------------------
export const dependencyCheckSchema = z.object({
  name: z.string(),
  status: z.enum(["ok", "error", "not_configured"]),
  latency_ms: z.number().nullable(),
  detail: z.string().nullable(),
});
export const readinessSchema = z.object({
  status: z.enum(["ready", "not_ready"]),
  checks: z.array(dependencyCheckSchema),
});
export type Readiness = Schemas["ReadinessOut"];

// --- Geography ------------------------------------------------------------
export const boundaryVersionSchema = z.object({
  code: z.string(),
  name: z.string(),
  description: z.string().nullable(),
  dataset_slug: z.string(),
  valid_from: z.string().nullable(),
  valid_to: z.string().nullable(),
  is_default: z.boolean(),
  is_demo: z.boolean(),
});
export type BoundaryVersion = Schemas["BoundaryVersionOut"];

export const adminUnitRefSchema = z.object({
  code: z.string(),
  name_en: z.string(),
  level: adminLevelSchema,
});

export const adminCodeSchema = z.object({
  system: codeSystemSchema,
  code: z.string(),
  is_primary: z.boolean(),
});

export const adminAliasSchema = z.object({
  name: z.string(),
  lang: z.string(),
  alias_type: aliasTypeSchema,
});

export const adminUnitSchema = z.object({
  code: z.string(),
  name_en: z.string(),
  name_bn: z.string().nullable(),
  name_bn_available: z.boolean(),
  level: adminLevelSchema,
  parent: adminUnitRefSchema.nullable(),
  boundary_version: z.string(),
  has_geometry: z.boolean(),
  children_count: z.number().int().nonnegative(),
  is_demo: z.boolean(),
  entity_id: z.number().int().nullable(),
  bbox: z.array(z.number()).nullable(),
  centroid: z.array(z.number()).nullable(),
  codes: z.array(adminCodeSchema),
  aliases: z.array(adminAliasSchema),
});
export type AdminUnit = Schemas["AdminUnitOut"];

export const searchHitSchema = z.object({
  code: z.string(),
  name_en: z.string(),
  name_bn: z.string().nullable(),
  name_bn_available: z.boolean(),
  level: adminLevelSchema,
  parent: adminUnitRefSchema.nullable(),
  boundary_version: z.string(),
  matched_on: z.enum(["name_en", "alias", "code", "parent"]),
  matched_value: z.string(),
  is_demo: z.boolean(),
});
export type SearchHit = Schemas["SearchHitOut"];

export const layerPublicationSchema = z.object({
  version: z.string(),
  audience: publicationAudienceSchema,
  status: publicationStatusSchema,
  boundary_version: z.string().nullable(),
  tile_template: z.string().nullable(),
});

export const spatialLayerSchema = z.object({
  slug: z.string(),
  name: z.string(),
  description: z.string().nullable(),
  kind: layerKindSchema,
  category: layerCategorySchema,
  available: z.boolean(),
  availability: z.enum(["served", "planned", "restricted", "unpublished"]),
  visibility_default: z.boolean(),
  opacity_default: z.number(),
  legend: z.array(z.record(z.string(), z.unknown())).nullable(),
  intended_use: z.string().nullable(),
  limitations: z.string().nullable(),
  attribution: z.string().nullable(),
  planned_source: z.string().nullable(),
  access_classification: accessClassificationSchema,
  dataset_slug: z.string().nullable(),
  is_demo: z.boolean(),
  publication: layerPublicationSchema.nullable(),
  min_zoom: z.number().int(),
  max_zoom: z.number().int(),
  supports_3d: z.boolean(),
  sort_order: z.number().int(),
  temporal_type: layerTemporalTypeSchema,
  reference_date: z.string().nullable(),
  observation_start: z.string().nullable(),
  observation_end: z.string().nullable(),
  update_frequency: z.string().nullable(),
  available_timestamps: z.array(z.string()).nullable(),
});
export type SpatialLayer = Schemas["SpatialLayerOut"];

export const terrainStatusSchema = z.object({
  slug: z.string(),
  surface: z.enum(["ellipsoid", "preview", "dem", "restricted", "missing"]),
  available: z.boolean(),
  is_preview: z.boolean(),
  provider_url: z.string().nullable(),
  version: z.string().nullable(),
  vertical_datum: z.string().nullable(),
  resolution: z.string().nullable(),
  coverage: z.string().nullable(),
  attribution: z.string().nullable(),
  limitations: z.string().nullable(),
  quality_status: z.string().nullable(),
  publication_status: z.string().nullable(),
  scientific_limitations: z.string(),
});
export type TerrainStatus = Schemas["TerrainStatusOut"];

export const spatialLayerMetadataSchema = spatialLayerSchema.extend({
  source_publisher: z.string().nullable(),
  source_organization: z.string().nullable(),
  source_url: z.string().nullable(),
  license_name: z.string().nullable(),
  license_url: z.string().nullable(),
  license_status: z.string().nullable(),
  retrieved_at: z.string().nullable(),
  publication_date: z.string().nullable(),
  checksum_sha256: z.string().nullable(),
  crs: z.string().nullable(),
  processing_version: z.string().nullable(),
  geographic_coverage: z.string().nullable(),
  temporal_start: z.string().nullable(),
  temporal_end: z.string().nullable(),
  commercial_use: z.string().nullable(),
  redistribution: z.string().nullable(),
  quality_status: z.string().nullable(),
  government_certified: z.boolean(),
  processing_history: z.record(z.string(), z.unknown()).nullable(),
  class_histogram: z.record(z.string(), z.number()).nullable(),
  raster_resolution: z.string().nullable(),
  feature_count: z.number().int().nullable(),
  clip_boundary_version: z.string().nullable(),
});
export type SpatialLayerMetadata = Schemas["SpatialLayerMetadataOut"];

export const adminSummarySchema = z.object({
  boundary_version: boundaryVersionSchema,
  counts: z.array(z.object({ level: adminLevelSchema, count: z.number().int().nonnegative() })),
});
export type AdminSummary = Schemas["AdminSummaryOut"];

// --- Catalog --------------------------------------------------------------
export const sourceSchema = z.object({
  slug: z.string(),
  name: z.string(),
  publisher: z.string(),
  homepage_url: z.string().nullable(),
  description: z.string().nullable(),
  is_demo: z.boolean(),
});

export const datasetSummarySchema = z.object({
  slug: z.string(),
  title: z.string(),
  version: z.string().nullable(),
  data_nature: dataNatureSchema,
  is_demo: z.boolean(),
  source: sourceSchema,
  license_status: licenseStatusSchema,
  ingestion_status: ingestionStatusSchema,
});
export type DatasetSummary = Schemas["DatasetSummaryOut"];

export const datasetSchema = z.object({
  slug: z.string(),
  title: z.string(),
  description: z.string().nullable(),
  version: z.string().nullable(),
  data_nature: dataNatureSchema,
  is_demo: z.boolean(),
  source: sourceSchema,
  source_url: z.string().nullable(),
  accessed_at: z.string().nullable(),
  citation: z.string().nullable(),
  license: z.object({
    name: z.string().nullable(),
    url: z.string().nullable(),
    status: licenseStatusSchema,
    verified_by: z.string().nullable(),
    verified_at: z.string().nullable(),
  }),
  geographic_coverage: z.object({
    description: z.string().nullable(),
    spatial_resolution: z.string().nullable(),
    admin_level: adminLevelSchema.nullable(),
    has_coverage_geometry: z.boolean(),
  }),
  temporal_coverage: z.object({
    start: z.string().nullable(),
    end: z.string().nullable(),
    resolution: z.enum(["static", "daily", "monthly", "seasonal", "annual", "irregular"]).nullable(),
    refresh_cadence: z.string().nullable(),
  }),
  ingestion: z.object({
    status: ingestionStatusSchema,
    message: z.string().nullable(),
    last_ingested_at: z.string().nullable(),
    file_format: z.string().nullable(),
    download_method: z.string().nullable(),
    checksum_sha256: z.string().nullable(),
  }),
  quality_notes: z.string().nullable(),
  variables: z.array(
    z.object({
      code: z.string(),
      name: z.string(),
      description: z.string().nullable(),
      unit: z.string(),
      value_type: z.enum(["numeric", "categorical", "text", "geometry"]),
    }),
  ),
  recent_ingestion_runs: z.array(
    z.object({
      id: z.number(),
      status: z.enum(["running", "succeeded", "failed"]),
      started_at: z.string(),
      finished_at: z.string().nullable(),
      records_loaded: z.number().nullable(),
      input_checksum_sha256: z.string().nullable(),
      code_version: z.string().nullable(),
      message: z.string().nullable(),
    }),
  ),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Dataset = Schemas["DatasetOut"];

// --- Phase 3: Crops, Climate, Forecasts & Reports -------------------------
export const cropSeasonSchema = z.enum(["boro", "aman", "aus", "rabi", "kharif_1", "kharif_2", "annual"]);
export const observationQualityFlagSchema = z.enum([
  "ok",
  "verified_correction",
  "flagged_review",
  "missing",
]);
export const forecastHorizonTypeSchema = z.enum([
  "near_term_2026_2028",
  "medium_term_2029_2031",
  "scenario_2032_2035",
]);

export const cropSchema = z.object({
  code: z.string(),
  name_en: z.string(),
  name_bn: z.string().nullable(),
  season: cropSeasonSchema,
  growing_window: z.string().nullable(),
  description: z.string().nullable(),
  is_pilot: z.boolean(),
});
export type Crop = Schemas["CropOut"];

export const cropObservationSchema = z.object({
  admin_code: z.string(),
  admin_name_en: z.string(),
  admin_name_bn: z.string().nullable(),
  crop_code: z.string(),
  crop_name_en: z.string(),
  variable_code: z.string(),
  unit: z.string(),
  period_label: z.string(),
  period_start: z.string(),
  period_end: z.string(),
  value: z.number().nullable(),
  data_nature: dataNatureSchema,
  quality_flag: observationQualityFlagSchema,
  quality_notes: z.string().nullable(),
  dataset_slug: z.string(),
  citation: z.string().nullable(),
  source_page: z.string().nullable(),
  source_url: z.string().nullable(),
  is_demo: z.boolean(),
});
export type CropObservation = Schemas["CropObservationOut"];

export const cropNationalYearRowSchema = z.object({
  period_label: z.string(),
  crop_code: z.string(),
  crop_name_en: z.string(),
  total_area_ha: z.number(),
  total_production_mt: z.number(),
  weighted_yield_t_ha: z.number().nullable(),
  districts_reporting: z.number().int(),
  flagged_districts: z.number().int(),
});
export type CropNationalYearRow = Schemas["CropNationalYearRow"];

export const pilotDistrictSummarySchema = z.object({
  code: z.string(),
  name_en: z.string(),
  name_bn: z.string().nullable(),
  agro_regime: z.string(),
  latest_period: z.string(),
  boro_area_ha: z.number().nullable(),
  boro_production_mt: z.number().nullable(),
  boro_yield_t_ha: z.number().nullable(),
  mean_yield_2012_2024_t_ha: z.number().nullable(),
});
export type PilotDistrictSummary = Schemas["PilotDistrictSummaryOut"];

export const faostatReconciliationRowSchema = z.object({
  crop_year: z.string(),
  faostat_calendar_year: z.number().int(),
  brri_total_area_ha: z.number(),
  faostat_area_ha: z.number().nullable(),
  area_difference_pct: z.number().nullable(),
  brri_milled_production_mt: z.number(),
  faostat_paddy_production_mt: z.number().nullable(),
  implied_milled_to_paddy_ratio: z.number().nullable(),
  note: z.string(),
});
export type FaostatReconciliationRow = Schemas["FaostatReconciliationRow"];

export const cropSummarySchema = z.object({
  latest_crop_year: z.string().nullable(),
  national_totals_by_crop: z.array(cropNationalYearRowSchema),
  annual_series: z.array(cropNationalYearRowSchema),
  pilot_districts: z.array(pilotDistrictSummarySchema),
  reconciliation: z.array(faostatReconciliationRowSchema),
  dataset_slug: z.string().nullable(),
  citation: z.string().nullable(),
  license_name: z.string().nullable(),
  data_nature: dataNatureSchema,
  is_demo: z.boolean(),
});
export type CropSummary = Schemas["CropSummaryOut"];

export const climateMonthSchema = z.object({
  admin_code: z.string(),
  admin_name_en: z.string(),
  admin_name_bn: z.string().nullable(),
  period_label: z.string(),
  period_start: z.string(),
  period_end: z.string(),
  precip_mm: z.number().nullable(),
  temp_mean_c: z.number().nullable(),
  temp_min_c: z.number().nullable(),
  temp_max_c: z.number().nullable(),
  rh_mean_pct: z.number().nullable(),
  soil_wetness_root: z.number().nullable(),
  solar_rad_mj_m2_d: z.number().nullable(),
  data_nature: dataNatureSchema,
  dataset_slug: z.string(),
  citation: z.string().nullable(),
});
export type ClimateMonth = Schemas["ClimateMonthOut"];

export const modelVersionSchema = z.object({
  slug: z.string(),
  name: z.string(),
  algorithm: z.string(),
  crop_code: z.string(),
  crop_name_en: z.string(),
  target_variable: z.string(),
  target_unit: z.string(),
  training_start: z.string(),
  training_end: z.string(),
  split_strategy: z.string(),
  horizon_type: forecastHorizonTypeSchema,
  seed: z.number().int(),
  is_baseline: z.boolean(),
  beats_baselines: z.boolean(),
  model_card: z.record(z.string(), z.unknown()),
  backtest_metrics: z.record(z.string(), z.unknown()),
  dataset_checksums: z.record(z.string(), z.unknown()),
  is_active: z.boolean(),
  is_demo: z.boolean(),
});
export type ModelVersion = Schemas["ModelVersionOut"];

export const forecastPointSchema = z.object({
  model_slug: z.string(),
  model_name: z.string(),
  admin_code: z.string(),
  admin_name_en: z.string(),
  admin_name_bn: z.string().nullable(),
  crop_code: z.string(),
  variable_code: z.string(),
  unit: z.string(),
  period_label: z.string(),
  period_start: z.string(),
  period_end: z.string(),
  horizon_type: forecastHorizonTypeSchema,
  data_nature: dataNatureSchema,
  point_estimate: z.number(),
  lower_80: z.number(),
  upper_80: z.number(),
  lower_95: z.number(),
  upper_95: z.number(),
  actual_value: z.number().nullable(),
  is_backtest: z.boolean(),
  is_pilot_district: z.boolean(),
  is_demo: z.boolean(),
});
export type ForecastPoint = Schemas["ForecastPointOut"];

export const districtCropSnapshotSchema = z.object({
  crop_code: z.string(),
  crop_name_en: z.string(),
  crop_name_bn: z.string().nullable(),
  period_label: z.string(),
  area_ha: z.number().nullable(),
  yield_t_ha: z.number().nullable(),
  production_mt: z.number().nullable(),
  quality_flag: observationQualityFlagSchema,
  quality_notes: z.string().nullable(),
});
export type DistrictCropSnapshot = Schemas["DistrictCropSnapshotOut"];

export const districtClimateSummarySchema = z.object({
  period_start: z.string(),
  period_end: z.string(),
  months_count: z.number().int(),
  mean_annual_precip_mm: z.number().nullable(),
  mean_temp_c: z.number().nullable(),
  max_temp_c: z.number().nullable(),
  mean_soil_wetness: z.number().nullable(),
  dataset_slug: z.string().nullable(),
  data_nature: dataNatureSchema,
});

export const reportDatasetCitationSchema = z.object({
  slug: z.string(),
  title: z.string(),
  publisher: z.string(),
  data_nature: dataNatureSchema,
  license_name: z.string().nullable(),
  license_status: z.string(),
  citation: z.string().nullable(),
  checksum_sha256: z.string().nullable(),
  source_url: z.string().nullable(),
});

export const districtReportSchema = z.object({
  generated_at: z.string(),
  admin_code: z.string(),
  admin_name_en: z.string(),
  admin_name_bn: z.string().nullable(),
  division_name_en: z.string().nullable(),
  division_name_bn: z.string().nullable(),
  boundary_version: z.string(),
  is_demo: z.boolean(),
  source_area_sqkm: z.number().nullable(),
  is_pilot_district: z.boolean(),
  pilot_agro_regime: z.string().nullable(),
  latest_crop_year: z.string().nullable(),
  crop_latest: z.array(districtCropSnapshotSchema),
  boro_history: z.array(districtCropSnapshotSchema),
  climate_summary: districtClimateSummarySchema.nullable(),
  forecasts: z.array(forecastPointSchema),
  models: z.array(modelVersionSchema),
  datasets: z.array(reportDatasetCitationSchema),
  disclaimers: z.array(z.string()),
});
export type DistrictReport = Schemas["DistrictReportOut"];

// --- Phase 4 & 5: Economics, Water, Hazards, Soil --------------------------
export const priceStageSchema = z.enum(["farm_gate", "producer_national", "wholesale", "retail"]);
export type PriceStage = z.infer<typeof priceStageSchema>;

export const hazardTypeSchema = z.enum(["flood_exposure", "drought", "heat_stress", "salinity"]);
export type HazardType = z.infer<typeof hazardTypeSchema>;

export const suitabilityClassSchema = z.enum([
  "high",
  "moderate",
  "marginal",
  "unsuitable",
  "incomplete_data",
]);
export type SuitabilityClass = z.infer<typeof suitabilityClassSchema>;

export const marketPriceSchema = z.object({
  admin_code: z.string().nullable(),
  admin_name_en: z.string().nullable(),
  admin_name_bn: z.string().nullable(),
  commodity_code: z.string(),
  commodity_name: z.string(),
  price_stage: priceStageSchema,
  unit: z.string(),
  currency: z.string(),
  period_label: z.string(),
  period_start: z.string(),
  period_end: z.string(),
  value: z.number().nullable(),
  market_count: z.number().int(),
  data_nature: dataNatureSchema,
  quality_flag: observationQualityFlagSchema,
  dataset_slug: z.string(),
  citation: z.string().nullable(),
  is_demo: z.boolean(),
});
export type MarketPrice = Schemas["MarketPriceOut"];

export const commoditySnapshotSchema = z.object({
  commodity_code: z.string(),
  commodity_name: z.string(),
  price_stage: priceStageSchema,
  unit: z.string(),
  latest_period: z.string(),
  latest_value: z.number().nullable(),
  yoy_change_pct: z.number().nullable(),
  observations_count: z.number().int(),
  dataset_slug: z.string(),
});
export type CommoditySnapshot = Schemas["CommoditySnapshotOut"];

export const economicsSummarySchema = z.object({
  wfp_latest_period: z.string().nullable(),
  wfp_districts_reporting: z.number().int(),
  wfp_missing_districts: z.array(z.string()),
  faostat_latest_year: z.string().nullable(),
  commodities: z.array(commoditySnapshotSchema),
  data_gap_notices: z.array(z.string()),
  wfp_citation: z.string().nullable(),
  faostat_citation: z.string().nullable(),
  data_nature: dataNatureSchema,
});
export type EconomicsSummary = Schemas["EconomicsSummaryOut"];

export const priceForecastPointSchema = z.object({
  period_label: z.string(),
  point_estimate: z.number(),
  lower_80: z.number(),
  upper_80: z.number(),
  lower_95: z.number(),
  upper_95: z.number(),
  actual_value: z.number().nullable(),
  is_backtest: z.boolean(),
});
export type PriceForecastPoint = Schemas["PriceForecastPointOut"];

export const priceForecastModelSchema = z.object({
  slug: z.string(),
  name: z.string(),
  algorithm: z.string(),
  target_variable: z.string(),
  target_unit: z.string(),
  price_stage: z.string(),
  is_baseline: z.boolean(),
  beats_baselines: z.boolean(),
  seed: z.number().int(),
  backtest_metrics: z.record(z.string(), z.unknown()),
  model_card: z.record(z.string(), z.unknown()),
  forecasts: z.array(priceForecastPointSchema),
});
export type PriceForecastModel = Schemas["PriceForecastModelOut"];

export const priceHistoryPointSchema = z.object({
  period_label: z.string(),
  year: z.number().int(),
  month: z.number().int(),
  value: z.number(),
  market_count: z.number().int(),
});

export const priceForecastSuiteSchema = z.object({
  generated_at: z.string().nullable(),
  commodity_code: z.string(),
  commodity_name: z.string(),
  price_stage: z.string(),
  unit: z.string(),
  series_metadata: z.record(z.string(), z.unknown()),
  history: z.array(priceHistoryPointSchema),
  models: z.array(priceForecastModelSchema),
});
export type PriceForecastSuite = Schemas["PriceForecastSuiteOut"];

export const waterBalanceSchema = z.object({
  admin_code: z.string(),
  admin_name_en: z.string(),
  admin_name_bn: z.string().nullable(),
  crop_code: z.string().nullable(),
  crop_name_en: z.string().nullable(),
  record_kind: z.string(),
  period_label: z.string(),
  period_start: z.string(),
  period_end: z.string(),
  et0_mm: z.number().nullable(),
  etc_mm: z.number().nullable(),
  precip_mm: z.number().nullable(),
  effective_precip_mm: z.number().nullable(),
  net_irrigation_mm: z.number().nullable(),
  gross_irrigation_mm: z.number().nullable(),
  irrigation_volume_mcm: z.number().nullable(),
  irrigation_efficiency: z.number().nullable(),
  spi_3: z.number().nullable(),
  spei_3: z.number().nullable(),
  heat_stress_months: z.number().int().nullable(),
  max_temp_c: z.number().nullable(),
  data_nature: dataNatureSchema,
  method_note: z.string().nullable(),
  dataset_slug: z.string(),
  citation: z.string().nullable(),
});
export type WaterBalance = Schemas["WaterBalanceOut"];

export const pilotWaterSnapshotSchema = z.object({
  admin_code: z.string(),
  admin_name_en: z.string(),
  admin_name_bn: z.string().nullable(),
  agro_regime: z.string(),
  latest_crop_year: z.string(),
  boro_etc_mm: z.number().nullable(),
  boro_effective_precip_mm: z.number().nullable(),
  boro_gross_irrigation_mm: z.number().nullable(),
  boro_irrigation_volume_mcm: z.number().nullable(),
  latest_spi_3: z.number().nullable(),
  latest_spei_3: z.number().nullable(),
  latest_drought_period: z.string().nullable(),
  peak_flood_cropland_ha: z.number().nullable(),
  soil_ph: z.number().nullable(),
  suitability_boro: suitabilityClassSchema.nullable(),
  salinity_status: z.string().nullable(),
});
export type PilotWaterSnapshot = Schemas["PilotWaterSnapshotOut"];

export const waterSummarySchema = z.object({
  latest_crop_year: z.string().nullable(),
  latest_drought_period: z.string().nullable(),
  national_boro_gross_irrigation_mcm: z.number().nullable(),
  mean_boro_gross_irrigation_mm: z.number().nullable(),
  irrigation_efficiency: z.number(),
  districts_with_water_balance: z.number().int(),
  districts_with_flood_exposure: z.number().int(),
  districts_with_soil_profiles: z.number().int(),
  pilot_districts: z.array(pilotWaterSnapshotSchema),
  data_gap_notices: z.array(z.string()),
  water_citation: z.string().nullable(),
  flood_citation: z.string().nullable(),
  soil_citation: z.string().nullable(),
});
export type WaterSummary = Schemas["WaterSummaryOut"];

export const hazardExposureSchema = z.object({
  admin_code: z.string(),
  admin_name_en: z.string(),
  admin_name_bn: z.string().nullable(),
  hazard_type: hazardTypeSchema,
  period_label: z.string(),
  period_start: z.string(),
  period_end: z.string(),
  exposed_area_ha: z.number().nullable(),
  exposed_cropland_ha: z.number().nullable(),
  exposed_share_pct: z.number().nullable(),
  severity_index: z.number().nullable(),
  unit: z.string(),
  data_nature: dataNatureSchema,
  source_notes: z.string().nullable(),
  dataset_slug: z.string(),
  citation: z.string().nullable(),
});
export type HazardExposure = Schemas["HazardExposureOut"];

export const soilProfileSchema = z.object({
  admin_code: z.string(),
  admin_name_en: z.string(),
  admin_name_bn: z.string().nullable(),
  depth_interval: z.string(),
  ph_h2o: z.number().nullable(),
  soc_g_kg: z.number().nullable(),
  clay_pct: z.number().nullable(),
  sand_pct: z.number().nullable(),
  silt_pct: z.number().nullable(),
  bulk_density_kg_dm3: z.number().nullable(),
  salinity_ec_ds_m: z.number().nullable(),
  salinity_status: z.string(),
  suitability_boro: suitabilityClassSchema,
  suitability_aman: suitabilityClassSchema,
  suitability_aus: suitabilityClassSchema,
  suitability_notes: z.string().nullable(),
  data_nature: dataNatureSchema,
  dataset_slug: z.string(),
  citation: z.string().nullable(),
});
export type SoilProfile = Schemas["SoilProfileOut"];

// --- Phase 6: Food Balance Sheets, Scenarios, Runs & Audit ------------------
export const userRoleSchema = z.enum([
  "public_viewer",
  "policy_analyst",
  "data_steward",
  "system_admin",
]);
export type UserRole = z.infer<typeof userRoleSchema>;

export const simulationRunStatusSchema = z.enum(["queued", "running", "succeeded", "failed"]);
export type SimulationRunStatus = z.infer<typeof simulationRunStatusSchema>;

export const foodBalanceRowSchema = z.object({
  item_code: z.string(),
  item_name: z.string(),
  year: z.number().int(),
  production_kt: z.number().nullable(),
  import_kt: z.number().nullable(),
  export_kt: z.number().nullable(),
  stock_variation_kt: z.number().nullable(),
  domestic_supply_kt: z.number().nullable(),
  food_kt: z.number().nullable(),
  food_supply_kg_capita_yr: z.number().nullable(),
  food_supply_kcal_capita_day: z.number().nullable(),
  import_dependency_pct: z.number().nullable(),
  self_sufficiency_pct: z.number().nullable(),
  data_nature: dataNatureSchema,
  dataset_slug: z.string(),
  citation: z.string().nullable(),
});
export type FoodBalanceRow = Schemas["FoodBalanceRowOut"];

export const foodSecurityItemSummarySchema = z.object({
  item_code: z.string(),
  item_name: z.string(),
  latest_year: z.number().int(),
  production_kt: z.number().nullable(),
  import_kt: z.number().nullable(),
  domestic_supply_kt: z.number().nullable(),
  food_supply_kg_capita_yr: z.number().nullable(),
  food_supply_kcal_capita_day: z.number().nullable(),
  import_dependency_pct: z.number().nullable(),
  self_sufficiency_pct: z.number().nullable(),
  risk_flag: z.string(),
});
export type FoodSecurityItemSummary = Schemas["FoodSecurityItemSummaryOut"];

export const foodBalanceSummarySchema = z.object({
  latest_year: z.number().int().nullable(),
  items: z.array(foodSecurityItemSummarySchema),
  citation: z.string().nullable(),
  license_name: z.string().nullable(),
  data_nature: dataNatureSchema,
  notes: z.array(z.string()),
});
export type FoodBalanceSummary = Schemas["FoodBalanceSummaryOut"];

export const simulationOutputSchema = z.object({
  metric_code: z.string(),
  metric_label: z.string(),
  unit: z.string(),
  baseline_value: z.number().nullable(),
  scenario_value: z.number().nullable(),
  delta_value: z.number().nullable(),
  delta_pct: z.number().nullable(),
  delta_pct_null_reason: z.literal("baseline_zero").nullable(),
  lower_80: z.number().nullable(),
  upper_80: z.number().nullable(),
  lower_95: z.number().nullable(),
  upper_95: z.number().nullable(),
  data_nature: dataNatureSchema,
  is_hypothetical: z.boolean(),
});
export type SimulationOutput = Schemas["SimulationOutputOut"];

export const scenarioScopeSchema = z.enum(["single", "all_districts"]);
export type ScenarioScope = z.infer<typeof scenarioScopeSchema>;

export const simulationRunSchema = z.object({
  id: z.number().int(),
  run_kind: z.enum(["single", "batch", "district"]),
  districts_total: z.number().int().nullable(),
  districts_done: z.number().int().nullable(),
  districts_failed: z.number().int().nullable(),
  national_null_reason: z.string().nullable(),
  is_demo: z.boolean(),
  scenario_id: z.number().int(),
  scenario_slug: z.string(),
  scenario_name: z.string(),
  scope_code: z.string(),
  scope_name_en: z.string(),
  scope_name_bn: z.string().nullable(),
  crop_code: z.string(),
  crop_name_en: z.string(),
  target_period_label: z.string(),
  horizon_type: forecastHorizonTypeSchema,
  status: simulationRunStatusSchema,
  seed: z.number().int(),
  code_version: z.string(),
  model_version_slug: z.string(),
  dataset_checksums: z.record(z.string(), z.string()),
  execution_ms: z.number().int().nullable(),
  started_at: z.string().nullable(),
  finished_at: z.string().nullable(),
  error_message: z.string().nullable(),
  requested_by: z.string(),
  requested_role: userRoleSchema,
  data_nature: dataNatureSchema,
  is_hypothetical: z.boolean(),
  supports_causal_claims: z.boolean(),
  parameters: z.record(z.string(), z.unknown()),
  assumptions: z.array(z.string()),
  limitations: z.array(z.string()),
  water_balance_comparison: z.record(z.string(), z.unknown()).nullable(),
  food_security_risk: z.string().nullable(),
  outputs: z.array(simulationOutputSchema),
});
export type SimulationRun = Schemas["SimulationRunOut"];

export const districtResultsSchema = z.object({
  run_id: z.number().int(),
  scenario_id: z.number().int(),
  status: simulationRunStatusSchema,
  boundary_version: z.string().nullable(),
  is_demo: z.boolean(),
  data_nature: dataNatureSchema,
  supports_causal_claims: z.boolean(),
  districts: z.array(
    z.object({
      run_id: z.number().int(),
      admin_code: z.string(),
      admin_name_en: z.string(),
      admin_name_bn: z.string().nullable(),
      status: simulationRunStatusSchema,
      null_reason: z.string().nullable(),
      outputs: z.array(simulationOutputSchema.extend({ spans_zero: z.boolean().nullable() })),
    }),
  ),
});
export type DistrictResults = Schemas["DistrictResultsOut"];

export const scenarioSummarySchema = z.object({
  id: z.number().int(),
  scope: scenarioScopeSchema,
  boundary_version: z.string().nullable(),
  is_demo: z.boolean(),
  slug: z.string(),
  name: z.string(),
  description: z.string().nullable(),
  scope_code: z.string(),
  scope_name_en: z.string(),
  scope_name_bn: z.string().nullable(),
  crop_code: z.string(),
  crop_name_en: z.string(),
  target_period_label: z.string(),
  horizon_type: forecastHorizonTypeSchema,
  parameters: z.record(z.string(), z.unknown()),
  assumptions: z.array(z.string()),
  created_by: z.string(),
  created_role: userRoleSchema,
  created_at: z.string(),
  data_nature: dataNatureSchema,
  is_hypothetical: z.boolean(),
  latest_run_id: z.number().int().nullable(),
  latest_run_status: simulationRunStatusSchema.nullable(),
});
export type ScenarioSummary = Schemas["ScenarioSummaryOut"];

export const scenarioCreateSchema = z.object({
  scenario: scenarioSummarySchema,
  run: simulationRunSchema.nullable(),
});
export type ScenarioCreateResponse = Schemas["ScenarioCreateOut"];

// --- Phase 7: Operational readiness, observability, drift & storage --------
export const routeMetricSchema = z.object({
  method: z.string(),
  route: z.string(),
  requests_total: z.number().int(),
  errors_4xx: z.number().int(),
  errors_5xx: z.number().int(),
  avg_ms: z.number(),
  p95_ms: z.number(),
});

export const systemMetricsSchema = z.object({
  service: z.string(),
  version: z.string(),
  environment: z.string(),
  uptime_seconds: z.number(),
  requests_total: z.number().int(),
  in_flight_requests: z.number().int(),
  errors_4xx_total: z.number().int(),
  errors_5xx_total: z.number().int(),
  error_rate_pct: z.number(),
  latency_p50_ms: z.number().nullable(),
  latency_p95_ms: z.number().nullable(),
  latency_p99_ms: z.number().nullable(),
  rate_limit_enabled: z.boolean(),
  rate_limit_rejected_total: z.number().int(),
  routes: z.array(routeMetricSchema),
});
export type SystemMetrics = Schemas["SystemMetricsOut"];

export const driftStatusSchema = z.enum(["ok", "warning", "drift_detected", "insufficient_data"]);

export const modelDriftItemSchema = z.object({
  model_slug: z.string(),
  model_name: z.string(),
  algorithm: z.string(),
  crop_code: z.string(),
  target_variable: z.string(),
  unit: z.string(),
  status: driftStatusSchema,
  evaluation_window_type: z.enum(["live_realized", "latest_backtest_fold", "none"]),
  evaluation_period: z.string().nullable(),
  evaluated_count: z.number().int(),
  baseline_rmse: z.number().nullable(),
  baseline_mae: z.number().nullable(),
  recent_rmse: z.number().nullable(),
  recent_mae: z.number().nullable(),
  mean_bias: z.number().nullable(),
  rmse_ratio: z.number().nullable(),
  coverage_80_pct: z.number().nullable(),
  coverage_95_pct: z.number().nullable(),
  target_psi: z.number().nullable(),
  alerts: z.array(z.string()),
  methodology_note: z.string(),
});

export const driftSummarySchema = z.object({
  checked_at: z.string(),
  overall_status: driftStatusSchema,
  models_checked: z.number().int(),
  ok_count: z.number().int(),
  warning_count: z.number().int(),
  drift_count: z.number().int(),
  insufficient_data_count: z.number().int(),
  models: z.array(modelDriftItemSchema),
  disclaimer: z.string(),
});
export type DriftSummary = Schemas["DriftSummaryOut"];

export const freshnessStatusSchema = z.enum(["fresh", "approaching_sla", "stale", "unscheduled"]);

export const datasetFreshnessItemSchema = z.object({
  slug: z.string(),
  title: z.string(),
  publisher: z.string(),
  ingestion_status: z.string(),
  temporal_resolution: z.string().nullable(),
  refresh_cadence: z.string().nullable(),
  sla_max_age_days: z.number().int().nullable(),
  last_ingested_at: z.string().nullable(),
  age_days: z.number().nullable(),
  status: freshnessStatusSchema,
  is_demo: z.boolean(),
});

export const freshnessReportSchema = z.object({
  checked_at: z.string(),
  total_datasets: z.number().int(),
  fresh_count: z.number().int(),
  approaching_sla_count: z.number().int(),
  stale_count: z.number().int(),
  unscheduled_count: z.number().int(),
  datasets: z.array(datasetFreshnessItemSchema),
});
export type FreshnessReport = Schemas["FreshnessReportOut"];

export const storedArtifactSchema = z.object({
  key: z.string(),
  size_bytes: z.number().int(),
  last_modified: z.string().nullable(),
  etag: z.string().nullable(),
  content_type: z.string().nullable(),
});

export const objectStorageStatusSchema = z.object({
  status: z.enum(["ok", "not_configured", "error"]),
  bucket: z.string().nullable(),
  object_count: z.number().int(),
  total_bytes: z.number().int(),
  recent_objects: z.array(storedArtifactSchema),
  detail: z.string().nullable(),
});
export type ObjectStorageStatus = Schemas["ObjectStorageStatusOut"];

// --- Advanced Analytics (DSS-04/06, GEO-14, SIM-08/09) ---------------------
export const earlyWarningAlertSchema = z.object({
  alert_id: z.string(),
  category: z.enum(["drought", "heat_stress", "flood_exposure", "price_surge", "model_drift"]),
  severity: z.enum(["critical", "warning", "advisory"]),
  admin_code: z.string().nullable(),
  admin_name_en: z.string(),
  admin_name_bn: z.string().nullable(),
  period_label: z.string(),
  metric_label: z.string(),
  observed_value: z.number(),
  threshold_value: z.number(),
  unit: z.string(),
  data_nature: dataNatureSchema,
  dataset_slug: z.string().nullable(),
  summary: z.string(),
});

export const alertsSummarySchema = z.object({
  generated_at: z.string(),
  total_alerts: z.number().int(),
  critical_count: z.number().int(),
  warning_count: z.number().int(),
  advisory_count: z.number().int(),
  by_category: z.record(z.string(), z.number().int()),
  alerts: z.array(earlyWarningAlertSchema),
  unmonitored_domains: z.array(z.string()),
  disclaimer: z.string(),
});
export type AlertsSummary = Schemas["AlertsSummaryOut"];

export const driverContributionSchema = z.object({
  driver_code: z.string(),
  driver_label: z.string(),
  feature_value: z.number().nullable(),
  benchmark_value: z.number().nullable(),
  unit: z.string(),
  contribution_t_ha: z.number(),
  share_of_explained_pct: z.number(),
  direction: z.enum(["positive", "negative", "neutral"]),
  caveat: z.string(),
});

export const explainabilitySchema = z.object({
  admin_code: z.string(),
  admin_name_en: z.string(),
  admin_name_bn: z.string().nullable(),
  crop_code: z.string(),
  crop_name_en: z.string(),
  period_label: z.string(),
  observed_yield_t_ha: z.number().nullable(),
  benchmark_yield_t_ha: z.number(),
  residual_unexplained_t_ha: z.number().nullable(),
  contributions: z.array(driverContributionSchema),
  supports_causal_claims: z.boolean(),
  caveats: z.array(z.string()),
});
export type ExplainabilityReport = Schemas["ExplainabilityOut"];

export const timelineDistrictPointSchema = z.object({
  admin_code: z.string(),
  admin_name_en: z.string(),
  admin_name_bn: z.string().nullable(),
  yield_t_ha: z.number().nullable(),
  area_ha: z.number().nullable(),
  production_mt: z.number().nullable(),
  irrigation_volume_mcm: z.number().nullable(),
  min_spei3: z.number().nullable(),
  max_temp_c: z.number().nullable(),
  peak_flooded_cropland_ha: z.number().nullable(),
});

export const timelineYearSchema = z.object({
  period_label: z.string(),
  national_area_ha: z.number(),
  national_production_mt: z.number(),
  national_weighted_yield_t_ha: z.number().nullable(),
  national_irrigation_mcm: z.number().nullable(),
  districts_reporting: z.number().int(),
  top_districts: z.array(timelineDistrictPointSchema),
});

export const timelineSeriesSchema = z.object({
  crop_code: z.string(),
  crop_name_en: z.string(),
  years: z.array(timelineYearSchema),
  data_nature: dataNatureSchema,
  notes: z.array(z.string()),
});
export type TimelineSeries = Schemas["TimelineSeriesOut"];

export const districtAllocationItemSchema = z.object({
  admin_code: z.string(),
  admin_name_en: z.string(),
  admin_name_bn: z.string().nullable(),
  baseline_water_mm3: z.number(),
  allocated_water_mm3: z.number(),
  water_delta_pct: z.number(),
  baseline_production_t: z.number(),
  optimized_production_t: z.number(),
  production_delta_t: z.number(),
  allocated_subsidy_m_bdt: z.number(),
  marginal_return_t_per_mm3: z.number(),
});

export const resourceOptimizationSchema = z.object({
  objective: z.enum(["production", "water_productivity", "farm_income"]),
  crop_code: z.string(),
  period_label: z.string(),
  water_budget_pct: z.number(),
  min_equity_floor_pct: z.number(),
  max_district_cap_pct: z.number(),
  subsidy_budget_m_bdt: z.number(),
  total_baseline_water_mm3: z.number(),
  total_allocated_water_mm3: z.number(),
  total_baseline_production_t: z.number(),
  total_optimized_production_t: z.number(),
  production_delta_t: z.number(),
  production_delta_pct: z.number(),
  water_saved_mm3: z.number(),
  shadow_price_t_per_mm3: z.number(),
  districts_count: z.number().int(),
  allocations: z.array(districtAllocationItemSchema),
  data_nature: dataNatureSchema,
  is_hypothetical: z.boolean(),
  supports_causal_claims: z.boolean(),
  assumptions: z.array(z.string()),
});
export type ResourceOptimization = Schemas["ResourceOptimizationOut"];

export const sensitivityParameterSchema = z.object({
  parameter: z.string(),
  label: z.string(),
  unit: z.string(),
  low_input: z.number(),
  high_input: z.number(),
  oat_low_production_delta_pct: z.number(),
  oat_high_production_delta_pct: z.number(),
  oat_swing_pct: z.number(),
  spearman_rank_corr: z.number(),
  variance_share_pct: z.number(),
});

export const ensembleQuantileSchema = z.object({
  metric_code: z.string(),
  metric_label: z.string(),
  unit: z.string(),
  baseline: z.number(),
  p05: z.number(),
  p25: z.number(),
  p50: z.number(),
  p75: z.number(),
  p95: z.number(),
});

export const ensembleSensitivitySchema = z.object({
  scope_code: z.string(),
  scope_name_en: z.string(),
  crop_code: z.string(),
  crop_name_en: z.string(),
  n_samples: z.number().int(),
  seed: z.number().int(),
  parameters: z.array(sensitivityParameterSchema),
  quantiles: z.array(ensembleQuantileSchema),
  data_nature: dataNatureSchema,
  is_hypothetical: z.boolean(),
  supports_causal_claims: z.boolean(),
  methodology_note: z.string(),
});
export type EnsembleSensitivity = Schemas["EnsembleSensitivityOut"];

// --- Contract assertions (compile-time only) --------------------------------
type Equal<A, B> =
  (<T>() => T extends A ? 1 : 2) extends <T>() => T extends B ? 1 : 2 ? true : false;
type Expect<T extends true> = T;

export type ContractAssertions = [
  Expect<Equal<z.infer<typeof dataNatureSchema>, Schemas["DataNature"]>>,
  Expect<Equal<z.infer<typeof adminLevelSchema>, Schemas["AdminLevel"]>>,
  Expect<Equal<z.infer<typeof codeSystemSchema>, Schemas["CodeSystem"]>>,
  Expect<Equal<z.infer<typeof aliasTypeSchema>, Schemas["AliasType"]>>,
  Expect<Equal<z.infer<typeof publicationAudienceSchema>, Schemas["PublicationAudience"]>>,
  Expect<Equal<z.infer<typeof publicationStatusSchema>, Schemas["PublicationStatus"]>>,
  Expect<Equal<z.infer<typeof accessClassificationSchema>, Schemas["AccessClassification"]>>,
  Expect<Equal<z.infer<typeof layerKindSchema>, Schemas["LayerKind"]>>,
  Expect<Equal<z.infer<typeof layerTemporalTypeSchema>, Schemas["LayerTemporalType"]>>,
  Expect<Equal<z.infer<typeof layerCategorySchema>, Schemas["LayerCategory"]>>,
  Expect<Equal<z.infer<typeof licenseStatusSchema>, Schemas["LicenseStatus"]>>,
  Expect<Equal<z.infer<typeof ingestionStatusSchema>, Schemas["IngestionStatus"]>>,
  Expect<Equal<z.infer<typeof responseMetaSchema>, Schemas["ResponseMeta"]>>,
  Expect<Equal<z.infer<typeof pageMetaSchema>, Schemas["PageMeta"]>>,
  Expect<Equal<z.infer<typeof errorResponseSchema>, Schemas["ErrorResponse"]>>,
  Expect<Equal<z.infer<typeof readinessSchema>, Schemas["ReadinessOut"]>>,
  Expect<Equal<z.infer<typeof boundaryVersionSchema>, Schemas["BoundaryVersionOut"]>>,
  Expect<Equal<z.infer<typeof adminUnitSchema>, Schemas["AdminUnitOut"]>>,
  Expect<Equal<z.infer<typeof searchHitSchema>, Schemas["SearchHitOut"]>>,
  Expect<Equal<z.infer<typeof spatialLayerSchema>, Schemas["SpatialLayerOut"]>>,
  Expect<Equal<z.infer<typeof spatialLayerMetadataSchema>, Schemas["SpatialLayerMetadataOut"]>>,
  Expect<Equal<z.infer<typeof terrainStatusSchema>, Schemas["TerrainStatusOut"]>>,
  Expect<Equal<z.infer<typeof adminSummarySchema>, Schemas["AdminSummaryOut"]>>,
  Expect<Equal<z.infer<typeof sourceSchema>, Schemas["SourceOut"]>>,
  Expect<Equal<z.infer<typeof datasetSummarySchema>, Schemas["DatasetSummaryOut"]>>,
  Expect<Equal<z.infer<typeof datasetSchema>, Schemas["DatasetOut"]>>,
  Expect<
    Equal<
      z.infer<ReturnType<typeof pageEnvelope<typeof adminUnitSchema>>>,
      Schemas["PageEnvelope_AdminUnitOut_"]
    >
  >,
  Expect<
    Equal<z.infer<ReturnType<typeof envelope<typeof readinessSchema>>>, Schemas["Envelope_ReadinessOut_"]>
  >,
  Expect<Equal<z.infer<typeof systemMetricsSchema>, Schemas["SystemMetricsOut"]>>,
  Expect<Equal<z.infer<typeof driftSummarySchema>, Schemas["DriftSummaryOut"]>>,
  Expect<Equal<z.infer<typeof freshnessReportSchema>, Schemas["FreshnessReportOut"]>>,
  Expect<Equal<z.infer<typeof objectStorageStatusSchema>, Schemas["ObjectStorageStatusOut"]>>,
  Expect<Equal<z.infer<typeof alertsSummarySchema>, Schemas["AlertsSummaryOut"]>>,
  Expect<Equal<z.infer<typeof explainabilitySchema>, Schemas["ExplainabilityOut"]>>,
  Expect<Equal<z.infer<typeof timelineSeriesSchema>, Schemas["TimelineSeriesOut"]>>,
  Expect<Equal<z.infer<typeof resourceOptimizationSchema>, Schemas["ResourceOptimizationOut"]>>,
  Expect<Equal<z.infer<typeof ensembleSensitivitySchema>, Schemas["EnsembleSensitivityOut"]>>,
];

// --- Map metrics ---------------------------------------------------------------
export const mapMetricSchema = z.object({
  id: z.string(),
  label_en: z.string(),
  label_bn: z.string(),
  unit: z.string(),
  diverging: z.boolean(),
  levels: z.array(z.enum(["division", "district", "upazila"])),
  group: z.string(),
  data_nature: dataNatureSchema,
  dataset_slug: z.string(),
  citation: z.string().nullable(),
  note_en: z.string(),
  note_bn: z.string(),
  available_periods: z.array(z.string()),
});
export type MapMetric = Schemas["MapMetricOut"];

export const mapMetricCatalogueSchema = z.object({
  boundary_version: z.string(),
  metrics: z.array(mapMetricSchema),
});

export const mapMetricValuesSchema = z.object({
  metric_id: z.string(),
  boundary_version: z.string(),
  level: z.enum(["division", "district", "upazila"]),
  period: z.string().nullable(),
  available_periods: z.array(z.string()),
  unit: z.string(),
  data_nature: dataNatureSchema,
  dataset_slug: z.string(),
  citation: z.string().nullable(),
  is_demo: z.boolean(),
  values: z.record(z.string(), z.number().nullable()),
  null_reasons: z.record(z.string(), z.string()),
});
export type MapMetricValues = Schemas["MapMetricValuesOut"];

// --- Unit profiles -------------------------------------------------------------
export const profileItemSchema = z.object({
  id: z.string(),
  label_en: z.string(),
  label_bn: z.string(),
  value: z.union([z.number(), z.string()]).nullable(),
  unit: z.string().nullable(),
  period: z.string().nullable(),
  data_nature: dataNatureSchema.nullable(),
  dataset_slug: z.string().nullable(),
  note: z.string().nullable(),
  note_bn: z.string().nullable(),
  null_reason: z.string().nullable(),
});
export type ProfileItem = Schemas["ProfileItemOut"];

export const profileSectionSchema = z.object({
  items: z.array(profileItemSchema),
  series: z.array(
    z.object({
      id: z.string(),
      label_en: z.string(),
      label_bn: z.string(),
      unit: z.string(),
      data_nature: dataNatureSchema,
      dataset_slug: z.string(),
      points: z.array(z.object({ period: z.string(), value: z.number().nullable() })),
    }),
  ),
  null_reason: z.string().nullable(),
});
export type ProfileSection = Schemas["ProfileSectionOut"];
export type ProfileSeries = Schemas["ProfileSeriesOut"];

const districtSectionShape = {
  crops: profileSectionSchema,
  climate: profileSectionSchema,
  drought_heat: profileSectionSchema,
  flood: profileSectionSchema,
  soil: profileSectionSchema,
  prices: profileSectionSchema,
  alerts: z.object({ items: z.array(earlyWarningAlertSchema), null_reason: z.string().nullable() }),
  simulations: z.object({
    runs: z.array(
      z.object({
        run_id: z.number().int(),
        scenario_slug: z.string(),
        scenario_name: z.string(),
        crop_code: z.string(),
        target_period: z.string(),
        finished_at: z.string().nullable(),
      }),
    ),
    null_reason: z.string().nullable(),
  }),
};
export type DistrictSections = Schemas["DistrictSectionsOut"];

export const unitProfileSchema = z.object({
  ...districtSectionShape,
  boundary_version: z.string(),
  identity: adminUnitSchema.extend({ area: profileItemSchema }),
  hierarchy: z.array(
    z.object({
      level: z.enum(["division", "district", "upazila"]),
      code: z.string(),
      name_en: z.string(),
      name_bn: z.string().nullable(),
    }),
  ),
  landscape: profileSectionSchema,
  parent_district: z
    .object({
      code: z.string(),
      name_en: z.string(),
      name_bn: z.string().nullable(),
      sections: z.object(districtSectionShape),
    })
    .nullable(),
  sources: z.array(
    z.object({
      dataset_slug: z.string(),
      title: z.string(),
      citation: z.string().nullable(),
      license_name: z.string().nullable(),
      source_url: z.string().nullable(),
      data_nature: dataNatureSchema,
      is_demo: z.boolean(),
    }),
  ),
});
export type UnitProfile = Schemas["UnitProfileOut"];
export type ProfileSource = Schemas["ProfileSourceOut"];
