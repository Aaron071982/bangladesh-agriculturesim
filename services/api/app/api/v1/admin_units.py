from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from app.api.deps import Audience, DbSession, Limit, Offset
from app.domain import AdminLevel
from app.schemas.envelope import Envelope, ErrorResponse, PageEnvelope, PageMeta
from app.schemas.geography import (
    AdminSummaryOut,
    AdminUnitOut,
    BoundaryVersionOut,
    GeoJSONFeatureCollection,
)
from app.services import geography
from app.services.geography import UnitFilter
from app.services.http_cache import spatial_cache_headers

router = APIRouter(tags=["administrative geography"])

ERRORS: dict[int | str, dict[str, object]] = {
    400: {"model": ErrorResponse},
    401: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}

BoundaryVersionQ = Annotated[
    str | None,
    Query(
        alias="boundary_version",
        max_length=100,
        description="Boundary version code. Defaults to the version published for this deployment.",
    ),
]
CodeQ = Annotated[str | None, Query(max_length=32, pattern=r"^[A-Za-z0-9_.\-]+$")]
CodePath = Annotated[str, Path(max_length=32, pattern=r"^[A-Za-z0-9_.\-]+$")]


@router.get("/boundary-versions", response_model=Envelope[list[BoundaryVersionOut]])
def list_boundary_versions(
    db: DbSession, audience: Audience, response: Response
) -> Envelope[list[BoundaryVersionOut]]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=geography.list_boundary_versions(db, audience))


@router.get("/admin-units/summary", response_model=Envelope[AdminSummaryOut], responses=ERRORS)
def admin_summary(
    db: DbSession,
    audience: Audience,
    response: Response,
    boundary_version: BoundaryVersionQ = None,
) -> Envelope[AdminSummaryOut]:
    response.headers.update(spatial_cache_headers(audience))
    bv = geography.resolve_boundary_version(db, boundary_version, audience)
    return Envelope(data=geography.summary(db, bv, audience))


@router.get(
    "/admin-units/geojson",
    response_model=GeoJSONFeatureCollection,
    responses=ERRORS,
    summary="Boundaries as a GeoJSON FeatureCollection (for map layers)",
)
def admin_geojson(
    db: DbSession,
    audience: Audience,
    response: Response,
    level: AdminLevel | None = None,
    parent_code: CodeQ = None,
    simplify: Annotated[
        float, Query(ge=0, le=0.1, description="Simplification tolerance in degrees (EPSG:4326)")
    ] = 0.001,
    boundary_version: BoundaryVersionQ = None,
) -> GeoJSONFeatureCollection:
    """Returns a bare GeoJSON FeatureCollection (not enveloped) so map clients can consume it
    directly. Provenance is available via `boundary_version` on every feature."""
    response.headers.update(spatial_cache_headers(audience))
    bv = geography.resolve_boundary_version(db, boundary_version, audience)
    return geography.geojson(db, bv, UnitFilter(level=level, parent_code=parent_code), simplify)


@router.get("/admin-units", response_model=PageEnvelope[AdminUnitOut], responses=ERRORS)
def list_admin_units(
    db: DbSession,
    audience: Audience,
    response: Response,
    limit: Limit = 100,
    offset: Offset = 0,
    level: AdminLevel | None = None,
    parent_code: CodeQ = None,
    q: Annotated[
        str | None, Query(min_length=1, max_length=100, description="Name, alias or code search")
    ] = None,
    boundary_version: BoundaryVersionQ = None,
) -> PageEnvelope[AdminUnitOut]:
    response.headers.update(spatial_cache_headers(audience))
    bv = geography.resolve_boundary_version(db, boundary_version, audience)
    items, total = geography.list_units(
        db, bv, UnitFilter(level=level, parent_code=parent_code, search=q), limit, offset
    )
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.get("/admin-units/{code}", response_model=Envelope[AdminUnitOut], responses=ERRORS)
def get_admin_unit(
    db: DbSession,
    audience: Audience,
    response: Response,
    code: CodePath,
    boundary_version: BoundaryVersionQ = None,
) -> Envelope[AdminUnitOut]:
    response.headers.update(spatial_cache_headers(audience))
    bv = geography.resolve_boundary_version(db, boundary_version, audience)
    return Envelope(data=geography.get_unit(db, bv, code))


@router.get(
    "/admin-units/{code}/children", response_model=PageEnvelope[AdminUnitOut], responses=ERRORS
)
def list_children(
    db: DbSession,
    audience: Audience,
    response: Response,
    code: CodePath,
    limit: Limit = 100,
    offset: Offset = 0,
    boundary_version: BoundaryVersionQ = None,
) -> PageEnvelope[AdminUnitOut]:
    response.headers.update(spatial_cache_headers(audience))
    bv = geography.resolve_boundary_version(db, boundary_version, audience)
    items, total = geography.list_units(db, bv, UnitFilter(parent_code=code), limit, offset)
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.get(
    "/admin-units/{code}/geometry",
    response_model=GeoJSONFeatureCollection,
    responses=ERRORS,
    summary="One unit as a GeoJSON FeatureCollection",
)
def admin_unit_geometry(
    db: DbSession,
    audience: Audience,
    response: Response,
    code: CodePath,
    simplify: Annotated[
        float, Query(ge=0, le=0.1, description="Simplification tolerance in degrees (EPSG:4326)")
    ] = 0.0,
    boundary_version: BoundaryVersionQ = None,
) -> GeoJSONFeatureCollection:
    response.headers.update(spatial_cache_headers(audience))
    bv = geography.resolve_boundary_version(db, boundary_version, audience)
    return geography.unit_geometry(db, bv, code, simplify)
