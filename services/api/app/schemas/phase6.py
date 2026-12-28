"""Pydantic schemas for Phase 6 Policy Laboratory, Food Balance Sheets, and Audit Trail."""

from datetime import datetime
from typing import Any

from pydantic import Field

from app.domain import DataNature, ForecastHorizonType, SimulationRunStatus, UserRole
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
    lower_80: float | None = None
    upper_80: float | None = None
    lower_95: float | None = None
    upper_95: float | None = None
    data_nature: DataNature
    is_hypothetical: bool


class SimulationRunOut(ApiModel):
    id: int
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
