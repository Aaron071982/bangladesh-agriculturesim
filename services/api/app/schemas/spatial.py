"""Spatial layer, search and tile-adjacent response models."""

from datetime import date
from typing import Any, Literal

from pydantic import Field

from app.domain import (
    AccessClassification,
    AdminLevel,
    LayerCategory,
    LayerKind,
    LayerTemporalType,
    PublicationAudience,
    PublicationStatus,
)
from app.schemas.base import ApiModel
from app.schemas.geography import AdminUnitRef


class SearchHitOut(ApiModel):
    code: str
    name_en: str
    name_bn: str | None
    name_bn_available: bool
    level: AdminLevel
    parent: AdminUnitRef | None
    boundary_version: str
    matched_on: Literal["name_en", "alias", "code", "parent"]
    matched_value: str
    is_demo: bool


class LayerPublicationOut(ApiModel):
    version: str
    audience: PublicationAudience
    status: PublicationStatus
    boundary_version: str | None
    tile_template: str | None = Field(
        default=None,
        description="URL template with {z}/{x}/{y} relative to /api/v1, when tiles are served",
    )


class SpatialLayerOut(ApiModel):
    slug: str
    name: str
    description: str | None
    kind: LayerKind
    category: LayerCategory
    available: bool
    availability: Literal["served", "planned", "restricted", "unpublished"]
    visibility_default: bool
    opacity_default: float
    legend: list[dict[str, Any]] | None
    intended_use: str | None
    limitations: str | None
    attribution: str | None
    planned_source: str | None
    access_classification: AccessClassification
    dataset_slug: str | None
    is_demo: bool
    publication: LayerPublicationOut | None
    min_zoom: int
    max_zoom: int
    supports_3d: bool
    sort_order: int
    temporal_type: LayerTemporalType
    reference_date: date | None = None
    observation_start: date | None = None
    observation_end: date | None = None
    update_frequency: str | None = None
    available_timestamps: list[str] | None = None


class SpatialLayerMetadataOut(SpatialLayerOut):
    source_publisher: str | None
    source_organization: str | None
    source_url: str | None
    license_name: str | None
    license_url: str | None
    license_status: str | None
    retrieved_at: str | None
    publication_date: date | None
    checksum_sha256: str | None
    crs: str | None
    processing_version: str | None
    geographic_coverage: str | None
    temporal_start: date | None
    temporal_end: date | None
    commercial_use: str | None
    redistribution: str | None
    quality_status: str | None
    government_certified: bool = Field(
        description="Always false unless a steward granted that milestone; never inferred"
    )
    processing_history: dict[str, Any] | None = None
    class_histogram: dict[str, int] | None = None
    raster_resolution: str | None = None
    feature_count: int | None = None
    clip_boundary_version: str | None = None


class SpatialLayerLegendOut(ApiModel):
    slug: str
    items: list[dict[str, Any]]
    classification_scheme: str | None = None
    notice: str | None = None


class SpatialLayerCoverageOut(ApiModel):
    slug: str
    bbox: list[float] | None = Field(
        default=None, description="[west, south, east, north] EPSG:4326"
    )
    crs: str | None = None
    geographic_coverage: str | None = None
    clip_boundary_version: str | None = None


class TerrainStatusOut(ApiModel):
    slug: str = "terrain"
    surface: Literal["ellipsoid", "preview", "dem", "restricted", "missing"]
    available: bool
    is_preview: bool = False
    provider_url: str | None = None
    version: str | None = None
    vertical_datum: str | None = None
    resolution: str | None = None
    coverage: str | None = None
    attribution: str | None = None
    limitations: str | None = None
    quality_status: str | None = None
    publication_status: str | None = None
    scientific_limitations: str


class NationalTerrainCellOut(ApiModel):
    grid_id: str
    product_id: str
    edition: str
    land_km2: float
    content_length: int
    acquired_on_disk: bool
    md5: str


class NationalTerrainCoverageOut(ApiModel):
    status: str
    edition: str
    immutable_pilot_release: str
    total_catalogue_cells: int
    total_land_cells: int
    acquired_land_cells: int
    missing_land_cells: int
    total_land_km2: float
    acquired_land_km2: float
    coverage_pct: float
    missing_download_bytes: int
    cdse_credentials_configured: bool
    blockers: list[str]
    cells: list[NationalTerrainCellOut]


class SpatialLayerProvenanceOut(ApiModel):
    slug: str
    dataset_slug: str | None
    source_url: str | None
    license_name: str | None
    license_url: str | None
    attribution: str | None
    checksum_sha256: str | None
    processing_version: str | None
    processing_history: dict[str, Any] | None = None
    government_certified: bool
    redistribution: str | None
    commercial_use: str | None
    intended_use: str | None
    prohibited_use: str | None
    limitations: str | None
