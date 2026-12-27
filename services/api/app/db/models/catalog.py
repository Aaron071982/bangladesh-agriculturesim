"""Dataset catalog: publisher, licence, coverage, units and ingestion state of every dataset."""

from datetime import date, datetime
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.domain import (
    AccessClassification,
    AdminLevel,
    AssuranceMilestone,
    DataNature,
    GovernanceAction,
    IngestionRunStatus,
    IngestionStatus,
    LicenseStatus,
    QualityStatus,
    RunStage,
    TemporalResolution,
    UsePermission,
    VariableValueType,
)


def str_enum(enum_cls: type, name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )


class Source(TimestampMixin, Base):
    """A publishing organisation or system (e.g. a statistics bureau or data portal)."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    publisher: Mapped[str] = mapped_column(String(300), nullable=False)
    homepage_url: Mapped[str | None] = mapped_column(String(1000))
    description: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    datasets: Mapped[list["Dataset"]] = relationship(back_populates="source")

    __table_args__ = (CheckConstraint("length(trim(slug)) > 0", name="slug_not_blank"),)


class Dataset(TimestampMixin, Base):
    __tablename__ = "datasets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    version: Mapped[str | None] = mapped_column(String(100))
    data_nature: Mapped[DataNature] = mapped_column(
        str_enum(DataNature, "data_nature"), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Access and licensing
    source_url: Mapped[str | None] = mapped_column(String(1000))
    accessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    license_name: Mapped[str | None] = mapped_column(String(200))
    license_url: Mapped[str | None] = mapped_column(String(1000))
    license_status: Mapped[LicenseStatus] = mapped_column(
        str_enum(LicenseStatus, "license_status"),
        nullable=False,
        default=LicenseStatus.UNVERIFIED,
    )
    license_verified_by: Mapped[str | None] = mapped_column(String(200))
    license_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    citation: Mapped[str | None] = mapped_column(Text)

    # Geographic coverage
    geographic_coverage: Mapped[str | None] = mapped_column(
        Text, comment="Human-readable description of the area covered"
    )
    coverage_geom: Mapped[Any | None] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326, spatial_index=True)
    )
    spatial_resolution: Mapped[str | None] = mapped_column(
        String(100), comment="e.g. 'district' or '0.05 degree grid'"
    )
    admin_level: Mapped[AdminLevel | None] = mapped_column(str_enum(AdminLevel, "admin_level"))

    # Temporal coverage
    temporal_coverage_start: Mapped[date | None] = mapped_column(Date)
    temporal_coverage_end: Mapped[date | None] = mapped_column(Date)
    temporal_resolution: Mapped[TemporalResolution | None] = mapped_column(
        str_enum(TemporalResolution, "temporal_resolution")
    )
    refresh_cadence: Mapped[str | None] = mapped_column(String(100))

    # Retrieval and ingestion
    file_format: Mapped[str | None] = mapped_column(String(50))
    download_method: Mapped[str | None] = mapped_column(String(300))
    checksum_sha256: Mapped[str | None] = mapped_column(String(64))
    ingestion_status: Mapped[IngestionStatus] = mapped_column(
        str_enum(IngestionStatus, "ingestion_status"),
        nullable=False,
        default=IngestionStatus.PLANNED,
    )
    ingestion_status_message: Mapped[str | None] = mapped_column(Text)
    last_ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    quality_notes: Mapped[str | None] = mapped_column(Text)

    # Spatial data governance (Phase 2)
    source_organization: Mapped[str | None] = mapped_column(
        String(300), comment="Organisation that produced the data, if different from publisher"
    )
    publication_date: Mapped[date | None] = mapped_column(Date)
    license_evidence_uri: Mapped[str | None] = mapped_column(
        String(1000), comment="Internal location of the archived licence snapshot; never served"
    )
    license_evidence_sha256: Mapped[str | None] = mapped_column(String(64))
    attribution: Mapped[str | None] = mapped_column(Text, comment="Required attribution text")
    commercial_use: Mapped[UsePermission] = mapped_column(
        str_enum(UsePermission, "commercial_use"), nullable=False, default=UsePermission.UNKNOWN
    )
    redistribution: Mapped[UsePermission] = mapped_column(
        str_enum(UsePermission, "redistribution"), nullable=False, default=UsePermission.UNKNOWN
    )
    access_classification: Mapped[AccessClassification] = mapped_column(
        str_enum(AccessClassification, "access_classification"),
        nullable=False,
        default=AccessClassification.OPEN,
    )
    quality_status: Mapped[QualityStatus] = mapped_column(
        str_enum(QualityStatus, "quality_status"),
        nullable=False,
        default=QualityStatus.NOT_ASSESSED,
    )
    crs: Mapped[str | None] = mapped_column(String(100))
    processing_version: Mapped[str | None] = mapped_column(String(100))
    intended_uses: Mapped[str | None] = mapped_column(Text)
    prohibited_uses: Mapped[str | None] = mapped_column(Text)

    source: Mapped[Source] = relationship(back_populates="datasets")
    governance_events: Mapped[list["GovernanceEvent"]] = relationship(
        back_populates="dataset", order_by="GovernanceEvent.id"
    )
    variables: Mapped[list["DatasetVariable"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan", order_by="DatasetVariable.code"
    )
    ingestion_runs: Mapped[list["IngestionRun"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "temporal_coverage_end IS NULL OR temporal_coverage_start IS NULL "
            "OR temporal_coverage_end >= temporal_coverage_start",
            name="temporal_coverage_order",
        ),
        CheckConstraint(
            "checksum_sha256 IS NULL OR checksum_sha256 ~ '^[0-9a-f]{64}$'",
            name="checksum_sha256_format",
        ),
        CheckConstraint(
            "license_status <> 'verified' "
            "OR (license_name IS NOT NULL AND license_verified_by IS NOT NULL "
            "AND license_verified_at IS NOT NULL)",
            name="verified_license_has_evidence",
        ),
        CheckConstraint(
            "license_evidence_sha256 IS NULL OR license_evidence_sha256 ~ '^[0-9a-f]{64}$'",
            name="license_evidence_sha256_format",
        ),
    )


class DatasetVariable(Base):
    """A variable published in a dataset. Every variable must declare an explicit unit."""

    __tablename__ = "dataset_variables"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="UCUM-style unit string; use '1' for dimensionless and 'n/a' for non-numeric",
    )
    value_type: Mapped[VariableValueType] = mapped_column(
        str_enum(VariableValueType, "variable_value_type"), nullable=False
    )

    dataset: Mapped[Dataset] = relationship(back_populates="variables")

    __table_args__ = (
        UniqueConstraint("dataset_id", "code"),
        CheckConstraint("length(trim(unit)) > 0", name="unit_not_blank"),
        CheckConstraint("value_type <> 'numeric' OR unit <> 'n/a'", name="numeric_requires_unit"),
    )


class IngestionRun(Base):
    """One execution of an import pipeline for a dataset, kept for audit and reproducibility."""

    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[IngestionRunStatus] = mapped_column(
        str_enum(IngestionRunStatus, "ingestion_run_status"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    records_loaded: Mapped[int | None] = mapped_column(Integer)
    input_checksum_sha256: Mapped[str | None] = mapped_column(String(64))
    code_version: Mapped[str | None] = mapped_column(String(100))
    parameters: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    message: Mapped[str | None] = mapped_column(Text)

    # Geographic processing runs (Phase 2)
    pipeline: Mapped[str | None] = mapped_column(
        String(50), comment="e.g. boundaries, vector_features, raster"
    )
    stage: Mapped[RunStage | None] = mapped_column(str_enum(RunStage, "run_stage"))
    source_version: Mapped[str | None] = mapped_column(String(100))
    output_checksum_sha256: Mapped[str | None] = mapped_column(String(64))
    run_manifest: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, comment="Machine-readable run manifest (also written to disk/object storage)"
    )

    dataset: Mapped[Dataset] = relationship(back_populates="ingestion_runs")


class GovernanceEvent(Base):
    """Append-only record of assurance decisions (grant or revoke a milestone) for a dataset.

    The current state of a milestone is the latest event for it. Rows can never be updated or
    deleted (enforced by a trigger), so the full decision history is preserved.
    """

    __tablename__ = "governance_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    milestone: Mapped[AssuranceMilestone] = mapped_column(
        str_enum(AssuranceMilestone, "assurance_milestone"), nullable=False
    )
    action: Mapped[GovernanceAction] = mapped_column(
        str_enum(GovernanceAction, "governance_action"), nullable=False
    )
    actor: Mapped[str] = mapped_column(String(200), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    evidence: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)

    dataset: Mapped[Dataset] = relationship(back_populates="governance_events")

    __table_args__ = (
        Index("ix_governance_events_dataset_milestone", "dataset_id", "milestone", "id"),
        CheckConstraint("length(trim(actor)) > 0", name="actor_not_blank"),
    )
