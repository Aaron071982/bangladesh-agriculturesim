"""Dataset refresh SLA and freshness checker (PLAT-17).

Strictly SELECT-only so it executes safely under ``bdtwin_api_user``.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db.models import Dataset
from app.domain import IngestionStatus, TemporalResolution
from app.schemas.system import DatasetFreshnessItemOut, FreshnessReportOut, FreshnessStatusLiteral

# Maximum acceptable age (days) before an ingested dataset breaches its refresh SLA.
_SLA_BY_RESOLUTION: dict[TemporalResolution, int] = {
    TemporalResolution.DAILY: 7,
    TemporalResolution.MONTHLY: 65,
    TemporalResolution.SEASONAL: 210,
    TemporalResolution.ANNUAL: 420,
    TemporalResolution.STATIC: 1825,
    TemporalResolution.IRREGULAR: 730,
}


_CADENCE_KEYWORDS: tuple[tuple[tuple[str, ...], int], ...] = (
    (("daily",), 7),
    (("dekad", "10-day"), 30),
    (("month",), 65),
    (("season",), 210),
    (("annual", "year"), 420),
    (("static", "release", "periodic"), 1825),
)


def _sla_days_for_dataset(ds: Dataset) -> int | None:
    if ds.temporal_resolution is not None and ds.temporal_resolution in _SLA_BY_RESOLUTION:
        return _SLA_BY_RESOLUTION[ds.temporal_resolution]
    cadence = (ds.refresh_cadence or "").lower()
    for keywords, days in _CADENCE_KEYWORDS:
        if any(kw in cadence for kw in keywords):
            return days
    return None


def evaluate_dataset_freshness(
    session: Session,
    *,
    now: datetime | None = None,
) -> FreshnessReportOut:
    """Compute SLA freshness status for every catalogued dataset."""
    checked_at = now or datetime.now(UTC)
    datasets = session.scalars(
        select(Dataset).options(joinedload(Dataset.source)).order_by(Dataset.slug)
    ).all()

    items: list[DatasetFreshnessItemOut] = []
    for ds in datasets:
        sla_days = _sla_days_for_dataset(ds)
        age_days: float | None = None
        status: FreshnessStatusLiteral

        if ds.ingestion_status is not IngestionStatus.INGESTED or ds.last_ingested_at is None:
            status = "unscheduled"
        elif sla_days is None:
            ts = (
                ds.last_ingested_at.replace(tzinfo=UTC)
                if ds.last_ingested_at.tzinfo is None
                else ds.last_ingested_at
            )
            age_days = round(max(0.0, (checked_at - ts).total_seconds() / 86400.0), 1)
            status = "unscheduled"
        else:
            ts = (
                ds.last_ingested_at.replace(tzinfo=UTC)
                if ds.last_ingested_at.tzinfo is None
                else ds.last_ingested_at
            )
            age_days = round(max(0.0, (checked_at - ts).total_seconds() / 86400.0), 1)
            if age_days > sla_days:
                status = "stale"
            elif age_days >= 0.8 * sla_days:
                status = "approaching_sla"
            else:
                status = "fresh"

        items.append(
            DatasetFreshnessItemOut(
                slug=ds.slug,
                title=ds.title,
                publisher=ds.source.publisher,
                ingestion_status=ds.ingestion_status.value,
                temporal_resolution=(
                    ds.temporal_resolution.value if ds.temporal_resolution is not None else None
                ),
                refresh_cadence=ds.refresh_cadence,
                sla_max_age_days=sla_days,
                last_ingested_at=ds.last_ingested_at,
                age_days=age_days,
                status=status,
                is_demo=ds.is_demo,
            )
        )

    return FreshnessReportOut(
        checked_at=checked_at,
        total_datasets=len(items),
        fresh_count=sum(1 for i in items if i.status == "fresh"),
        approaching_sla_count=sum(1 for i in items if i.status == "approaching_sla"),
        stale_count=sum(1 for i in items if i.status == "stale"),
        unscheduled_count=sum(1 for i in items if i.status == "unscheduled"),
        datasets=items,
    )
