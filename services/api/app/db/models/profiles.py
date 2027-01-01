"""Computed per-unit landscape metrics behind the map unit profiles."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.db.models.catalog import Dataset, IngestionRun, str_enum
from app.db.models.geography import AdminUnit
from app.domain import DataNature


class AdminUnitMetric(TimestampMixin, Base):
    """One sourced number or label per administrative unit, or the reason there is none."""

    __tablename__ = "admin_unit_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admin_unit_id: Mapped[int] = mapped_column(
        ForeignKey("admin_units.id", ondelete="CASCADE"), nullable=False
    )
    metric_code: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[float | None] = mapped_column(Float)
    value_text: Mapped[str | None] = mapped_column(String(64))
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    period_label: Mapped[str] = mapped_column(String(32), nullable=False)
    data_nature: Mapped[DataNature] = mapped_column(
        str_enum(DataNature, "data_nature"), nullable=False
    )
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    ingestion_run_id: Mapped[int] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    null_reason: Mapped[str | None] = mapped_column(
        Text, comment="Why there is no value; set exactly when value and value_text are NULL"
    )
    method_note: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    admin_unit: Mapped[AdminUnit] = relationship()
    dataset: Mapped[Dataset] = relationship()
    ingestion_run: Mapped[IngestionRun] = relationship()

    __table_args__ = (
        UniqueConstraint("admin_unit_id", "metric_code", name="uq_admin_unit_metrics_unit_metric"),
        Index("ix_admin_unit_metrics_metric_code", "metric_code"),
        CheckConstraint("num_nonnulls(value, value_text, null_reason) = 1", name="value_or_reason"),
        CheckConstraint("length(trim(unit)) > 0", name="unit_not_blank"),
    )
