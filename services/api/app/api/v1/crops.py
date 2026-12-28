"""Read-only crop statistics & FAOSTAT reconciliation routes (CROP-01..06, SIM-06)."""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import Audience, DbSession, Limit, Offset
from app.api.v1.admin_units import ERRORS, BoundaryVersionQ, CodeQ
from app.schemas.envelope import Envelope, PageEnvelope, PageMeta
from app.schemas.intelligence import CropObservationOut, CropOut, CropSummaryOut
from app.services import intelligence
from app.services.http_cache import spatial_cache_headers

router = APIRouter(tags=["crops"])

CropCodeQ = Annotated[str | None, Query(max_length=64, pattern=r"^[a-z0-9_]+$")]
VariableQ = Annotated[str | None, Query(max_length=64, pattern=r"^[a-z0-9_]+$")]
PeriodQ = Annotated[str | None, Query(max_length=32, pattern=r"^[0-9]{4}(-[0-9]{2})?$")]


@router.get("/crops", response_model=Envelope[list[CropOut]])
def list_crops(db: DbSession, audience: Audience, response: Response) -> Envelope[list[CropOut]]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=intelligence.list_crops(db))


@router.get("/crops/summary", response_model=Envelope[CropSummaryOut], responses=ERRORS)
def get_crop_summary(
    db: DbSession,
    audience: Audience,
    response: Response,
    boundary_version: BoundaryVersionQ = None,
) -> Envelope[CropSummaryOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=intelligence.crop_summary(db, audience, boundary_version=boundary_version))


@router.get(
    "/crops/observations",
    response_model=PageEnvelope[CropObservationOut],
    responses=ERRORS,
)
def list_crop_observations(
    db: DbSession,
    audience: Audience,
    response: Response,
    crop_code: CropCodeQ = None,
    admin_code: CodeQ = None,
    variable_code: VariableQ = None,
    period_label: PeriodQ = None,
    boundary_version: BoundaryVersionQ = None,
    limit: Limit = 500,
    offset: Offset = 0,
) -> PageEnvelope[CropObservationOut]:
    response.headers.update(spatial_cache_headers(audience))
    items, total = intelligence.list_crop_observations(
        db,
        audience,
        crop_code=crop_code,
        admin_code=admin_code,
        variable_code=variable_code,
        period_label=period_label,
        boundary_version=boundary_version,
        limit=limit,
        offset=offset,
    )
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))
