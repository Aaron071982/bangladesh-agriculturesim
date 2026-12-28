"""Read-only Phase 4 Economics & Market Intelligence routes (ECON-01..06, MKT-01..03, FIN-02)."""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import Audience, DbSession, Limit, Offset
from app.api.v1.admin_units import ERRORS, BoundaryVersionQ, CodeQ
from app.domain import PriceStage
from app.schemas.envelope import Envelope, PageEnvelope, PageMeta
from app.schemas.phase45 import EconomicsSummaryOut, MarketPriceOut, PriceForecastSuiteOut
from app.services import phase45
from app.services.http_cache import spatial_cache_headers

router = APIRouter(tags=["economics"])

CommodityQ = Annotated[str | None, Query(max_length=64, pattern=r"^[a-z0-9_]+$")]
YearQ = Annotated[int | None, Query(ge=1990, le=2035)]


@router.get("/economics/summary", response_model=Envelope[EconomicsSummaryOut], responses=ERRORS)
def get_economics_summary(
    db: DbSession,
    audience: Audience,
    response: Response,
    boundary_version: BoundaryVersionQ = None,
) -> Envelope[EconomicsSummaryOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=phase45.economics_summary(db, audience, boundary_version=boundary_version))


@router.get("/economics/prices", response_model=PageEnvelope[MarketPriceOut], responses=ERRORS)
def list_market_prices(
    db: DbSession,
    audience: Audience,
    response: Response,
    commodity_code: CommodityQ = None,
    price_stage: PriceStage | None = None,
    admin_code: CodeQ = None,
    national_only: bool = False,
    start_year: YearQ = None,
    end_year: YearQ = None,
    boundary_version: BoundaryVersionQ = None,
    limit: Limit = 500,
    offset: Offset = 0,
) -> PageEnvelope[MarketPriceOut]:
    response.headers.update(spatial_cache_headers(audience))
    items, total = phase45.list_market_prices(
        db,
        audience,
        commodity_code=commodity_code,
        price_stage=price_stage,
        admin_code=admin_code,
        national_only=national_only,
        start_year=start_year,
        end_year=end_year,
        boundary_version=boundary_version,
        limit=limit,
        offset=offset,
    )
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.get("/economics/forecasts", response_model=Envelope[PriceForecastSuiteOut])
def get_price_forecasts(
    audience: Audience,
    response: Response,
) -> Envelope[PriceForecastSuiteOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=phase45.get_price_forecasts())
