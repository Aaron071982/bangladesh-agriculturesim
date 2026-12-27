from datetime import date
from typing import Any, Literal

from pydantic import ConfigDict, Field

from app.domain import AdminLevel, AliasType, CodeSystem
from app.schemas.base import ApiModel
from app.schemas.envelope import ResponseMeta


class BoundaryVersionOut(ApiModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    description: str | None
    dataset_slug: str
    valid_from: date | None
    valid_to: date | None
    is_default: bool
    is_demo: bool


class AdminUnitRef(ApiModel):
    code: str
    name_en: str
    level: AdminLevel


class AdminCodeOut(ApiModel):
    system: CodeSystem
    code: str
    is_primary: bool


class AdminAliasOut(ApiModel):
    name: str
    lang: str
    alias_type: AliasType


class AdminUnitOut(ApiModel):
    code: str
    name_en: str
    name_bn: str | None
    name_bn_available: bool = Field(
        description="False when the source did not supply a Bangla name; none are generated"
    )
    level: AdminLevel
    parent: AdminUnitRef | None
    boundary_version: str
    has_geometry: bool
    children_count: int = Field(ge=0)
    is_demo: bool = Field(description="True if this record comes from a synthetic DEMO dataset")
    entity_id: int | None
    bbox: list[float] | None = Field(
        default=None, description="[west, south, east, north] in EPSG:4326 degrees"
    )
    centroid: list[float] | None = Field(
        default=None, description="Point-on-surface [longitude, latitude] in EPSG:4326"
    )
    codes: list[AdminCodeOut]
    aliases: list[AdminAliasOut]


class AdminLevelCount(ApiModel):
    level: AdminLevel
    count: int = Field(ge=0)


class AdminSummaryOut(ApiModel):
    boundary_version: BoundaryVersionOut
    counts: list[AdminLevelCount]


class GeoJSONFeature(ApiModel):
    type: Literal["Feature"] = "Feature"
    id: str
    geometry: dict[str, Any] | None
    properties: dict[str, Any]


class GeoJSONMeta(ResponseMeta):
    boundary_version: str
    dataset_slug: str
    is_demo: bool
    simplify_tolerance_deg: float


class GeoJSONFeatureCollection(ApiModel):
    """RFC 7946 FeatureCollection. `meta` is a permitted foreign member carrying provenance."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[GeoJSONFeature]
    meta: GeoJSONMeta
