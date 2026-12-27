"""Built-in map layer definitions, synchronised into `spatial_layers`.

A definition describes what a layer *is* (name, legend, intended use, limitations). Whether it
can be shown is decided separately by its publications and the deployment audience; planned and
restricted layers are listed so users can see what exists and why it is unavailable.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import SpatialLayer
from app.domain import AccessClassification, LayerCategory, LayerKind, LayerTemporalType

AGENCY_APPROVAL = (
    "Requires a data-sharing agreement with the custodian agency. The platform does not scrape, "
    "reconstruct or redistribute these data."
)

# ESA WorldCover v200 classes: original codes and the colours from the product documentation.
WORLDCOVER_LEGEND: list[dict[str, Any]] = [
    {"value": 10, "label": "Tree cover", "color": "#006400"},
    {"value": 20, "label": "Shrubland", "color": "#ffbb22"},
    {"value": 30, "label": "Grassland", "color": "#ffff4c"},
    {"value": 40, "label": "Cropland", "color": "#f096ff"},
    {"value": 50, "label": "Built-up", "color": "#fa0000"},
    {"value": 60, "label": "Bare / sparse vegetation", "color": "#b4b4b4"},
    {"value": 70, "label": "Snow and ice", "color": "#f0f0f0"},
    {"value": 80, "label": "Permanent water bodies", "color": "#0064c8"},
    {"value": 90, "label": "Herbaceous wetland", "color": "#0096a0"},
    {"value": 95, "label": "Mangroves", "color": "#00cf75"},
    {"value": 100, "label": "Moss and lichen", "color": "#fae6a0"},
]


@dataclass(frozen=True)
class LayerDefinition:
    slug: str
    name: str
    kind: LayerKind
    category: LayerCategory
    description: str
    intended_use: str
    limitations: str
    planned_source: str | None = None
    access_classification: AccessClassification = AccessClassification.OPEN
    legend: list[dict[str, Any]] | None = None
    style: dict[str, Any] = field(default_factory=dict)
    default_visible: bool = False
    default_opacity: float = 1.0
    min_zoom: int = 0
    max_zoom: int = 22
    sort_order: int = 100
    supports_3d: bool = True
    temporal_type: LayerTemporalType = LayerTemporalType.STATIC
    reference_date: date | None = None
    observation_start: date | None = None
    observation_end: date | None = None
    update_frequency: str | None = None


LAYERS: tuple[LayerDefinition, ...] = (
    LayerDefinition(
        slug="basemap",
        name="Basemap",
        kind=LayerKind.BASEMAP,
        category=LayerCategory.BASEMAP,
        description="Reference basemap (roads, places, water) from OpenStreetMap data.",
        intended_use="Visual orientation only.",
        limitations="OpenStreetMap is crowd-sourced; completeness varies. Not an official map.",
        planned_source="Protomaps PMTiles extract of OpenStreetMap (ODbL)",
        default_visible=True,
        sort_order=0,
    ),
    LayerDefinition(
        slug="admin-boundaries",
        name="Administrative boundaries",
        kind=LayerKind.VECTOR,
        category=LayerCategory.ADMINISTRATIVE,
        description="Division, district and upazila / city corporation boundaries.",
        intended_use="Navigation, selection and aggregation units for analysis.",
        limitations=(
            "Boundaries are a published administrative dataset, not a legal survey. They are not "
            "government-certified by this platform. Low zooms show simplified outlines."
        ),
        legend=[
            {"label": "Division", "color": "#1f2937", "width": 2.0},
            {"label": "District", "color": "#4b5563", "width": 1.2},
            {"label": "Upazila / city corporation", "color": "#9ca3af", "width": 0.6},
        ],
        style={"fill": "#0f766e", "fill_opacity": 0.08, "selected": "#f59e0b"},
        default_visible=True,
        sort_order=90,
    ),
    LayerDefinition(
        slug="rivers",
        name="Rivers (HydroRIVERS)",
        kind=LayerKind.VECTOR,
        category=LayerCategory.HYDROLOGY,
        description="Modelled river network derived from a 15 arc-second DEM.",
        intended_use="Regional context for drainage patterns.",
        limitations=(
            "Derived from elevation data, not surveyed channels; positions can be offset by "
            "hundreds of metres and braided/tidal channels are simplified. Not an engineering-"
            "grade hydraulic network."
        ),
        planned_source="WWF HydroSHEDS HydroRIVERS v1.0",
        legend=[{"label": "River (width by discharge class)", "color": "#2563eb"}],
        sort_order=60,
        temporal_type=LayerTemporalType.STATIC,
        update_frequency="static baseline; not a live gauge network",
    ),
    LayerDefinition(
        slug="land-cover",
        name="Land cover (ESA WorldCover 2021)",
        kind=LayerKind.RASTER,
        category=LayerCategory.LAND_COVER,
        description="10 m global land cover classification for 2021 (11 classes).",
        intended_use="Broad land-cover context.",
        limitations=(
            "'Cropland' is a general class; it is not a verified rice-field map. Global product "
            "with regional accuracy that varies; mixed pixels at field edges."
        ),
        planned_source="ESA WorldCover 10 m 2021 v200 (CC BY 4.0)",
        legend=WORLDCOVER_LEGEND,
        default_opacity=0.7,
        sort_order=30,
        supports_3d=True,
        temporal_type=LayerTemporalType.REFERENCE_YEAR,
        reference_date=date(2021, 12, 31),
        observation_start=date(2021, 1, 1),
        observation_end=date(2021, 12, 31),
        update_frequency="single 2021 reference product; not a seasonal crop map",
    ),
    LayerDefinition(
        slug="hillshade",
        name="Hillshade",
        kind=LayerKind.RASTER,
        category=LayerCategory.TERRAIN,
        description="Shaded relief computed from the terrain model.",
        intended_use="Visual impression of relief.",
        limitations="Visualisation only; not a measurement.",
        planned_source="Derived from Copernicus DEM GLO-30",
        default_opacity=0.5,
        sort_order=20,
        supports_3d=False,
    ),
    LayerDefinition(
        slug="terrain",
        name="Terrain (3D)",
        kind=LayerKind.TERRAIN,
        category=LayerCategory.TERRAIN,
        description="Surface elevation used to shape the 3D globe.",
        intended_use="Geographical visualisation in 3D mode.",
        limitations=(
            "Copernicus DEM GLO-30 is a digital surface model, not bare-earth terrain. "
            "Published pilot heights are WGS84 ellipsoidal after EGM2008 + N. "
            "It is not survey-grade, not flood-depth, not irrigation engineering, not drainage "
            "design, and not river bathymetry. When unpublished, the viewer uses an explicit "
            "WGS84 ellipsoid fallback — not a visually similar fake DEM."
        ),
        planned_source="Copernicus DEM GLO-30 (surface model; ellipsoidal after EGM2008)",
        sort_order=10,
    ),
    LayerDefinition(
        slug="agro-ecological-zones",
        name="Agro-ecological zones (BARC)",
        kind=LayerKind.VECTOR,
        category=LayerCategory.AGRICULTURE,
        description="Agro-ecological zones of Bangladesh.",
        intended_use="Future agricultural suitability analysis.",
        limitations=AGENCY_APPROVAL,
        planned_source="Bangladesh Agricultural Research Council (BARC)",
        access_classification=AccessClassification.RESTRICTED,
        sort_order=200,
    ),
    LayerDefinition(
        slug="soil",
        name="Soil (SRDI)",
        kind=LayerKind.VECTOR,
        category=LayerCategory.SOIL,
        description="Soil resource data.",
        intended_use="Future soil and crop suitability analysis.",
        limitations=AGENCY_APPROVAL,
        planned_source="Soil Resource Development Institute (SRDI)",
        access_classification=AccessClassification.RESTRICTED,
        sort_order=210,
    ),
    LayerDefinition(
        slug="soil-salinity",
        name="Soil salinity (SRDI)",
        kind=LayerKind.VECTOR,
        category=LayerCategory.SOIL,
        description="Soil salinity survey data for coastal areas.",
        intended_use="Future salinity impact analysis.",
        limitations=AGENCY_APPROVAL,
        planned_source="Soil Resource Development Institute (SRDI)",
        access_classification=AccessClassification.RESTRICTED,
        sort_order=220,
    ),
    LayerDefinition(
        slug="water-monitoring",
        name="Water level and flood monitoring (BWDB)",
        kind=LayerKind.VECTOR,
        category=LayerCategory.WATER,
        description="River gauge stations and flood monitoring data.",
        intended_use="Future hydrological context.",
        limitations=AGENCY_APPROVAL,
        planned_source="Bangladesh Water Development Board (BWDB) / FFWC",
        access_classification=AccessClassification.RESTRICTED,
        sort_order=230,
    ),
    LayerDefinition(
        slug="irrigation",
        name="Irrigation infrastructure (BADC)",
        kind=LayerKind.VECTOR,
        category=LayerCategory.AGRICULTURE,
        description="Minor irrigation infrastructure.",
        intended_use="Future irrigation analysis.",
        limitations=AGENCY_APPROVAL,
        planned_source="Bangladesh Agricultural Development Corporation (BADC)",
        access_classification=AccessClassification.RESTRICTED,
        sort_order=240,
    ),
)

LAYERS_BY_SLUG = {d.slug: d for d in LAYERS}


def sync_layers(session: Session) -> dict[str, SpatialLayer]:
    """Create or update the built-in layers. Publications and dataset links are untouched."""
    existing = {layer.slug: layer for layer in session.scalars(select(SpatialLayer)).all()}
    for d in LAYERS:
        layer = existing.get(d.slug)
        if layer is None:
            layer = SpatialLayer(slug=d.slug)
            session.add(layer)
            existing[d.slug] = layer
        layer.name = d.name
        layer.kind = d.kind
        layer.category = d.category
        layer.description = d.description
        layer.intended_use = d.intended_use
        layer.limitations = d.limitations
        layer.planned_source = d.planned_source
        layer.access_classification = d.access_classification
        layer.legend = d.legend
        layer.style = d.style or None
        layer.default_visible = d.default_visible
        layer.default_opacity = d.default_opacity
        layer.min_zoom = d.min_zoom
        layer.max_zoom = d.max_zoom
        layer.sort_order = d.sort_order
        layer.supports_3d = d.supports_3d
        layer.temporal_type = d.temporal_type
        layer.reference_date = d.reference_date
        layer.observation_start = d.observation_start
        layer.observation_end = d.observation_end
        layer.update_frequency = d.update_frequency
        if d.temporal_type is not LayerTemporalType.TIME_SERIES:
            layer.available_timestamps = None
    session.flush()
    return existing


def get_layer(session: Session, slug: str) -> SpatialLayer:
    layer = session.scalars(select(SpatialLayer).where(SpatialLayer.slug == slug)).one_or_none()
    if layer is None:
        layer = sync_layers(session)[slug]
    return layer
