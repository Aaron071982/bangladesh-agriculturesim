"""Phase 3 intelligence tables: crops, observations, model_versions, and forecasts.

Scientific-integrity rules enforced at the schema level:
- Unknown observation values stay NULL (never zero-filled).
- Every observation links to a DatasetVariable (whose unit is non-blank in the DB)
  and carries an explicit `data_nature` and `quality_flag`.
- Every Forecast carries explicit uncertainty bounds (`lower_80`, `upper_80`,
  `lower_95`, `upper_95`), `unit`, `horizon_type`, and links to a `ModelVersion`
  holding a complete validated model card.
"""

from datetime import date
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Float,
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
from app.db.models.catalog import Dataset, DatasetVariable, str_enum
from app.db.models.geography import AdminUnit
from app.domain import (
    CropSeason,
    DataNature,
    ForecastHorizonType,
    ObservationQualityFlag,
)


class Crop(TimestampMixin, Base):
    """Controlled catalog of crops tracked by the digital twin."""

    __tablename__ = "crops"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(200), nullable=False)
    name_bn: Mapped[str | None] = mapped_column(String(200))
    season: Mapped[CropSeason] = mapped_column(str_enum(CropSeason, "crop_season"), nullable=False)
    growing_window: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    is_pilot: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (CheckConstraint("length(trim(code)) > 0", name="code_not_blank"),)


class Observation(TimestampMixin, Base):
    """Spatially and temporally explicit observation (crop, climate, or water series).

    Missing measurements stay NULL in `value`; zero-filling is forbidden.
    """

    __tablename__ = "observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    variable_id: Mapped[int] = mapped_column(
        ForeignKey("dataset_variables.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    admin_unit_id: Mapped[int] = mapped_column(
        ForeignKey("admin_units.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    crop_id: Mapped[int | None] = mapped_column(
        ForeignKey("crops.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    period_label: Mapped[str] = mapped_column(
        String(32), nullable=False, comment="e.g. '2023-24' for crop-year or '2024-03' for month"
    )
    value: Mapped[float | None] = mapped_column(
        Float, nullable=True, comment="NULL when unknown or missing; never zero-filled"
    )
    data_nature: Mapped[DataNature] = mapped_column(
        str_enum(DataNature, "data_nature"), nullable=False
    )
    quality_flag: Mapped[ObservationQualityFlag] = mapped_column(
        str_enum(ObservationQualityFlag, "observation_quality_flag"),
        nullable=False,
        default=ObservationQualityFlag.OK,
    )
    quality_notes: Mapped[str | None] = mapped_column(Text)
    source_page: Mapped[str | None] = mapped_column(String(64))
    source_url: Mapped[str | None] = mapped_column(String(1000))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    dataset: Mapped[Dataset] = relationship()
    variable: Mapped[DatasetVariable] = relationship()
    admin_unit: Mapped[AdminUnit] = relationship()
    crop: Mapped[Crop | None] = relationship()

    __table_args__ = (
        CheckConstraint("period_end >= period_start", name="period_order"),
        CheckConstraint("length(trim(period_label)) > 0", name="period_label_not_blank"),
        UniqueConstraint(
            "dataset_id",
            "variable_id",
            "admin_unit_id",
            "crop_id",
            "period_label",
            name="uq_observations_key",
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_observations_unit_var_period", "admin_unit_id", "variable_id", "period_start"),
        Index("ix_observations_crop_period", "crop_id", "period_label"),
    )


class ModelVersion(TimestampMixin, Base):
    """Registered forecasting/statistical model with full model card and backtest metrics."""

    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(150), nullable=False)
    target_variable: Mapped[str] = mapped_column(String(100), nullable=False)
    target_unit: Mapped[str] = mapped_column(String(64), nullable=False)
    crop_id: Mapped[int] = mapped_column(
        ForeignKey("crops.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    training_start: Mapped[date] = mapped_column(Date, nullable=False)
    training_end: Mapped[date] = mapped_column(Date, nullable=False)
    split_strategy: Mapped[str] = mapped_column(String(64), nullable=False)
    horizon_type: Mapped[ForecastHorizonType] = mapped_column(
        str_enum(ForecastHorizonType, "forecast_horizon_type"), nullable=False
    )
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    is_baseline: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    beats_baselines: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    artifact_uri: Mapped[str | None] = mapped_column(String(1000))
    model_card: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    backtest_metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    dataset_checksums: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    crop: Mapped[Crop] = relationship()
    forecasts: Mapped[list["Forecast"]] = relationship(
        back_populates="model_version", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("length(trim(slug)) > 0", name="slug_not_blank"),
        CheckConstraint("length(trim(target_unit)) > 0", name="target_unit_not_blank"),
        CheckConstraint("training_end > training_start", name="training_window_order"),
    )


class Forecast(TimestampMixin, Base):
    """Out-of-sample backtest or forward forecast record with explicit uncertainty intervals."""

    __tablename__ = "forecasts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_version_id: Mapped[int] = mapped_column(
        ForeignKey("model_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    admin_unit_id: Mapped[int] = mapped_column(
        ForeignKey("admin_units.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    crop_id: Mapped[int] = mapped_column(
        ForeignKey("crops.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    variable_code: Mapped[str] = mapped_column(String(100), nullable=False)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    period_label: Mapped[str] = mapped_column(String(32), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    horizon_type: Mapped[ForecastHorizonType] = mapped_column(
        str_enum(ForecastHorizonType, "forecast_horizon_type"), nullable=False
    )
    data_nature: Mapped[DataNature] = mapped_column(
        str_enum(DataNature, "data_nature"), nullable=False
    )
    point_estimate: Mapped[float] = mapped_column(Float, nullable=False)
    lower_80: Mapped[float] = mapped_column(Float, nullable=False)
    upper_80: Mapped[float] = mapped_column(Float, nullable=False)
    lower_95: Mapped[float] = mapped_column(Float, nullable=False)
    upper_95: Mapped[float] = mapped_column(Float, nullable=False)
    actual_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_backtest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_pilot_district: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    model_version: Mapped[ModelVersion] = relationship(back_populates="forecasts")
    admin_unit: Mapped[AdminUnit] = relationship()
    crop: Mapped[Crop] = relationship()

    __table_args__ = (
        CheckConstraint("period_end >= period_start", name="period_order"),
        CheckConstraint("length(trim(unit)) > 0", name="unit_not_blank"),
        CheckConstraint(
            "lower_95 <= lower_80 AND lower_80 <= point_estimate "
            "AND point_estimate <= upper_80 AND upper_80 <= upper_95",
            name="uncertainty_ordering",
        ),
        UniqueConstraint(
            "model_version_id",
            "admin_unit_id",
            "variable_code",
            "period_label",
            "is_backtest",
            name="uq_forecasts_key",
        ),
        Index("ix_forecasts_model_unit", "model_version_id", "admin_unit_id"),
    )
