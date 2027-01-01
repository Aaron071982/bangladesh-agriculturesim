"""Map metrics and unit profiles. Read from the database every time; clients revalidate."""

from typing import Annotated

from fastapi import APIRouter, Header, Path, Query, Response

from app.api.deps import Audience, DbSession
from app.api.v1.admin_units import ERRORS, BoundaryVersionQ, CodePath
from app.domain import AdminLevel, PublicationAudience
from app.schemas.base import ApiModel
from app.schemas.envelope import Envelope
from app.schemas.profile import (
    MapMetricCatalogueOut,
    MapMetricOut,
    MapMetricValuesOut,
    UnitProfileOut,
)
from app.services import geography, metric_registry, unit_profile
from app.services.http_cache import data_etag, etag_matches, revalidation_headers

router = APIRouter(tags=["unit profiles"])

IfNoneMatch = Annotated[str | None, Header(alias="If-None-Match", max_length=1000)]
MetricId = Annotated[str, Path(max_length=64, pattern=r"^[a-z0-9_]+$")]
PeriodQ = Annotated[
    str | None,
    Query(max_length=32, description="A label from `available_periods`. Defaults to the newest."),
]
LevelQ = Annotated[AdminLevel | None, Query(description="Defaults to the metric's first level.")]

RESPONSES: dict[int | str, dict[str, object]] = {
    304: {"description": "Unchanged since the ETag in If-None-Match"},
    **ERRORS,
}


def _revalidated[T: ApiModel](
    data: T, response: Response, audience: PublicationAudience, if_none_match: str | None
) -> Envelope[T] | Response:
    etag = data_etag(data)
    headers = revalidation_headers(audience, etag)
    if etag_matches(if_none_match, etag):
        return Response(status_code=304, headers=headers)
    response.headers.update(headers)
    return Envelope[T](data=data)


@router.get("/map/metrics", response_model=Envelope[MapMetricCatalogueOut], responses=RESPONSES)
def list_map_metrics(
    db: DbSession,
    audience: Audience,
    response: Response,
    boundary_version: BoundaryVersionQ = None,
    if_none_match: IfNoneMatch = None,
) -> Envelope[MapMetricCatalogueOut] | Response:
    """Metrics the map can be coloured by, with the periods that have data."""
    bv = geography.resolve_boundary_version(db, boundary_version, audience)
    metrics = metric_registry.METRICS.values()
    facts = metric_registry.dataset_facts(db, {m.dataset_slug for m in metrics})
    data = MapMetricCatalogueOut(
        boundary_version=bv.code,
        metrics=[
            MapMetricOut(
                id=m.id,
                label_en=m.label_en,
                label_bn=m.label_bn,
                unit=m.unit,
                diverging=m.diverging,
                levels=list(m.levels),
                group=m.group,
                data_nature=m.data_nature,
                dataset_slug=m.dataset_slug,
                citation=facts.get(m.dataset_slug, (None, False))[0],
                note_en=m.note_en,
                note_bn=m.note_bn,
                available_periods=metric_registry.available_periods(db, bv, m),
            )
            for m in metrics
        ],
    )
    return _revalidated(data, response, audience, if_none_match)


@router.get(
    "/map/metrics/{metric_id}", response_model=Envelope[MapMetricValuesOut], responses=RESPONSES
)
def get_map_metric(
    metric_id: MetricId,
    db: DbSession,
    audience: Audience,
    response: Response,
    level: LevelQ = None,
    period: PeriodQ = None,
    boundary_version: BoundaryVersionQ = None,
    if_none_match: IfNoneMatch = None,
) -> Envelope[MapMetricValuesOut] | Response:
    """One metric for every unit of a level: a value, or the reason there is none."""
    bv = geography.resolve_boundary_version(db, boundary_version, audience)
    found = metric_registry.metric_values(db, bv, metric_id, level, period)
    data = MapMetricValuesOut(
        metric_id=found.metric.id,
        boundary_version=bv.code,
        level=found.level,
        period=found.period,
        available_periods=found.available_periods,
        unit=found.metric.unit,
        data_nature=found.metric.data_nature,
        dataset_slug=found.metric.dataset_slug,
        citation=found.citation,
        is_demo=found.is_demo,
        values=found.values,
        null_reasons=found.null_reasons,
    )
    return _revalidated(data, response, audience, if_none_match)


@router.get(
    "/admin-units/{code}/profile", response_model=Envelope[UnitProfileOut], responses=RESPONSES
)
def get_unit_profile(
    code: CodePath,
    db: DbSession,
    audience: Audience,
    response: Response,
    boundary_version: BoundaryVersionQ = None,
    if_none_match: IfNoneMatch = None,
) -> Envelope[UnitProfileOut] | Response:
    """Every sourced fact held for a district or upazila."""
    bv = geography.resolve_boundary_version(db, boundary_version, audience)
    return _revalidated(
        unit_profile.build_profile(db, bv, code, audience), response, audience, if_none_match
    )
