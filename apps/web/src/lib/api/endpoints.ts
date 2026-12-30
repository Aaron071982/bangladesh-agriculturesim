import "server-only";

import { apiGet } from "./client";
import {
  adminSummarySchema,
  adminUnitSchema,
  boundaryVersionSchema,
  cropSchema,
  cropSummarySchema,
  datasetSchema,
  datasetSummarySchema,
  districtReportSchema,
  driftSummarySchema,
  economicsSummarySchema,
  envelope,
  foodBalanceSummarySchema,
  freshnessReportSchema,
  modelVersionSchema,
  objectStorageStatusSchema,
  pageEnvelope,
  priceForecastSuiteSchema,
  readinessSchema,
  scenarioSummarySchema,
  searchHitSchema,
  simulationRunSchema,
  spatialLayerMetadataSchema,
  spatialLayerSchema,
  systemMetricsSchema,
  waterSummarySchema,
  type AdminLevel,
} from "./schemas";

const qs = (params: Record<string, string | number | boolean | undefined>): string => {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined) as [string, string][];
  return entries.length ? `?${new URLSearchParams(entries.map(([k, v]) => [k, String(v)]))}` : "";
};

export const getReadiness = () => apiGet("/health/ready", envelope(readinessSchema));

export const getAdminSummary = () => apiGet("/admin-units/summary", envelope(adminSummarySchema));

export const getBoundaryVersions = () =>
  apiGet("/boundary-versions", envelope(boundaryVersionSchema.array()));

export const listAdminUnits = (p: { level?: AdminLevel; parentCode?: string; limit?: number }) =>
  apiGet(
    `/admin-units${qs({ level: p.level, parent_code: p.parentCode, limit: p.limit ?? 500 })}`,
    pageEnvelope(adminUnitSchema),
  );

export const getAdminUnit = (code: string, boundaryVersion?: string) =>
  apiGet(
    `/admin-units/${encodeURIComponent(code)}${qs({ boundary_version: boundaryVersion })}`,
    envelope(adminUnitSchema),
  );

export const listAdminChildren = (code: string, p?: { limit?: number; boundaryVersion?: string }) =>
  apiGet(
    `/admin-units/${encodeURIComponent(code)}/children${qs({
      limit: p?.limit ?? 500,
      boundary_version: p?.boundaryVersion,
    })}`,
    pageEnvelope(adminUnitSchema),
  );

export const listSpatialLayers = () => apiGet("/spatial/layers", envelope(spatialLayerSchema.array()));

export const getSpatialLayerMetadata = (slug: string) =>
  apiGet(`/spatial/layers/${encodeURIComponent(slug)}/metadata`, envelope(spatialLayerMetadataSchema));

export const searchAdminUnits = (q: string, p?: { limit?: number; boundaryVersion?: string }) =>
  apiGet(
    `/spatial/admin/search${qs({ q, limit: p?.limit ?? 20, boundary_version: p?.boundaryVersion })}`,
    pageEnvelope(searchHitSchema),
  );

export const listDatasets = () => apiGet("/datasets?limit=500", pageEnvelope(datasetSummarySchema));

export const getDataset = (slug: string) =>
  apiGet(`/datasets/${encodeURIComponent(slug)}`, envelope(datasetSchema));

export const listCrops = () => apiGet("/crops", envelope(cropSchema.array()));

export const getCropSummary = () => apiGet("/crops/summary", envelope(cropSummarySchema));

export const listForecastModels = () =>
  apiGet("/forecasts/models", envelope(modelVersionSchema.array()));

export const getDistrictReport = (code: string) =>
  apiGet(`/reports/district/${encodeURIComponent(code)}`, envelope(districtReportSchema));

export const getEconomicsSummary = () =>
  apiGet("/economics/summary", envelope(economicsSummarySchema));

export const getPriceForecasts = () =>
  apiGet("/economics/forecasts", envelope(priceForecastSuiteSchema));

export const getWaterSummary = () => apiGet("/water/summary", envelope(waterSummarySchema));

export const getFoodBalanceSummary = () =>
  apiGet("/food-balance/summary", envelope(foodBalanceSummarySchema));

export const listScenarios = () =>
  apiGet("/scenarios?limit=50", pageEnvelope(scenarioSummarySchema));

export const getSimulationRun = (runId: number) =>
  apiGet(`/scenarios/runs/${runId}`, envelope(simulationRunSchema));

export const getSystemMetrics = () =>
  apiGet("/system/metrics", envelope(systemMetricsSchema));

export const getForecastDrift = () =>
  apiGet("/forecasts/drift", envelope(driftSummarySchema));

export const getSystemFreshness = () =>
  apiGet("/system/freshness", envelope(freshnessReportSchema));

export const getSystemStorage = () =>
  apiGet("/system/storage", envelope(objectStorageStatusSchema));
