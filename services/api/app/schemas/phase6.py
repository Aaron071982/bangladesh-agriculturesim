"""Pydantic schemas for Phase 6 Policy Laboratory, Food Balance Sheets, and Audit Trail."""

from datetime import datetime
from typing import Any, Literal, Self

from pydantic import Field, model_validator

from app.domain import (
    DataNature,
    ForecastHorizonType,
    ScenarioScope,
    SimulationRunKind,
    SimulationRunStatus,
    UserRole,
)
from app.schemas.base import ApiModel


class FoodBalanceRowOut(ApiModel):
    item_code: str
    item_name: str
    year: int
    production_kt: float | None = None
    import_kt: float | None = None
    export_kt: float | None = None
    stock_variation_kt: float | None = None
    domestic_supply_kt: float | None = None
    food_kt: float | None = None
    food_supply_kg_capita_yr: float | None = None
    food_supply_kcal_capita_day: float | None = None
    import_dependency_pct: float | None = None
    self_sufficiency_pct: float | None = None
    data_nature: DataNature
    dataset_slug: str
    citation: str | None = None


class FoodSecurityItemSummaryOut(ApiModel):
    item_code: str
    item_name: str
    latest_year: int
    production_kt: float | None = None
    import_kt: float | None = None
    domestic_supply_kt: float | None = None
    food_supply_kg_capita_yr: float | None = None
    food_supply_kcal_capita_day: float | None = None
    import_dependency_pct: float | None = None
    self_sufficiency_pct: float | None = None
    risk_flag: str


class FoodBalanceSummaryOut(ApiModel):
    latest_year: int | None = None
    items: list[FoodSecurityItemSummaryOut]
    citation: str | None = None
    license_name: str | None = None
    data_nature: DataNature = DataNature.OBSERVED
    notes: list[str]


class ScenarioParametersIn(ApiModel):
    rainfall_delta_pct: float = Field(default=0.0, ge=-40.0, le=40.0)
    temp_delta_c: float = Field(default=0.0, ge=-1.0, le=3.5)
    irrigation_efficiency_target: float = Field(default=0.60, ge=0.45, le=0.85)
    irrigated_area_change_pct: float = Field(default=0.0, ge=-25.0, le=25.0)
    fertilizer_subsidy_pct: float = Field(default=0.0, ge=0.0, le=50.0)
    farm_gate_price_shock_pct: float = Field(default=0.0, ge=-30.0, le=30.0)
    baseline_farm_gate_price_bdt_kg: float = Field(default=32.0, ge=5.0, le=200.0)
    baseline_fertilizer_cost_bdt_ha: float = Field(default=18500.0, ge=0.0, le=200000.0)
    baseline_other_input_cost_bdt_ha: float = Field(default=84000.0, ge=0.0, le=500000.0)


class ScenarioCreateIn(ApiModel):
    name: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=1500)
    admin_code: str | None = Field(
        default=None,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="District code (e.g. BD5064) or null for national scope",
    )
    crop_code: str = Field(default="rice_boro", max_length=64, pattern=r"^[a-z0-9_]+$")
    target_period_label: str = Field(
        default="2026-27",
        max_length=32,
        pattern=r"^20(2[5-9]|3[0-4])-(2[6-9]|3[0-5])$",
    )
    parameters: ScenarioParametersIn = Field(default_factory=ScenarioParametersIn)
    seed: int = Field(default=20261228, ge=1, le=2147483647)
    run_immediately: bool = Field(default=True)
    scope: ScenarioScope = Field(
        default=ScenarioScope.SINGLE,
        description="`all_districts` runs every district on its own; leave `admin_code` out",
    )

    @model_validator(mode="after")
    def _all_districts_names_none(self) -> Self:
        if self.scope is ScenarioScope.ALL_DISTRICTS and self.admin_code is not None:
            raise ValueError("leave admin_code out when scope is all_districts")
        return self


class ScenarioRunCreateIn(ApiModel):
    seed: int = Field(default=20261228, ge=1, le=2147483647)


class SimulationOutputOut(ApiModel):
    metric_code: str
    metric_label: str
    unit: str
    baseline_value: float | None = None
    scenario_value: float | None = None
    delta_value: float | None = None
    delta_pct: float | None = None
    delta_pct_null_reason: Literal["baseline_zero"] | None = None
    lower_80: float | None = None
    upper_80: float | None = None
    lower_95: float | None = None
    upper_95: float | None = None
    data_nature: DataNature
    is_hypothetical: bool


class DistrictOutputOut(SimulationOutputOut):
    spans_zero: bool | None = Field(
        description="True when the baseline lies inside the 95% interval, so the change cannot be "
        "told from zero. NULL when no interval is modelled."
    )


class DistrictResultOut(ApiModel):
    run_id: int
    admin_code: str
    admin_name_en: str
    admin_name_bn: str | None
    status: SimulationRunStatus
    null_reason: str | None = Field(description="Why a failed district has no outputs")
    outputs: list[DistrictOutputOut]


class DistrictResultsOut(ApiModel):
    run_id: int
    scenario_id: int
    status: SimulationRunStatus
    boundary_version: str | None
    is_demo: bool = Field(description="True when the run used synthetic demo data")
    data_nature: DataNature = DataNature.SCENARIO
    supports_causal_claims: bool = False
    districts: list[DistrictResultOut]


class SimulationRunOut(ApiModel):
    id: int
    run_kind: SimulationRunKind
    districts_total: int | None = Field(default=None, description="Set for all-district runs")
    districts_done: int | None = Field(default=None, description="Finished, failed ones included")
    districts_failed: int | None = None
    national_null_reason: str | None = None
    is_demo: bool = Field(description="True when the run used synthetic demo data")
    scenario_id: int
    scenario_slug: str
    scenario_name: str
    scope_code: str
    scope_name_en: str
    scope_name_bn: str | None = None
    crop_code: str
    crop_name_en: str
    target_period_label: str
    horizon_type: ForecastHorizonType
    status: SimulationRunStatus
    seed: int
    code_version: str
    model_version_slug: str
    dataset_checksums: dict[str, str]
    execution_ms: int | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error_message: str | None = None
    requested_by: str
    requested_role: UserRole
    data_nature: DataNature = DataNature.SCENARIO
    is_hypothetical: bool = True
    supports_causal_claims: bool = False
    parameters: dict[str, Any]
    assumptions: list[str]
    limitations: list[str]
    water_balance_comparison: dict[str, Any] | None = None
    food_security_risk: str | None = None
    outputs: list[SimulationOutputOut]


class ScenarioSummaryOut(ApiModel):
    id: int
    scope: ScenarioScope
    boundary_version: str | None
    is_demo: bool = Field(description="True for a scenario on synthetic demo boundaries")
    slug: str
    name: str
    description: str | None = None
    scope_code: str
    scope_name_en: str
    scope_name_bn: str | None = None
    crop_code: str
    crop_name_en: str
    target_period_label: str
    horizon_type: ForecastHorizonType
    parameters: dict[str, Any]
    assumptions: list[str]
    created_by: str
    created_role: UserRole
    created_at: datetime
    data_nature: DataNature
    is_hypothetical: bool
    latest_run_id: int | None = None
    latest_run_status: SimulationRunStatus | None = None


class ScenarioCreateOut(ApiModel):
    scenario: ScenarioSummaryOut
    run: SimulationRunOut | None = None


class AuditEventOut(ApiModel):
    id: int
    occurred_at: datetime
    actor_id: str
    actor_role: UserRole
    action: str
    resource_type: str
    resource_id: str | None = None
    request_id: str | None = None
    details: dict[str, Any] | None = None
