"""Spatial layers, their published versions, and the artifacts behind them.

A *layer* is a stable, user-facing map layer (e.g. ``admin-boundaries``). A *publication* makes
one artifact version of that layer available to an audience. Artifacts are boundary versions,
vector feature sets or spatial assets (COG rasters, PMTiles, terrain tilesets). Publications are
never deleted; rolling back creates a new publication of an earlier artifact.
"""

from datetime import date, datetime
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.db.models.catalog import Dataset, str_enum
from app.db.models.geography import BoundaryVersion
from app.domain import (
    AccessClassification,
    AssetKind,
    AssetRole,
    LayerCategory,
    LayerKind,
    LayerTemporalType,
    PublicationAudience,
    PublicationStatus,
    QaSeverity,
)


class SpatialLayer(TimestampMixin, Base):
    __tablename__ = "spatial_layers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[LayerKind] = mapped_column(str_enum(LayerKind, "layer_kind"), nullable=False)
    category: Mapped[LayerCategory] = mapped_column(
        str_enum(LayerCategory, "layer_category"), nullable=False
    )
    dataset_id: Mapped[int | None] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"),
        comment="Dataset of the current publication; NULL while the layer is only planned",
    )
    planned_source: Mapped[str | None] = mapped_column(
        Text, comment="Intended source for a layer whose data have not been acquired"
    )
    access_classification: Mapped[AccessClassification] = mapped_column(
        str_enum(AccessClassification, "access_classification"),
        nullable=False,
        default=AccessClassification.OPEN,
        comment="restricted/confidential layers are listed but never served",
    )
    legend: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    style: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, comment="Engine-neutral style hints (colours, line widths)"
    )
    intended_use: Mapped[str | None] = mapped_column(Text)
    limitations: Mapped[str | None] = mapped_column(Text)
    default_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_opacity: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    min_zoom: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    max_zoom: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=22)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    supports_3d: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    temporal_type: Mapped[LayerTemporalType] = mapped_column(
        str_enum(LayerTemporalType, "layer_temporal_type"),
        nullable=False,
        default=LayerTemporalType.STATIC,
    )
    reference_date: Mapped[date | None] = mapped_column(Date)
    observation_start: Mapped[date | None] = mapped_column(Date)
    observation_end: Mapped[date | None] = mapped_column(Date)
    update_frequency: Mapped[str | None] = mapped_column(String(100))
    available_timestamps: Mapped[list[str] | None] = mapped_column(
        JSONB, comment="ISO timestamps when the layer is a time series; otherwise NULL"
    )

    dataset: Mapped[Dataset | None] = relationship()
    publications: Mapped[list["LayerPublication"]] = relationship(
        back_populates="layer", order_by="LayerPublication.id"
    )

    __table_args__ = (
        CheckConstraint("slug ~ '^[a-z0-9][a-z0-9-]*$'", name="slug_format"),
        CheckConstraint("default_opacity >= 0 AND default_opacity <= 1", name="opacity_range"),
        CheckConstraint("min_zoom >= 0 AND max_zoom <= 24 AND min_zoom <= max_zoom", name="zoom"),
    )


class VectorFeatureSet(Base):
    """An immutable, versioned set of vector features derived from a dataset (e.g. rivers)."""

    __tablename__ = "vector_feature_sets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    version: Mapped[str] = mapped_column(String(100), nullable=False)
    geometry_type: Mapped[str] = mapped_column(String(30), nullable=False)
    feature_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_checksum_sha256: Mapped[str | None] = mapped_column(String(64))
    ingestion_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="SET NULL")
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    clip_boundary_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("boundary_versions.id", ondelete="RESTRICT"),
        comment="COD-AB (or DEMO) release used to select intersecting features",
    )
    source_feature_count: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )

    dataset: Mapped[Dataset] = relationship()
    clip_boundary_version: Mapped[BoundaryVersion | None] = relationship()

    __table_args__ = (UniqueConstraint("dataset_id", "version"),)


class VectorFeature(Base):
    __tablename__ = "vector_features"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    feature_set_id: Mapped[int] = mapped_column(
        ForeignKey("vector_feature_sets.id", ondelete="CASCADE"), nullable=False
    )
    source_feature_id: Mapped[str] = mapped_column(String(64), nullable=False)
    properties: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    min_zoom: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, comment="Lowest zoom at which it is drawn"
    )
    geom_source_3857: Mapped[Any | None] = mapped_column(
        Geometry("GEOMETRY", srid=3857, spatial_index=True),
        comment="Original intersecting geometry; not clipped. Used for network identity.",
    )
    geom_display_3857: Mapped[Any | None] = mapped_column(
        Geometry("GEOMETRY", srid=3857, spatial_index=True),
        comment="Clipped to the processing boundary for map display; not for routing.",
    )
    geom_3857: Mapped[Any] = mapped_column(
        Geometry("GEOMETRY", srid=3857, spatial_index=True),
        nullable=False,
        comment="Simplified rendering geometry served as vector tiles",
    )

    __table_args__ = (
        UniqueConstraint("feature_set_id", "source_feature_id"),
        Index("ix_vector_features_set_zoom", "feature_set_id", "min_zoom"),
    )


