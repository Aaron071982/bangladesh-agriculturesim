from typing import Annotated

from fastapi import APIRouter, Header, Path, Query, Response

from app.api.deps import AppSettings, Audience, DbSession, Limit
from app.api.v1.admin_units import ERRORS, BoundaryVersionQ
from app.config import get_settings
from app.domain import AdminLevel
from app.etl.terrain_national import national_terrain_coverage
from app.schemas.envelope import Envelope, PageEnvelope, PageMeta
from app.schemas.spatial import (
    NationalTerrainCoverageOut,
    SearchHitOut,
    SpatialLayerCoverageOut,
    SpatialLayerLegendOut,
    SpatialLayerMetadataOut,
    SpatialLayerOut,
    SpatialLayerProvenanceOut,
    TerrainStatusOut,
)
from app.services import basemap, geography, raster_tiles, spatial, terrain, tiles
from app.services.basemap import PMTILES_MEDIA_TYPE
from app.services.http_cache import spatial_cache_headers
from app.services.raster_tiles import PNG_MEDIA_TYPE, RASTER_MAX_ZOOM
from app.services.tiles import MVT_MEDIA_TYPE, TileRef

router = APIRouter(tags=["spatial"])

LayerSlug = Annotated[str, Path(max_length=100, pattern=r"^[a-z0-9][a-z0-9-]*$")]
TileVersion = Annotated[str, Path(max_length=100, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")]


@router.get("/spatial/layers", response_model=Envelope[list[SpatialLayerOut]])
def list_layers(
    db: DbSession, audience: Audience, response: Response
) -> Envelope[list[SpatialLayerOut]]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=spatial.list_layers(db, audience))


@router.get("/spatial/layers/{slug}", response_model=Envelope[SpatialLayerOut], responses=ERRORS)
def get_layer(
    db: DbSession, audience: Audience, response: Response, slug: LayerSlug
) -> Envelope[SpatialLayerOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=spatial.get_layer(db, slug, audience))


@router.get(
    "/spatial/layers/{slug}/metadata",
    response_model=Envelope[SpatialLayerMetadataOut],
    responses=ERRORS,
)
def get_layer_metadata(
    db: DbSession, audience: Audience, response: Response, slug: LayerSlug
) -> Envelope[SpatialLayerMetadataOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=spatial.get_layer_metadata(db, slug, audience))


@router.get(
    "/spatial/layers/{slug}/legend",
    response_model=Envelope[SpatialLayerLegendOut],
    responses=ERRORS,
)
def get_layer_legend(
    db: DbSession, audience: Audience, response: Response, slug: LayerSlug
) -> Envelope[SpatialLayerLegendOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=spatial.get_layer_legend(db, slug, audience))


@router.get(
    "/spatial/layers/{slug}/coverage",
    response_model=Envelope[SpatialLayerCoverageOut],
    responses=ERRORS,
)
def get_layer_coverage(
    db: DbSession, audience: Audience, response: Response, slug: LayerSlug
) -> Envelope[SpatialLayerCoverageOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=spatial.get_layer_coverage(db, slug, audience))


@router.get(
    "/spatial/layers/{slug}/provenance",
    response_model=Envelope[SpatialLayerProvenanceOut],
    responses=ERRORS,
)
def get_layer_provenance(
    db: DbSession, audience: Audience, response: Response, slug: LayerSlug
) -> Envelope[SpatialLayerProvenanceOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=spatial.get_layer_provenance(db, slug, audience))


@router.get("/spatial/terrain", response_model=Envelope[SpatialLayerOut])
def terrain_layer(
    db: DbSession, audience: Audience, response: Response
) -> Envelope[SpatialLayerOut]:
    """Terrain layer descriptor. Unpublished DEM is not implied to exist."""
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=spatial.get_layer(db, "terrain", audience))


@router.get("/spatial/terrain/status", response_model=Envelope[TerrainStatusOut])
def terrain_status(
    db: DbSession, audience: Audience, response: Response
) -> Envelope[TerrainStatusOut]:
    """Renderer-facing surface kind: ellipsoid, preview, or DEM. Never a silent fake."""
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=terrain.terrain_status(db, audience))


@router.get(
    "/spatial/terrain/national-status",
    response_model=Envelope[NationalTerrainCoverageOut],
    responses=ERRORS,
    summary="Stage 2D-D nationwide 27-cell 3D terrain acquisition & coverage status",
)
def terrain_national_status(
    audience: Audience, settings: AppSettings, response: Response
) -> Envelope[NationalTerrainCoverageOut]:
    """Report authoritative 27-cell Bangladesh DEM coverage and explicit CDSE/legal blockers."""
    response.headers.update(spatial_cache_headers(audience))
    raw = national_terrain_coverage(settings.resolved_data_root(), settings)
    return Envelope(data=NationalTerrainCoverageOut.model_validate(raw))


@router.get(
    "/spatial/terrain/{version}/layer.json",
    responses={
        **ERRORS,
        200: {"content": {"application/json": {}}, "description": "Cesium layer.json"},
    },
    response_class=Response,
)
def terrain_layer_json(db: DbSession, audience: Audience, version: TileVersion) -> Response:
    body = terrain.read_layer_json(db, version, audience, get_settings().data_root)
    headers = spatial_cache_headers(audience)
    headers["X-Tile-Layer"] = "terrain"
    headers["X-Tile-Version"] = version
    return Response(content=body, media_type="application/json", headers=headers)


