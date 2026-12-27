from dataclasses import dataclass

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.db.models import Dataset, IngestionRun, Source
from app.domain import (
    AccessClassification,
    DataNature,
    IngestionStatus,
    LicenseStatus,
    PublicationAudience,
)
from app.errors import NotFoundError
from app.schemas.catalog import (
    DatasetOut,
    DatasetSummaryOut,
    DatasetVariableOut,
    GeographicCoverageOut,
    IngestionOut,
    IngestionRunOut,
    LicenseOut,
    SourceOut,
    TemporalCoverageOut,
)

RECENT_RUNS = 10

# Public catalog: hide restricted/confidential/rejected material and unpublished drafts.
_PUBLIC_HIDDEN_ACCESS = {AccessClassification.RESTRICTED, AccessClassification.CONFIDENTIAL}
_PUBLIC_HIDDEN_LICENSE = {LicenseStatus.RESTRICTED, LicenseStatus.REJECTED}


def _public_dataset_filters() -> tuple[ColumnElement[bool], ...]:
    return (
        Dataset.access_classification == AccessClassification.OPEN,
        Dataset.license_status.notin_([LicenseStatus.RESTRICTED, LicenseStatus.REJECTED]),
        Dataset.ingestion_status != IngestionStatus.PLANNED,
    )


def is_publicly_listed(dataset: Dataset) -> bool:
    return (
        dataset.access_classification not in _PUBLIC_HIDDEN_ACCESS
        and dataset.license_status not in _PUBLIC_HIDDEN_LICENSE
        and dataset.ingestion_status is not IngestionStatus.PLANNED
    )


@dataclass(frozen=True)
class DatasetFilter:
    ingestion_status: IngestionStatus | None = None
    data_nature: DataNature | None = None
    license_status: LicenseStatus | None = None
    source_slug: str | None = None
    include_demo: bool = True


def _apply_audience(
    stmt: Select[tuple[Dataset]], audience: PublicationAudience
) -> Select[tuple[Dataset]]:
    if audience is PublicationAudience.PUBLIC:
        stmt = stmt.where(*_public_dataset_filters())
    return stmt


def list_sources(
    session: Session, audience: PublicationAudience, limit: int, offset: int
) -> tuple[list[SourceOut], int]:
    stmt = select(Source)
    if audience is PublicationAudience.PUBLIC:
        visible = select(Dataset.source_id).where(*_public_dataset_filters()).distinct()
        stmt = stmt.where(Source.id.in_(visible))
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(stmt.order_by(Source.slug).limit(limit).offset(offset)).all()
    return [SourceOut.model_validate(s) for s in rows], int(total)


def get_source(session: Session, slug: str, audience: PublicationAudience) -> SourceOut:
    src = session.scalars(select(Source).where(Source.slug == slug)).one_or_none()
    if src is None:
        raise NotFoundError(f"Source '{slug}' not found.")
    if audience is PublicationAudience.PUBLIC:
        visible = session.scalar(
            select(func.count())
            .select_from(Dataset)
            .where(Dataset.source_id == src.id, *_public_dataset_filters())
        )
        if not visible:
            raise NotFoundError(f"Source '{slug}' not found.")
    return SourceOut.model_validate(src)


def list_datasets(
    session: Session,
    f: DatasetFilter,
    audience: PublicationAudience,
    limit: int,
    offset: int,
) -> tuple[list[DatasetSummaryOut], int]:
    stmt = select(Dataset).join(Dataset.source)
    stmt = _apply_audience(stmt, audience)
    if f.ingestion_status:
        stmt = stmt.where(Dataset.ingestion_status == f.ingestion_status)
    if f.data_nature:
        stmt = stmt.where(Dataset.data_nature == f.data_nature)
    if f.license_status:
        stmt = stmt.where(Dataset.license_status == f.license_status)
    if f.source_slug:
        stmt = stmt.where(Source.slug == f.source_slug)
    if not f.include_demo:
        stmt = stmt.where(Dataset.is_demo.is_(False))
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.options(joinedload(Dataset.source)).order_by(Dataset.slug).limit(limit).offset(offset)
    ).all()
    return [
        DatasetSummaryOut(
            slug=d.slug,
            title=d.title,
            version=d.version,
            data_nature=d.data_nature,
            is_demo=d.is_demo,
            source=SourceOut.model_validate(d.source),
            license_status=d.license_status,
            ingestion_status=d.ingestion_status,
        )
        for d in rows
    ], int(total)


def _to_dataset_out(
    d: Dataset, runs: list[IngestionRun], *, redact_operational: bool
) -> DatasetOut:
    return DatasetOut(
        slug=d.slug,
        title=d.title,
        description=d.description,
        version=d.version,
        data_nature=d.data_nature,
        is_demo=d.is_demo,
        source=SourceOut.model_validate(d.source),
        source_url=d.source_url,
        accessed_at=d.accessed_at,
        citation=d.citation,
        license=LicenseOut(
            name=d.license_name,
            url=d.license_url,
            status=d.license_status,
            verified_by=None if redact_operational else d.license_verified_by,
            verified_at=None if redact_operational else d.license_verified_at,
        ),
        geographic_coverage=GeographicCoverageOut(
            description=d.geographic_coverage,
            spatial_resolution=d.spatial_resolution,
            admin_level=d.admin_level,
            has_coverage_geometry=d.coverage_geom is not None,
        ),
        temporal_coverage=TemporalCoverageOut(
            start=d.temporal_coverage_start,
            end=d.temporal_coverage_end,
            resolution=d.temporal_resolution,
            refresh_cadence=d.refresh_cadence,
        ),
        ingestion=IngestionOut(
            status=d.ingestion_status,
            message=None if redact_operational else d.ingestion_status_message,
            last_ingested_at=d.last_ingested_at,
            file_format=d.file_format,
            download_method=None if redact_operational else d.download_method,
            checksum_sha256=d.checksum_sha256,
        ),
        quality_notes=None if redact_operational else d.quality_notes,
        variables=[DatasetVariableOut.model_validate(v) for v in d.variables],
        recent_ingestion_runs=[
            IngestionRunOut(
                id=r.id,
                status=r.status,
                started_at=r.started_at,
                finished_at=r.finished_at,
                records_loaded=r.records_loaded,
                input_checksum_sha256=r.input_checksum_sha256,
                code_version=r.code_version,
                message=None if redact_operational else r.message,
            )
            for r in runs
        ],
        created_at=d.created_at,
        updated_at=d.updated_at,
    )


def get_dataset(session: Session, slug: str, audience: PublicationAudience) -> DatasetOut:
    d = session.scalars(
        select(Dataset)
        .options(joinedload(Dataset.source), selectinload(Dataset.variables))
        .where(Dataset.slug == slug)
    ).one_or_none()
    if d is None or (audience is PublicationAudience.PUBLIC and not is_publicly_listed(d)):
        raise NotFoundError(f"Dataset '{slug}' not found.")
    runs = session.scalars(
        select(IngestionRun)
        .where(IngestionRun.dataset_id == d.id)
        .order_by(IngestionRun.started_at.desc())
        .limit(RECENT_RUNS)
    ).all()
    return _to_dataset_out(d, list(runs), redact_operational=audience is PublicationAudience.PUBLIC)