class SpatialAsset(Base):
    """A file-based spatial artifact: Cloud-Optimised GeoTIFF, PMTiles archive or terrain
    tileset. `storage_key` is internal and never returned by the API."""

    __tablename__ = "spatial_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    version: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[AssetKind] = mapped_column(str_enum(AssetKind, "asset_kind"), nullable=False)
    role: Mapped[AssetRole] = mapped_column(str_enum(AssetRole, "asset_role"), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(1000), nullable=False)
    media_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    crs: Mapped[str] = mapped_column(String(100), nullable=False)
    bbox: Mapped[Any] = mapped_column(
        Geometry("POLYGON", srid=4326, spatial_index=True),
        nullable=False,
        comment="Footprint in EPSG:4326",
    )
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    band_count: Mapped[int | None] = mapped_column(SmallInteger)
    dtype: Mapped[str | None] = mapped_column(String(20))
    nodata: Mapped[float | None] = mapped_column(Float)
    resolution_x: Mapped[float | None] = mapped_column(Float)
    resolution_y: Mapped[float | None] = mapped_column(Float)
    resolution_unit: Mapped[str | None] = mapped_column(String(20))
    overview_levels: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    vertical_datum: Mapped[str | None] = mapped_column(String(100))
    min_zoom: Mapped[int | None] = mapped_column(SmallInteger)
    max_zoom: Mapped[int | None] = mapped_column(SmallInteger)
    class_legend: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    class_histogram: Mapped[dict[str, int] | None] = mapped_column(JSONB)
    processing_history: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    reference_year: Mapped[int | None] = mapped_column(Integer)
    resampling: Mapped[str | None] = mapped_column(
        String(40), comment="Resampling used for derived rasters; nearest for categorical"
    )
    acquired_on: Mapped[date | None] = mapped_column(Date)
    ingestion_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="SET NULL")
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )

    dataset: Mapped[Dataset] = relationship()

    __table_args__ = (
        UniqueConstraint("dataset_id", "version", "role"),
        CheckConstraint("checksum_sha256 ~ '^[0-9a-f]{64}$'", name="checksum_format"),
        CheckConstraint("size_bytes >= 0", name="size_nonnegative"),
        CheckConstraint(
            "role <> 'dem' OR vertical_datum IS NOT NULL", name="dem_requires_vertical_datum"
        ),
    )


class LayerPublication(Base):
    """Makes exactly one artifact of a layer available to an audience under a version string.

    Rows are immutable except for the status transitions active -> superseded/withdrawn
    (enforced by a trigger). At most one active publication per layer.
    """

    __tablename__ = "layer_publications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    layer_id: Mapped[int] = mapped_column(
        ForeignKey("spatial_layers.id", ondelete="RESTRICT"), nullable=False
    )
    version: Mapped[str] = mapped_column(String(100), nullable=False)
    audience: Mapped[PublicationAudience] = mapped_column(
        str_enum(PublicationAudience, "publication_audience"), nullable=False
    )
    status: Mapped[PublicationStatus] = mapped_column(
        str_enum(PublicationStatus, "publication_status"), nullable=False
    )
    boundary_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("boundary_versions.id", ondelete="RESTRICT")
    )
    feature_set_id: Mapped[int | None] = mapped_column(
        ForeignKey("vector_feature_sets.id", ondelete="RESTRICT")
    )
    asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("spatial_assets.id", ondelete="RESTRICT")
    )
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    published_by: Mapped[str] = mapped_column(String(200), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_by: Mapped[str | None] = mapped_column(String(200))
    rollback_of: Mapped[int | None] = mapped_column(
        ForeignKey("layer_publications.id", ondelete="RESTRICT"),
        comment="Set when this publication re-publishes an earlier one",
    )
    notes: Mapped[str | None] = mapped_column(Text)

    layer: Mapped[SpatialLayer] = relationship(back_populates="publications")

    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(boundary_version_id, feature_set_id, asset_id) = 1",
            name="exactly_one_artifact",
        ),
        CheckConstraint("length(trim(published_by)) > 0", name="publisher_not_blank"),
        CheckConstraint("version ~ '^[A-Za-z0-9][A-Za-z0-9._-]*$'", name="version_format"),
        CheckConstraint("(status = 'active') = (ended_at IS NULL)", name="ended_iff_not_active"),
        Index(
            "uq_layer_publications_one_active",
            "layer_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("ix_layer_publications_layer_version", "layer_id", "version"),
    )


class SpatialQualityAssessment(Base):
    """One quality check result (pass/warning/fail) for an artifact, from a processing run."""

    __tablename__ = "spatial_quality_assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    ingestion_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="SET NULL"), index=True
    )
    boundary_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("boundary_versions.id", ondelete="CASCADE")
    )
    feature_set_id: Mapped[int | None] = mapped_column(
        ForeignKey("vector_feature_sets.id", ondelete="CASCADE")
    )
    asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("spatial_assets.id", ondelete="CASCADE")
    )
    check_name: Mapped[str] = mapped_column(String(100), nullable=False)
    severity: Mapped[QaSeverity] = mapped_column(
        str_enum(QaSeverity, "qa_severity"), nullable=False
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metrics: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    tolerance: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