@router.get(
    "/spatial/terrain/{version}/{z}/{x}/{y}.terrain",
    responses={
        **ERRORS,
        200: {
            "content": {"application/octet-stream": {}},
            "description": "Cesium heightmap-1.0 tile (65x65 Uint16 + child and water masks)",
        },
    },
    response_class=Response,
)
def terrain_tile(
    db: DbSession,
    audience: Audience,
    version: TileVersion,
    z: Annotated[int, Path(ge=0, le=16)],
    x: Annotated[int, Path(ge=0)],
    y: Annotated[int, Path(ge=0)],
) -> Response:
    body = terrain.read_terrain_tile(
        db,
        version=version,
        z=z,
        x=x,
        y=y,
        audience=audience,
        data_root=get_settings().data_root,
    )
    headers = spatial_cache_headers(audience)
    headers["X-Tile-Layer"] = "terrain"
    headers["X-Tile-Version"] = version
    return Response(content=body, media_type="application/octet-stream", headers=headers)


@router.get("/spatial/admin/search", response_model=PageEnvelope[SearchHitOut], responses=ERRORS)
def search_admin(
    db: DbSession,
    audience: Audience,
    response: Response,
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Limit = 20,
    boundary_version: BoundaryVersionQ = None,
) -> PageEnvelope[SearchHitOut]:
    response.headers.update(spatial_cache_headers(audience))
    bv = geography.resolve_boundary_version(db, boundary_version, audience)
    cap = min(limit, 50)
    hits = geography.search_units(db, bv, q, cap)
    return PageEnvelope(data=hits, meta=PageMeta(total=len(hits), limit=cap, offset=0))


@router.get(
    "/spatial/tiles/{layer_id}/{version}/{z}/{x}/{y}",
    responses={
        **ERRORS,
        200: {"content": {MVT_MEDIA_TYPE: {}}, "description": "Mapbox Vector Tile"},
    },
    response_class=Response,
)
def get_tile(
    db: DbSession,
    audience: Audience,
    layer_id: LayerSlug,
    version: TileVersion,
    z: Annotated[int, Path(ge=0, le=14)],
    x: Annotated[int, Path(ge=0)],
    y: Annotated[int, Path(ge=0)],
    level: Annotated[
        AdminLevel | None,
        Query(description="Return only this administrative level (admin-boundaries tiles only)."),
    ] = None,
) -> Response:
    result = tiles.render_tile(
        db, TileRef(layer_slug=layer_id, version=version, z=z, x=x, y=y, level=level), audience
    )
    headers = spatial_cache_headers(audience, immutable=result.immutable)
    headers["X-Tile-Layer"] = result.layer_slug
    headers["X-Tile-Version"] = result.version
    return Response(content=result.body, media_type=MVT_MEDIA_TYPE, headers=headers)


@router.get(
    "/spatial/raster/{layer_id}/{version}/{z}/{x}/{y}.png",
    responses={
        **ERRORS,
        200: {"content": {PNG_MEDIA_TYPE: {}}, "description": "PNG raster tile"},
    },
    response_class=Response,
)
def get_raster_tile(
    db: DbSession,
    audience: Audience,
    layer_id: LayerSlug,
    version: TileVersion,
    z: Annotated[int, Path(ge=0, le=RASTER_MAX_ZOOM)],
    x: Annotated[int, Path(ge=0)],
    y: Annotated[int, Path(ge=0)],
) -> Response:
    result = raster_tiles.render_raster_tile(
        db, TileRef(layer_slug=layer_id, version=version, z=z, x=x, y=y), audience
    )
    headers = spatial_cache_headers(audience, immutable=result.immutable)
    headers["X-Tile-Layer"] = result.layer_slug
    headers["X-Tile-Version"] = result.version
    return Response(content=result.body, media_type=PNG_MEDIA_TYPE, headers=headers)


@router.get(
    "/spatial/basemap/{version}/tiles.pmtiles",
    responses={
        **ERRORS,
        200: {"content": {PMTILES_MEDIA_TYPE: {}}, "description": "PMTiles archive"},
        206: {"content": {PMTILES_MEDIA_TYPE: {}}, "description": "PMTiles byte range"},
    },
    response_class=Response,
)
def get_basemap_pmtiles(
    db: DbSession,
    audience: Audience,
    version: TileVersion,
    range_header: Annotated[str | None, Header(alias="Range")] = None,
) -> Response:
    sl = basemap.read_pmtiles_range(
        db, version=version, audience=audience, range_header=range_header, head_only=False
    )
    headers = spatial_cache_headers(audience, immutable=sl.immutable)
    headers["Accept-Ranges"] = "bytes"
    headers["ETag"] = sl.etag
    headers["Content-Length"] = str(len(sl.body))
    if sl.status_code == 206:
        headers["Content-Range"] = f"bytes {sl.start}-{sl.end}/{sl.total_size}"
    return Response(
        content=sl.body,
        status_code=sl.status_code,
        media_type=PMTILES_MEDIA_TYPE,
        headers=headers,
    )


@router.head(
    "/spatial/basemap/{version}/tiles.pmtiles",
    responses={**ERRORS, 200: {"description": "PMTiles archive metadata"}},
    response_class=Response,
)
def head_basemap_pmtiles(
    db: DbSession,
    audience: Audience,
    version: TileVersion,
) -> Response:
    sl = basemap.read_pmtiles_range(
        db, version=version, audience=audience, range_header=None, head_only=True
    )
    headers = spatial_cache_headers(audience, immutable=sl.immutable)
    headers["Accept-Ranges"] = "bytes"
    headers["ETag"] = sl.etag
    headers["Content-Length"] = str(sl.total_size)
    return Response(
        content=b"",
        status_code=200,
        media_type=PMTILES_MEDIA_TYPE,
        headers=headers,
    )
