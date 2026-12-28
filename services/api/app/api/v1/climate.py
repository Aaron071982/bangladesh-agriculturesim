"""Read-only agroclimatic time-series route (ENV-01, NASA POWER estimated series)."""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import Audience, DbSession
from app.api.v1.admin_units import ERRORS, BoundaryVersionQ
from app.schemas.envelope import Envelope
from app.schemas.intelligence import ClimateMonthOut
from app.services import intelligence
from app.services.http_cache import spatial_cache_headers

router = APIRouter(tags=["climate"])


@router.get(
    "/climate/observations",
    response_model=Envelope[list[ClimateMonthOut]],
    responses=ERRORS,
)
def list_climate_observations(
    db: DbSession,
    audience: Audience,
    response: Response,
    admin_code: Annotated[str, Query(max_length=32, pattern=r"^[A-Za-z0-9_.\-]+$")],
    start_year: Annotated[int | None, Query(ge=1981, le=2030)] = None,
    end_year: Annotated[int | None, Query(ge=1981, le=2030)] = None,
    boundary_version: BoundaryVersionQ = None,
) -> Envelope[list[ClimateMonthOut]]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(
        data=intelligence.list_climate_months(
            db,
            audience,
            admin_code=admin_code,
            start_year=start_year,
            end_year=end_year,
            boundary_version=boundary_version,
        )
    )
