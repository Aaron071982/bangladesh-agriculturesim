"""Phase 6 tables: FAOSTAT food balance, scenarios, simulation runs/outputs, and audit events.

Security & scientific-integrity invariants enforced at schema level:
- `scenarios` and `simulation_outputs` always tag `data_nature = 'scenario'` and
  `is_hypothetical = True`, with ordered 80%/95% uncertainty bounds (`SCI-04`).
- `simulation_runs` persist deterministic `seed`, `code_version`, `dataset_checksums`, and
  `execution_ms` for exact reproducibility (`REPRO-01`, `REPRO-02`).
- `audit_events` is strictly append-only (`AUD-01`): protected by a PostgreSQL BEFORE UPDATE OR
  DELETE trigger and role privilege restrictions.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.db.models.catalog import Dataset, str_enum
from app.db.models.geography import AdminUnit, BoundaryVersion
from app.db.models.intelligence import Crop
from app.domain import (
    DataNature,
    ForecastHorizonType,
    ScenarioScope,
    SimulationRunKind,
    SimulationRunStatus,
    UserRole,
)


class FoodBalanceRecord(TimestampMixin, Base):
    """National staple commodity food balance sheet from FAOSTAT (FOOD-01/02/03)."""

    __tablename__ = "food_balance_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    item_code: Mapped[str] = mapped_column(String(64), nullable=False)
    item_name: Mapped[str] = mapped_column(String(200), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    production_kt: Mapped[float | None] = mapped_column(Float, nullable=True)
    import_kt: Mapped[float | None] = mapped_column(Float, nullable=True)
    export_kt: Mapped[float | None] = mapped_column(Float, nullable=True)
    stock_variation_kt: Mapped[float | None] = mapped_column(Float, nullable=True)
    domestic_supply_kt: Mapped[float | None] = mapped_column(Float, nullable=True)
    food_kt: Mapped[float | None] = mapped_column(Float, nullable=True)
    food_supply_kg_capita_yr: Mapped[float | None] = mapped_column(Float, nullable=True)
    food_supply_kcal_capita_day: Mapped[float | None] = mapped_column(Float, nullable=True)
    import_dependency_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    self_sufficiency_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_nature: Mapped[DataNature] = mapped_column(
        str_enum(DataNature, "data_nature"), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    dataset: Mapped[Dataset] = relationship()

    __table_args__ = (
        UniqueConstraint("dataset_id", "item_code", "year", name="uq_food_balance_key"),
        Index("ix_food_balance_item_year", "item_code", "year"),
    )


class Scenario(TimestampMixin, Base):
    """Hypothetical policy or climate scenario definition (SIM-01, SIM-04)."""

    __tablename__ = "scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    admin_unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("admin_units.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
        comment="NULL indicates national (all 64 districts) scenario scope",
    )
    scope: Mapped[ScenarioScope] = mapped_column(
        str_enum(ScenarioScope, "scenario_scope"),
        nullable=False,
        default=ScenarioScope.SINGLE,
        server_default=ScenarioScope.SINGLE.value,
        comment="single: one district, or the country as one unit; all_districts: each alone",
    )
    boundary_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("boundary_versions.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
        comment="NULL only for older national scenarios whose version cannot be told",
    )
    crop_id: Mapped[int] = mapped_column(
        ForeignKey("crops.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    target_period_label: Mapped[str] = mapped_column(String(32), nullable=False)
    horizon_type: Mapped[ForecastHorizonType] = mapped_column(
        str_enum(ForecastHorizonType, "forecast_horizon_type"), nullable=False
    )
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    assumptions: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    created_by: Mapped[str] = mapped_column(String(150), nullable=False)
    created_role: Mapped[UserRole] = mapped_column(str_enum(UserRole, "user_role"), nullable=False)
    data_nature: Mapped[DataNature] = mapped_column(
        str_enum(DataNature, "data_nature"), nullable=False, default=DataNature.SCENARIO
    )
    is_hypothetical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    admin_unit: Mapped[AdminUnit | None] = relationship()
    boundary_version: Mapped[BoundaryVersion | None] = relationship()
    crop: Mapped[Crop] = relationship()
    runs: Mapped[list["SimulationRun"]] = relationship(
        back_populates="scenario", order_by="SimulationRun.id.desc()"
    )

    __table_args__ = (
        CheckConstraint("data_nature = 'scenario'", name="scenario_data_nature"),
        CheckConstraint("is_hypothetical = true", name="scenario_always_hypothetical"),
        CheckConstraint(
            "scope = 'single' OR admin_unit_id IS NULL", name="all_districts_names_none"
        ),
    )


class SimulationRun(TimestampMixin, Base):
    """One reproducible execution of a policy scenario (SIM-01, REPRO-01/02, PLAT-13)."""

    __tablename__ = "simulation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scenario_id: Mapped[int] = mapped_column(
        ForeignKey("scenarios.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    run_kind: Mapped[SimulationRunKind] = mapped_column(
        str_enum(SimulationRunKind, "simulation_run_kind"),
        nullable=False,
        default=SimulationRunKind.SINGLE,
        server_default=SimulationRunKind.SINGLE.value,
    )
    parent_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("simulation_runs.id", ondelete="RESTRICT")
    )
    admin_unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("admin_units.id", ondelete="RESTRICT"),
        index=True,
        comment="Set for district runs of a batch; otherwise see the scenario",
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    baseline_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB(none_as_null=True),
        comment="The exact inputs this run used; a batch holds its food balance",
    )
    baseline_sha256: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[SimulationRunStatus] = mapped_column(
        str_enum(SimulationRunStatus, "simulation_run_status"),
        nullable=False,
        default=SimulationRunStatus.QUEUED,
    )
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    code_version: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version_slug: Mapped[str] = mapped_column(String(150), nullable=False)
    dataset_checksums: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False)
    execution_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by: Mapped[str] = mapped_column(String(150), nullable=False)
    requested_role: Mapped[UserRole] = mapped_column(
        str_enum(UserRole, "user_role"), nullable=False
    )
    summary_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    scenario: Mapped[Scenario] = relationship(back_populates="runs")
    outputs: Mapped[list["SimulationOutput"]] = relationship(
        back_populates="run", order_by="SimulationOutput.id"
    )

    __table_args__ = (
        Index("ix_simulation_runs_scenario_status", "scenario_id", "status"),
        UniqueConstraint("parent_run_id", "admin_unit_id", name="uq_simulation_runs_parent_unit"),
        Index(
            "uq_simulation_runs_one_active_batch",
            "run_kind",
            unique=True,
            postgresql_where=text("run_kind = 'batch' AND status IN ('queued', 'running')"),
        ),
        CheckConstraint(
            "(run_kind = 'district') = (parent_run_id IS NOT NULL) "
            "AND (parent_run_id IS NULL) = (admin_unit_id IS NULL)",
            name="district_has_parent_and_unit",
        ),
    )


class SimulationOutput(TimestampMixin, Base):
    """Metric-level baseline vs scenario output row with uncertainty intervals (SIM-01, SCI-04)."""

    __tablename__ = "simulation_outputs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("simulation_runs.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    admin_unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("admin_units.id", ondelete="RESTRICT"), nullable=True
    )
    metric_code: Mapped[str] = mapped_column(String(64), nullable=False)
    metric_label: Mapped[str] = mapped_column(String(200), nullable=False)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    baseline_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    scenario_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    delta_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    delta_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    lower_80: Mapped[float | None] = mapped_column(Float, nullable=True)
    upper_80: Mapped[float | None] = mapped_column(Float, nullable=True)
    lower_95: Mapped[float | None] = mapped_column(Float, nullable=True)
    upper_95: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_nature: Mapped[DataNature] = mapped_column(
        str_enum(DataNature, "data_nature"), nullable=False, default=DataNature.SCENARIO
    )
    is_hypothetical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    run: Mapped[SimulationRun] = relationship(back_populates="outputs")
    admin_unit: Mapped[AdminUnit | None] = relationship()

    __table_args__ = (
        CheckConstraint("length(trim(unit)) > 0", name="unit_not_blank"),
        CheckConstraint("data_nature = 'scenario'", name="output_data_nature"),
        CheckConstraint(
            "lower_95 IS NULL OR ("
            "lower_95 <= lower_80 AND lower_80 <= scenario_value "
            "AND scenario_value <= upper_80 AND upper_80 <= upper_95)",
            name="output_uncertainty_order",
        ),
        UniqueConstraint("run_id", "metric_code", name="uq_simulation_outputs_run_metric"),
    )


class AuditEvent(Base):
    """Append-only security & workflow audit log (AUD-01). UPDATE/DELETE blocked by DB trigger."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    actor_id: Mapped[str] = mapped_column(String(150), nullable=False)
    actor_role: Mapped[UserRole] = mapped_column(str_enum(UserRole, "user_role"), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
