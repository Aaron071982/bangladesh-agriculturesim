from datetime import date, datetime

from pydantic import ConfigDict

from app.domain import (
    AdminLevel,
    DataNature,
    IngestionRunStatus,
    IngestionStatus,
    LicenseStatus,
    TemporalResolution,
    VariableValueType,
)
from app.schemas.base import ApiModel


class SourceOut(ApiModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    name: str
    publisher: str
    homepage_url: str | None
    description: str | None
    is_demo: bool


class DatasetVariableOut(ApiModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    description: str | None
    unit: str
    value_type: VariableValueType


class LicenseOut(ApiModel):
    name: str | None
    url: str | None
    status: LicenseStatus
    verified_by: str | None
    verified_at: datetime | None


class GeographicCoverageOut(ApiModel):
    description: str | None
    spatial_resolution: str | None
    admin_level: AdminLevel | None
    has_coverage_geometry: bool


class TemporalCoverageOut(ApiModel):
    start: date | None
    end: date | None
    resolution: TemporalResolution | None
    refresh_cadence: str | None


class IngestionOut(ApiModel):
    status: IngestionStatus
    message: str | None
    last_ingested_at: datetime | None
    file_format: str | None
    download_method: str | None
    checksum_sha256: str | None


class IngestionRunOut(ApiModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: IngestionRunStatus
    started_at: datetime
    finished_at: datetime | None
    records_loaded: int | None
    input_checksum_sha256: str | None
    code_version: str | None
    message: str | None


class DatasetSummaryOut(ApiModel):
    slug: str
    title: str
    version: str | None
    data_nature: DataNature
    is_demo: bool
    source: SourceOut
    license_status: LicenseStatus
    ingestion_status: IngestionStatus


class DatasetOut(ApiModel):
    slug: str
    title: str
    description: str | None
    version: str | None
    data_nature: DataNature
    is_demo: bool
    source: SourceOut
    source_url: str | None
    accessed_at: datetime | None
    citation: str | None
    license: LicenseOut
    geographic_coverage: GeographicCoverageOut
    temporal_coverage: TemporalCoverageOut
    ingestion: IngestionOut
    quality_notes: str | None
    variables: list[DatasetVariableOut]
    recent_ingestion_runs: list[IngestionRunOut]
    created_at: datetime
    updated_at: datetime
