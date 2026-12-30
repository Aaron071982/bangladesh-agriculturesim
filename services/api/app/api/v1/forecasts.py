"""Read-only forecasting, backtest, and model-card routes (FCST-01..05, CROP-07, DSS-08)."""

from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from app.api.deps import Audience, DbSession, Limit, Offset
from app.api.v1.admin_units import ERRORS, BoundaryVersionQ, CodeQ
from app.schemas.envelope import Envelope, PageEnvelope, PageMeta
from app.schemas.intelligence import ForecastPointOut, ModelVersionOut
from app.schemas.system import DriftSummaryOut
from app.services import drift, intelligence
from app.services.http_cache import spatial_cache_headers

router = APIRouter(tags=["forecasts"])

ModelSlugPath = Annotated[str, Path(max_length=150, pattern=r"^[a-z0-9][a-z0-9-]*$")]
ModelSlugQ = Annotated[str | None, Query(max_length=150, pattern=r"^[a-z0-9][a-z0-9-]*$")]
CropCodeQ = Annotated[str | None, Query(max_length=64, pattern=r"^[a-z0-9_]+$")]
VariableQ = Annotated[str | None, Query(max_length=64, pattern=r"^[a-z0-9_]+$")]


@router.get(
    "/forecasts/drift",
    response_model=Envelope[DriftSummaryOut],
    responses=ERRORS,
    summary="Statistical model drift and interval calibration monitor (FCST-08)",
)
def get_forecast_drift(
    db: DbSession,
    audience: Audience,
    response: Response,
) -> Envelope[DriftSummaryOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=drift.evaluate_all_models_drift(db))


@router.get("/forecasts/models", response_model=Envelope[list[ModelVersionOut]], responses=ERRORS)
def list_forecast_models(
    db: DbSession,
    audience: Audience,
    response: Response,
    crop_code: CropCodeQ = None,
    target_variable: VariableQ = None,
) -> Envelope[list[ModelVersionOut]]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(
        data=intelligence.list_models(db, crop_code=crop_code, target_variable=target_variable)
    )


@router.get(
    "/forecasts/models/{slug}",
    response_model=Envelope[ModelVersionOut],
    responses=ERRORS,
)
def get_forecast_model(
    db: DbSession,
    audience: Audience,
    response: Response,
    slug: ModelSlugPath,
) -> Envelope[ModelVersionOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=intelligence.get_model(db, slug))


@router.get("/forecasts", response_model=PageEnvelope[ForecastPointOut], responses=ERRORS)
def list_forecasts(
    db: DbSession,
    audience: Audience,
    response: Response,
    model_slug: ModelSlugQ = None,
    admin_code: CodeQ = None,
    variable_code: VariableQ = None,
    include_backtest: bool = True,
    boundary_version: BoundaryVersionQ = None,
    limit: Limit = 500,
    offset: Offset = 0,
) -> PageEnvelope[ForecastPointOut]:
    response.headers.update(spatial_cache_headers(audience))
    items, total = intelligence.list_forecasts(
        db,
        audience,
        model_slug=model_slug,
        admin_code=admin_code,
        variable_code=variable_code,
        include_backtest=include_backtest,
        boundary_version=boundary_version,
        limit=limit,
        offset=offset,
    )
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))
