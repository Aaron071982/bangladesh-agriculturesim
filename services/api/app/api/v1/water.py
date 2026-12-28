"""Read-only Phase 5 Water, Drought, Flood Exposure & Soil routes (WATER-01..03, ENV, LAND)."""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import Audience, DbSession, Limit, Offset
from app.api.v1.admin_units import ERRORS, BoundaryVersionQ, CodeQ
from app.domain import HazardType
from app.schemas.envelope import Envelope, PageEnvelope, PageMeta
from app.schemas.phase45 import (
    HazardExposureOut,
    SoilProfileOut,
    WaterBalanceOut,
    WaterSummaryOut,
)
from app.services import phase45
from app.services.http_cache import spatial_cache_headers

router = APIRouter(tags=["water-environment"])

CropCodeQ = Annotated[str | None, Query(max_length=64, pattern=r"^[a-z0-9_]+$")]
PeriodQ = Annotated[str | None, Query(max_length=32, pattern=r"^[0-9]{4}(-[0-9]{2})?$")]
YearQ = Annotated[int | None, Query(ge=1990, le=2035)]


@router.get("/water/summary", response_model=Envelope[WaterSummaryOut], responses=ERRORS)
def get_water_summary(
    db: DbSession,
    audience: Audience,
    response: Response,
    boundary_version: BoundaryVersionQ = None,
) -> Envelope[WaterSummaryOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=phase45.water_summary(db, audience, boundary_version=boundary_version))


@router.get("/water/balance", response_model=PageEnvelope[WaterBalanceOut], responses=ERRORS)
def list_seasonal_water_balance(
    db: DbSession,
    audience: Audience,
    response: Response,
    admin_code: CodeQ = None,
    crop_code: CropCodeQ = None,
    period_label: PeriodQ = None,
    boundary_version: BoundaryVersionQ = None,
    limit: Limit = 500,
    offset: Offset = 0,
) -> PageEnvelope[WaterBalanceOut]:
    response.headers.update(spatial_cache_headers(audience))
    items, total = phase45.list_water_balance(
        db,
        audience,
        record_kind="seasonal_irrigation",
        admin_code=admin_code,
        crop_code=crop_code,
        period_label=period_label,
        boundary_version=boundary_version,
        limit=limit,
        offset=offset,
    )
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.get("/water/drought", response_model=PageEnvelope[WaterBalanceOut], responses=ERRORS)
def list_monthly_drought(
    db: DbSession,
    audience: Audience,
    response: Response,
    admin_code: CodeQ = None,
    start_year: YearQ = None,
    end_year: YearQ = None,
    boundary_version: BoundaryVersionQ = None,
    limit: Limit = 500,
    offset: Offset = 0,
) -> PageEnvelope[WaterBalanceOut]:
    response.headers.update(spatial_cache_headers(audience))
    items, total = phase45.list_water_balance(
        db,
        audience,
        record_kind="monthly_drought",
        admin_code=admin_code,
        start_year=start_year,
        end_year=end_year,
        boundary_version=boundary_version,
        limit=limit,
        offset=offset,
    )
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.get(
    "/environment/hazards", response_model=PageEnvelope[HazardExposureOut], responses=ERRORS
)
def list_hazards(
    db: DbSession,
    audience: Audience,
    response: Response,
    admin_code: CodeQ = None,
    hazard_type: HazardType | None = None,
    boundary_version: BoundaryVersionQ = None,
    limit: Limit = 500,
    offset: Offset = 0,
) -> PageEnvelope[HazardExposureOut]:
    response.headers.update(spatial_cache_headers(audience))
    items, total = phase45.list_hazard_exposures(
        db,
        audience,
        admin_code=admin_code,
        hazard_type=hazard_type,
        boundary_version=boundary_version,
        limit=limit,
        offset=offset,
    )
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.get("/environment/soil", response_model=PageEnvelope[SoilProfileOut], responses=ERRORS)
def list_soil(
    db: DbSession,
    audience: Audience,
    response: Response,
    admin_code: CodeQ = None,
    boundary_version: BoundaryVersionQ = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> PageEnvelope[SoilProfileOut]:
    response.headers.update(spatial_cache_headers(audience))
    items, total = phase45.list_soil_profiles(
        db,
        audience,
        admin_code=admin_code,
        boundary_version=boundary_version,
        limit=limit,
        offset=offset,
    )
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))
