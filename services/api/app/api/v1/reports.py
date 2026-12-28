"""Read-only district profile report endpoints (JSON and downloadable Markdown with citations)."""

from fastapi import APIRouter, Response

from app.api.deps import Audience, DbSession
from app.api.v1.admin_units import ERRORS, BoundaryVersionQ, CodePath
from app.schemas.envelope import Envelope
from app.schemas.intelligence import DistrictReportOut
from app.services import intelligence
from app.services.http_cache import spatial_cache_headers

router = APIRouter(tags=["reports"])


@router.get(
    "/reports/district/{code}",
    response_model=Envelope[DistrictReportOut],
    responses=ERRORS,
)
def get_district_report(
    db: DbSession,
    audience: Audience,
    response: Response,
    code: CodePath,
    boundary_version: BoundaryVersionQ = None,
) -> Envelope[DistrictReportOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(
        data=intelligence.build_district_report(
            db, audience, admin_code=code, boundary_version=boundary_version
        )
    )


@router.get(
    "/reports/district/{code}/markdown",
    responses={
        **ERRORS,
        200: {"content": {"text/markdown": {}}, "description": "District profile in Markdown"},
    },
    response_class=Response,
)
def get_district_report_markdown(
    db: DbSession,
    audience: Audience,
    code: CodePath,
    boundary_version: BoundaryVersionQ = None,
) -> Response:
    report = intelligence.build_district_report(
        db, audience, admin_code=code, boundary_version=boundary_version
    )
    body = intelligence.render_district_report_markdown(report)
    headers = spatial_cache_headers(audience)
    headers["Content-Disposition"] = (
        f'attachment; filename="bdtwin-district-{report.admin_code}.md"'
    )
    return Response(content=body, media_type="text/markdown; charset=utf-8", headers=headers)
