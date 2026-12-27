"""Administrative geography: division > district > upazila, versioned by boundary release."""

from datetime import date, datetime
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.db.models.catalog import Dataset, str_enum
from app.domain import AdminLevel, AliasType, CodeSystem


class BoundaryVersion(TimestampMixin, Base):
    """A specific release of administrative boundaries, tied to the dataset it was imported from.

    Administrative geographies change over time; observations must reference the boundary
    version they were reported against.
    """

    __tablename__ = "boundary_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    dataset: Mapped[Dataset] = relationship()
    admin_units: Mapped[list["AdminUnit"]] = relationship(
        back_populates="boundary_version", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from",
            name="validity_order",
        ),
        Index(
            "uq_boundary_versions_single_default",
            "is_default",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )


class AdminEntity(Base):
    """A real-world administrative unit, stable across boundary versions.

    `admin_units` rows are version-specific snapshots; each points at the entity it represents.
    Matching a new release's units to existing entities uses the code crosswalk (same code system,
    code and level) and is recorded by the importer; splits and merges create new entities.
    """

    __tablename__ = "admin_entities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    level: Mapped[AdminLevel] = mapped_column(str_enum(AdminLevel, "admin_level"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class AdminUnit(TimestampMixin, Base):
    __tablename__ = "admin_units"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    boundary_version_id: Mapped[int] = mapped_column(
        ForeignKey("boundary_versions.id", ondelete="CASCADE"), nullable=False
    )
    level: Mapped[AdminLevel] = mapped_column(str_enum(AdminLevel, "admin_level"), nullable=False)
    code: Mapped[str] = mapped_column(
        String(32), nullable=False, comment="Source administrative code, e.g. a P-code"
    )
    name_en: Mapped[str] = mapped_column(String(200), nullable=False)
    name_bn: Mapped[str | None] = mapped_column(String(200))
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("admin_units.id", ondelete="RESTRICT"), index=True
    )
    geom: Mapped[Any | None] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326, spatial_index=True)
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    entity_id: Mapped[int | None] = mapped_column(
        ForeignKey("admin_entities.id", ondelete="RESTRICT"), index=True
    )
    geom_sha256: Mapped[str | None] = mapped_column(
        String(64), comment="SHA-256 of the stored geometry (WKB), for change detection"
    )
    label_point: Mapped[Any | None] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=False),
        comment="ST_PointOnSurface(geom): always inside the unit; used for labels and fly-to",
    )
    source_area_sqkm: Mapped[float | None] = mapped_column(
        Float, comment="Area reported by the source (not recomputed)"
    )
    valid_on: Mapped[date | None] = mapped_column(Date, comment="Source-reported validity date")

    entity: Mapped[AdminEntity | None] = relationship()
    boundary_version: Mapped[BoundaryVersion] = relationship(back_populates="admin_units")
    parent: Mapped["AdminUnit | None"] = relationship(
        remote_side="AdminUnit.id", back_populates="children"
    )
    children: Mapped[list["AdminUnit"]] = relationship(back_populates="parent")

    __table_args__ = (
        UniqueConstraint("boundary_version_id", "code"),
        Index("ix_admin_units_version_level", "boundary_version_id", "level"),
        CheckConstraint("(level = 'division') = (parent_id IS NULL)", name="division_is_root"),
        CheckConstraint("length(trim(code)) > 0", name="code_not_blank"),
        CheckConstraint(
            "geom_sha256 IS NULL OR geom_sha256 ~ '^[0-9a-f]{64}$'", name="geom_sha256_format"
        ),
        Index(
            "ix_admin_units_name_en_trgm",
            text("lower(name_en) gin_trgm_ops"),
            postgresql_using="gin",
        ),
    )


class AdminCode(Base):
    """Code crosswalk: every code a unit carries in each code system (P-code, BBS geocode, ...).

    A code is unique within (boundary version, code system); codes are copied from the source,
    never derived.
    """

    __tablename__ = "admin_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admin_unit_id: Mapped[int] = mapped_column(
        ForeignKey("admin_units.id", ondelete="CASCADE"), nullable=False, index=True
    )
    boundary_version_id: Mapped[int] = mapped_column(
        ForeignKey("boundary_versions.id", ondelete="CASCADE"), nullable=False
    )
    code_system: Mapped[CodeSystem] = mapped_column(
        str_enum(CodeSystem, "code_system"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_dataset_id: Mapped[int | None] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT")
    )

    unit: Mapped[AdminUnit] = relationship()
    boundary_version: Mapped[BoundaryVersion] = relationship()

    __table_args__ = (
        UniqueConstraint("boundary_version_id", "code_system", "code"),
        UniqueConstraint("admin_unit_id", "code_system"),
        Index("ix_admin_codes_lookup", "code_system", "code"),
        CheckConstraint("length(trim(code)) > 0", name="code_not_blank"),
    )


class AdminNameAlias(Base):
    """Alternative or historical names reported by a source. Never machine-generated."""

    __tablename__ = "admin_name_aliases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admin_unit_id: Mapped[int] = mapped_column(
        ForeignKey("admin_units.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    lang: Mapped[str] = mapped_column(String(8), nullable=False, comment="BCP 47, e.g. en, bn")
    alias_type: Mapped[AliasType] = mapped_column(str_enum(AliasType, "alias_type"), nullable=False)
    source_dataset_id: Mapped[int | None] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT")
    )
    source_note: Mapped[str | None] = mapped_column(Text, comment="Where in the source it appears")
    valid_on: Mapped[date | None] = mapped_column(Date)

    __table_args__ = (
        UniqueConstraint("admin_unit_id", "lang", "name"),
        Index(
            "ix_admin_name_aliases_name_trgm",
            text("lower(name) gin_trgm_ops"),
            postgresql_using="gin",
        ),
        CheckConstraint("length(trim(name)) > 0", name="name_not_blank"),
    )


class AdminGeometryRepair(Base):
    """Every geometry repair applied during import, with the original geometry preserved."""

    __tablename__ = "admin_geometry_repairs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admin_unit_id: Mapped[int] = mapped_column(
        ForeignKey("admin_units.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ingestion_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="SET NULL")
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False, comment="Validity problem found")
    method: Mapped[str] = mapped_column(String(100), nullable=False)
    original_geom: Mapped[Any] = mapped_column(
        Geometry("GEOMETRY", srid=4326, spatial_index=False), nullable=False
    )
    original_wkb_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    area_change_ratio: Mapped[float | None] = mapped_column(Float)


class AdminUnitSimplified(Base):
    """Precomputed generalised geometry per zoom band, in Web Mercator for tile generation."""

    __tablename__ = "admin_unit_simplified"

    admin_unit_id: Mapped[int] = mapped_column(
        ForeignKey("admin_units.id", ondelete="CASCADE"), primary_key=True
    )
    tolerance_m: Mapped[float] = mapped_column(Float, primary_key=True)
    geom_3857: Mapped[Any] = mapped_column(
        Geometry("MULTIPOLYGON", srid=3857, spatial_index=True), nullable=False
    )
