"""Read-only operational readiness routes: metrics, freshness SLA, and object storage."""

from fastapi import APIRouter, Query
from fastapi.responses import PlainTextResponse

from app.api.deps import AppSettings, DbSession
from app.api.v1.admin_units import ERRORS
from app.schemas.envelope import Envelope
from app.schemas.system import FreshnessReportOut, ObjectStorageStatusOut, SystemMetricsOut
from app.services import freshness, object_storage
from app.services.metrics import get_metrics_registry

router = APIRouter(prefix="/system", tags=["system"])


@router.get(
    "/metrics",
    response_model=Envelope[SystemMetricsOut],
    responses=ERRORS,
    summary="Runtime HTTP observability metrics (PLAT-15)",
)
def system_metrics(settings: AppSettings) -> Envelope[SystemMetricsOut]:
    """Return structured in-process request counters, latencies (p50/p95/p99), and error rates."""
    registry = get_metrics_registry()
    return Envelope(
        data=registry.snapshot(
            environment=settings.app_env.value,
            rate_limit_enabled=settings.effective_rate_limit_enabled,
        )
    )


@router.get(
    "/metrics/prometheus",
    response_class=PlainTextResponse,
    summary="Prometheus text exposition scrape endpoint (PLAT-15)",
)
def system_metrics_prometheus() -> PlainTextResponse:
    """Expose HTTP counters and latency histograms in Prometheus 0.0.4 text format."""
    body = get_metrics_registry().render_prometheus()
    return PlainTextResponse(content=body, media_type="text/plain; version=0.0.4; charset=utf-8")


@router.get(
    "/freshness",
    response_model=Envelope[FreshnessReportOut],
    responses=ERRORS,
    summary="Dataset refresh SLA and freshness report (PLAT-17)",
)
def system_freshness(db: DbSession) -> Envelope[FreshnessReportOut]:
    """Check every catalogued dataset's ingestion age against its documented refresh SLA."""
    return Envelope(data=freshness.evaluate_dataset_freshness(db))


@router.get(
    "/storage",
    response_model=Envelope[ObjectStorageStatusOut],
    responses=ERRORS,
    summary="Private object storage artifact catalog status (PLAT-12)",
)
def system_storage(
    settings: AppSettings,
    prefix: str = Query(default="", max_length=120),
    limit: int = Query(default=25, ge=1, le=100),
) -> Envelope[ObjectStorageStatusOut]:
    """Inspect configured S3/MinIO artifact bucket status and recent archived manifests."""
    return Envelope(data=object_storage.get_storage_status(settings, prefix=prefix, limit=limit))
