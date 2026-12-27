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
];
