from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from app.api.deps import Audience, DbSession, Limit, Offset
from app.domain import DataNature, IngestionStatus, LicenseStatus
from app.schemas.catalog import DatasetOut, DatasetSummaryOut, SourceOut
from app.schemas.envelope import Envelope, ErrorResponse, PageEnvelope, PageMeta
from app.services import catalog
from app.services.catalog import DatasetFilter
from app.services.http_cache import spatial_cache_headers

router = APIRouter(tags=["dataset catalog"])

ERRORS: dict[int | str, dict[str, object]] = {
    401: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}

Slug = Annotated[str, Path(max_length=150, pattern=r"^[a-z0-9][a-z0-9\-_.]*$")]


@router.get("/sources", response_model=PageEnvelope[SourceOut], responses=ERRORS)
def list_sources(
    db: DbSession, audience: Audience, response: Response, limit: Limit = 100, offset: Offset = 0
) -> PageEnvelope[SourceOut]:
    response.headers.update(spatial_cache_headers(audience))
    items, total = catalog.list_sources(db, audience, limit, offset)
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.get("/sources/{slug}", response_model=Envelope[SourceOut], responses=ERRORS)
def get_source(
    db: DbSession, audience: Audience, response: Response, slug: Slug
) -> Envelope[SourceOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=catalog.get_source(db, slug, audience))


@router.get("/datasets", response_model=PageEnvelope[DatasetSummaryOut], responses=ERRORS)
def list_datasets(
    db: DbSession,
    audience: Audience,
    response: Response,
    limit: Limit = 100,
    offset: Offset = 0,
    ingestion_status: IngestionStatus | None = None,
    data_nature: DataNature | None = None,
    license_status: LicenseStatus | None = None,
    source: Annotated[str | None, Query(max_length=100)] = None,
    include_demo: bool = True,
) -> PageEnvelope[DatasetSummaryOut]:
    response.headers.update(spatial_cache_headers(audience))
    f = DatasetFilter(
        ingestion_status=ingestion_status,
        data_nature=data_nature,
        license_status=license_status,
        source_slug=source,
        include_demo=include_demo,
    )
    items, total = catalog.list_datasets(db, f, audience, limit, offset)
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.get("/datasets/{slug}", response_model=Envelope[DatasetOut], responses=ERRORS)
def get_dataset(
    db: DbSession, audience: Audience, response: Response, slug: Slug
) -> Envelope[DatasetOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=catalog.get_dataset(db, slug, audience))
