"""Phase 6 services: Food Balance Sheets, Policy Scenarios, Simulation Runner, Briefs & Audit.

Performance & security invariants:
- NEVER load `AdminUnit.geom` or `AdminUnit.label_point` on tabular queries.
- All GET services run cleanly under read-only `bdtwin_api` role.
- All scenario mutations require RBAC-authorized `Actor`, write via `WriteDbSession`, and append
  immutable records to `audit_events`.
"""

from __future__ import annotations

import secrets
from typing import Any

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import (
    AdminUnit,
    AuditEvent,
    BoundaryVersion,
    Crop,
    Dataset,
    FoodBalanceRecord,
    Scenario,
    SimulationOutput,
    SimulationRun,
)
from app.domain import (
    AdminLevel,
    DataNature,
    ForecastHorizonType,
    PublicationAudience,
    ScenarioScope,
    SimulationRunKind,
    SimulationRunStatus,
)
from app.errors import ConflictError, InvalidRequestError, NotFoundError
from app.schemas.phase6 import (
    AuditEventOut,
    DistrictOutputOut,
    DistrictResultOut,
    DistrictResultsOut,
    FoodBalanceRowOut,
    FoodBalanceSummaryOut,
    FoodSecurityItemSummaryOut,
    ScenarioCreateIn,
    ScenarioSummaryOut,
    SimulationOutputOut,
    SimulationRunOut,
)
from app.schemas.profile import ProfileRunOut
from app.services import geography
from app.services.auth import Actor, record_audit_event
from app.services.simulation_engine import UNIFORM_COEFFICIENTS_NOTE

# --- Food Balance Sheets (FOOD-01/02/03) -----------------------------------------------------


def food_balance_summary(db: Session) -> FoodBalanceSummaryOut:
    ds = db.scalars(select(Dataset).where(Dataset.slug == "faostat-food-balance-bgd")).one_or_none()
    if ds is None:
        return FoodBalanceSummaryOut(
            latest_year=None,
            items=[],
            citation=None,
            license_name=None,
            notes=["FAOSTAT Food Balance Sheets not yet ingested on this host."],
        )

    latest_year = db.scalar(
        select(func.max(FoodBalanceRecord.year)).where(FoodBalanceRecord.dataset_id == ds.id)
    )
    if latest_year is None:
        return FoodBalanceSummaryOut(
            latest_year=None,
            items=[],
            citation=ds.citation,
            license_name=ds.license_name,
            notes=["No Food Balance rows loaded."],
        )

    rows = db.scalars(
        select(FoodBalanceRecord)
        .where(FoodBalanceRecord.dataset_id == ds.id, FoodBalanceRecord.year == latest_year)
        .order_by(FoodBalanceRecord.item_code)
    ).all()

    items: list[FoodSecurityItemSummaryOut] = []
    for r in rows:
        idr = r.import_dependency_pct or 0.0
        risk = "high_import_dependency" if idr >= 50.0 else ("moderate" if idr >= 15.0 else "low")
        items.append(
            FoodSecurityItemSummaryOut(
                item_code=r.item_code,
                item_name=r.item_name,
                latest_year=r.year,
                production_kt=r.production_kt,
                import_kt=r.import_kt,
                domestic_supply_kt=r.domestic_supply_kt,
                food_supply_kg_capita_yr=r.food_supply_kg_capita_yr,
                food_supply_kcal_capita_day=r.food_supply_kcal_capita_day,
                import_dependency_pct=r.import_dependency_pct,
                self_sufficiency_pct=r.self_sufficiency_pct,
                risk_flag=risk,
            )
        )

    return FoodBalanceSummaryOut(
        latest_year=int(latest_year),
        items=items,
        citation=ds.citation,
        license_name=ds.license_name,
        notes=[
            "FAOSTAT reports 'Rice and products' in paddy-equivalent 1,000 tonnes; "
            "BRRI/BBS domestic tables report milled rice (~0.67 milled/paddy ratio).",
            "Import Dependency Ratio (IDR) = Imports / (Production + Imports - Exports) x 100.",
            "Self-Sufficiency Ratio (SSR) = Production / (Production + Imports - Exports) x 100.",
        ],
    )


def list_food_balance(
    db: Session,
    *,
    item_code: str | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    limit: int = 500,
    offset: int = 0,
) -> tuple[list[FoodBalanceRowOut], int]:
    base = select(
        FoodBalanceRecord.item_code,
        FoodBalanceRecord.item_name,
        FoodBalanceRecord.year,
        FoodBalanceRecord.production_kt,
        FoodBalanceRecord.import_kt,
        FoodBalanceRecord.export_kt,
        FoodBalanceRecord.stock_variation_kt,
        FoodBalanceRecord.domestic_supply_kt,
        FoodBalanceRecord.food_kt,
        FoodBalanceRecord.food_supply_kg_capita_yr,
        FoodBalanceRecord.food_supply_kcal_capita_day,
        FoodBalanceRecord.import_dependency_pct,
        FoodBalanceRecord.self_sufficiency_pct,
        FoodBalanceRecord.data_nature,
        Dataset.slug.label("dataset_slug"),
        Dataset.citation.label("citation"),
    ).join(Dataset, Dataset.id == FoodBalanceRecord.dataset_id)
    count_q = select(func.count(FoodBalanceRecord.id))

    filters: list[Any] = []
    if item_code:
        filters.append(FoodBalanceRecord.item_code == item_code)
    if start_year is not None:
        filters.append(FoodBalanceRecord.year >= start_year)
    if end_year is not None:
        filters.append(FoodBalanceRecord.year <= end_year)
    if filters:
        base = base.where(*filters)
        count_q = count_q.where(*filters)

    total = int(db.scalar(count_q) or 0)
    rows = db.execute(
        base.order_by(FoodBalanceRecord.item_code, FoodBalanceRecord.year)
        .limit(limit)
        .offset(offset)
    ).all()
    return (
        [
            FoodBalanceRowOut(
                item_code=r.item_code,
                item_name=r.item_name,
                year=r.year,
                production_kt=r.production_kt,
                import_kt=r.import_kt,
                export_kt=r.export_kt,
                stock_variation_kt=r.stock_variation_kt,
                domestic_supply_kt=r.domestic_supply_kt,
                food_kt=r.food_kt,
                food_supply_kg_capita_yr=r.food_supply_kg_capita_yr,
                food_supply_kcal_capita_day=r.food_supply_kcal_capita_day,
                import_dependency_pct=r.import_dependency_pct,
                self_sufficiency_pct=r.self_sufficiency_pct,
                data_nature=r.data_nature,
                dataset_slug=r.dataset_slug,
                citation=r.citation,
            )
            for r in rows
        ],
        total,
    )


# --- Scenarios & Deterministic Simulation Pipeline (SIM-01..07, REPRO-01/02) -----------------


def _horizon_for_period(period_label: str) -> ForecastHorizonType:
    start_yr = int(period_label.split("-", maxsplit=1)[0])
    if start_yr <= 2027:
        return ForecastHorizonType.NEAR_TERM_2026_2028
    if start_yr <= 2030:
        return ForecastHorizonType.MEDIUM_TERM_2029_2031
    return ForecastHorizonType.SCENARIO_2032_2035


def create_scenario(
    db: Session,
    audience: PublicationAudience,
    payload: ScenarioCreateIn,
    *,
    actor: Actor,
    request_id: str | None = None,
    boundary_version: str | None = None,
) -> Scenario:
    """Validate region/crop/period (SIM-06), create Scenario, and log audit event."""
    bv = geography.resolve_boundary_version(db, boundary_version, audience)

    admin_unit_id: int | None = None
    if payload.admin_code is not None and payload.admin_code.upper() != "NATIONAL":
        row = db.execute(
            select(AdminUnit.id, AdminUnit.level).where(
                AdminUnit.boundary_version_id == bv.id,
                AdminUnit.code == payload.admin_code,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"District '{payload.admin_code}' does not exist in '{bv.code}'.")
        if row.level != AdminLevel.DISTRICT:
            raise InvalidRequestError(
                f"Scenarios require a district (ADM2) code or null for national scope; "
                f"'{payload.admin_code}' is level '{row.level.value}'."
            )
        admin_unit_id = row.id

    crop = db.scalars(select(Crop).where(Crop.code == payload.crop_code)).one_or_none()
    if crop is None:
        valid = [c.code for c in db.scalars(select(Crop).order_by(Crop.code)).all()]
        raise InvalidRequestError(
            f"Unknown crop '{payload.crop_code}'. Valid crops: {', '.join(valid) or 'none'}."
        )

    # Validate consecutive fiscal year span (e.g., 2026-27 -> 26+1 == 27)
    p_start, p_end = payload.target_period_label.split("-", maxsplit=1)
    if (int(p_start) + 1) % 100 != int(p_end):
        raise InvalidRequestError(
            f"Invalid crop-year '{payload.target_period_label}'; must span consecutive years "
            f"(e.g. '2026-27')."
        )

    horizon = _horizon_for_period(payload.target_period_label)
    params_dict = payload.parameters.model_dump(mode="json")
    assumptions = [
        f"Rainfall change: {payload.parameters.rainfall_delta_pct:+.1f}%",
        f"Temperature shift: {payload.parameters.temp_delta_c:+.1f} C",
        f"Irrigation efficiency target: {payload.parameters.irrigation_efficiency_target:.2f}",
        f"Harvested area change: {payload.parameters.irrigated_area_change_pct:+.1f}%",
        f"Fertilizer subsidy: {payload.parameters.fertilizer_subsidy_pct:.1f}%",
        f"Farm-gate price shock: {payload.parameters.farm_gate_price_shock_pct:+.1f}%",
    ]
    slug = f"scen-{secrets.token_hex(6)}"

    scenario = Scenario(
        slug=slug,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        scope=payload.scope,
        admin_unit_id=admin_unit_id,
        boundary_version_id=bv.id,
        crop_id=crop.id,
        target_period_label=payload.target_period_label,
        horizon_type=horizon,
        parameters=params_dict,
        assumptions=assumptions,
        created_by=actor.actor_id,
        created_role=actor.role,
        data_nature=DataNature.SCENARIO,
        is_hypothetical=True,
        is_demo=bv.is_demo,
    )
    db.add(scenario)
    db.flush()

    record_audit_event(
        db,
        actor=actor,
        action="scenario.created",
        resource_type="scenario",
        resource_id=str(scenario.id),
        request_id=request_id,
        details={
            "slug": scenario.slug,
            "crop_code": crop.code,
            "admin_code": payload.admin_code or "NATIONAL",
            "target_period_label": scenario.target_period_label,
        },
    )
    return scenario


def visible_scenarios(audience: PublicationAudience) -> ColumnElement[bool]:
    """Scenarios an audience may know about, by the same publication rule as the boundaries.

    Every read of a scenario or of its runs must apply this. One that records no version is only
    for the internal audience.
    """
    published = Scenario.boundary_version_id.in_(geography.servable_version_ids(audience))
    if audience is PublicationAudience.INTERNAL:
        return or_(published, Scenario.boundary_version_id.is_(None))
    return published


def get_scenario(db: Session, scenario_id: int, audience: PublicationAudience) -> Scenario:
    scenario = db.scalars(
        select(Scenario).where(Scenario.id == scenario_id, visible_scenarios(audience))
    ).one_or_none()
    if scenario is None:
        raise NotFoundError(f"Scenario {scenario_id} not found.")
    return scenario


def scenario_version(
    db: Session, scenario: Scenario, audience: PublicationAudience
) -> BoundaryVersion:
    """The boundaries a scenario was made for, if this audience may use them. Never guessed."""
    if scenario.boundary_version is None:
        raise ConflictError(
            "This scenario does not record which boundaries it was made for, so it cannot be run. "
            "Create it again to run it."
        )
    return geography.resolve_boundary_version(db, scenario.boundary_version.code, audience)


def _scope_names(
    scope: ScenarioScope,
    code: str | None,
    name_en: str | None,
    name_bn: str | None,
    *,
    is_demo: bool,
) -> tuple[str, str, str | None]:
    """Code and names of what a scenario or run covers."""
    if code is not None and name_en is not None:
        return code, name_en, name_bn
    if scope is ScenarioScope.ALL_DISTRICTS:
        if is_demo:
            return (
                "ALL_DISTRICTS",
                "All demo districts (run separately)",
                "সকল ডেমো জেলা (আলাদাভাবে চালানো)",
            )
        return (
            "ALL_DISTRICTS",
            "All 64 districts (run separately)",
            "সকল ৬৪ জেলা (আলাদাভাবে চালানো)",
        )
    if is_demo:
        return "NATIONAL", "National (demo districts)", "জাতীয় (ডেমো জেলা)"
    return "NATIONAL", "National (all 64 districts)", "জাতীয় (সকল ৬৪ জেলা)"


def _output_fields(o: SimulationOutput) -> dict[str, Any]:
    """Output columns as served. A baseline of zero has no percentage change, and says so."""
    zero = o.baseline_value == 0
    return {
        "metric_code": o.metric_code,
        "metric_label": o.metric_label,
        "unit": o.unit,
        "baseline_value": o.baseline_value,
        "scenario_value": o.scenario_value,
        "delta_value": o.delta_value,
        "delta_pct": None if zero else o.delta_pct,
        "delta_pct_null_reason": "baseline_zero" if zero else None,
        "lower_80": o.lower_80,
        "upper_80": o.upper_80,
        "lower_95": o.lower_95,
        "upper_95": o.upper_95,
        "data_nature": o.data_nature,
        "is_hypothetical": o.is_hypothetical,
    }


def _district_progress(db: Session, run: SimulationRun) -> dict[str, int]:
    if run.run_kind is not SimulationRunKind.BATCH:
        return {}
    counts = {
        status: count
        for status, count in db.execute(
            select(SimulationRun.status, func.count(SimulationRun.id))
            .where(SimulationRun.parent_run_id == run.id)
            .group_by(SimulationRun.status)
        ).tuples()
    }
    failed = counts.get(SimulationRunStatus.FAILED, 0)
    return {
        "districts_total": sum(counts.values()),
        "districts_done": counts.get(SimulationRunStatus.SUCCEEDED, 0) + failed,
        "districts_failed": failed,
    }


def _build_run_out(db: Session, run: SimulationRun) -> SimulationRunOut:
    row = db.execute(
        select(
            Scenario.slug,
            Scenario.name,
            Scenario.scope,
            Scenario.target_period_label,
            Scenario.horizon_type,
            Scenario.parameters,
            Scenario.assumptions,
            AdminUnit.code.label("admin_code"),
            AdminUnit.name_en.label("admin_name_en"),
            AdminUnit.name_bn.label("admin_name_bn"),
            Crop.code.label("crop_code"),
            Crop.name_en.label("crop_name_en"),
        )
        .join(Crop, Crop.id == Scenario.crop_id)
        .outerjoin(
            AdminUnit, AdminUnit.id == func.coalesce(run.admin_unit_id, Scenario.admin_unit_id)
        )
        .where(Scenario.id == run.scenario_id)
    ).one()

    outputs = db.scalars(
        select(SimulationOutput)
        .where(SimulationOutput.run_id == run.id)
        .order_by(SimulationOutput.id)
    ).all()

    summary = run.summary_json or {}
    scope_code, scope_en, scope_bn = _scope_names(
        row.scope, row.admin_code, row.admin_name_en, row.admin_name_bn, is_demo=run.is_demo
    )
    return SimulationRunOut(
        id=run.id,
        run_kind=run.run_kind,
        is_demo=run.is_demo,
        national_null_reason=summary.get("national_null_reason"),
        **_district_progress(db, run),
        scenario_id=run.scenario_id,
        scenario_slug=row.slug,
        scenario_name=row.name,
        scope_code=scope_code,
        scope_name_en=scope_en,
        scope_name_bn=scope_bn,
        crop_code=row.crop_code,
        crop_name_en=row.crop_name_en,
        target_period_label=row.target_period_label,
        horizon_type=row.horizon_type,
        status=run.status,
        seed=run.seed,
        code_version=run.code_version,
        model_version_slug=run.model_version_slug,
        dataset_checksums=run.dataset_checksums,
        execution_ms=run.execution_ms,
        started_at=run.started_at,
        finished_at=run.finished_at,
        error_message=run.error_message,
        requested_by=run.requested_by,
        requested_role=run.requested_role,
        data_nature=DataNature.SCENARIO,
        is_hypothetical=True,
        supports_causal_claims=False,
        parameters=row.parameters,
        assumptions=list(summary.get("assumptions", row.assumptions)),
        limitations=list(
            summary.get(
                "limitations",
                ["HYPOTHETICAL SCENARIO - NOT a causal policy estimate."],
            )
        ),
        water_balance_comparison=summary.get("water_balance_comparison"),
        food_security_risk=summary.get("food_security_risk"),
        outputs=[SimulationOutputOut(**_output_fields(o)) for o in outputs],
    )


def _visible_run(db: Session, run_id: int, audience: PublicationAudience) -> SimulationRun:
    run = db.scalars(
        select(SimulationRun)
        .join(Scenario, Scenario.id == SimulationRun.scenario_id)
        .where(SimulationRun.id == run_id, visible_scenarios(audience))
    ).one_or_none()
    if run is None:
        raise NotFoundError(f"Simulation run {run_id} not found.")
    return run


def get_simulation_run(db: Session, run_id: int, audience: PublicationAudience) -> SimulationRunOut:
    return _build_run_out(db, _visible_run(db, run_id, audience))


def district_results(db: Session, run_id: int, audience: PublicationAudience) -> DistrictResultsOut:
    """Every district of an all-district run, with its metrics or the reason it has none."""
    parent = _visible_run(db, run_id, audience)
    if parent.run_kind is not SimulationRunKind.BATCH:
        raise InvalidRequestError(f"Simulation run {run_id} is not an all-district run.")
    children = (
        db.execute(
            select(SimulationRun, AdminUnit.code, AdminUnit.name_en, AdminUnit.name_bn)
            .join(AdminUnit, AdminUnit.id == SimulationRun.admin_unit_id)
            .where(SimulationRun.parent_run_id == run_id)
            .order_by(AdminUnit.code)
        )
        .tuples()
        .all()
    )
    outputs: dict[int, list[DistrictOutputOut]] = {child.id: [] for child, *_ in children}
    for o in db.scalars(
        select(SimulationOutput)
        .where(SimulationOutput.run_id.in_(outputs))
        .order_by(SimulationOutput.id)
    ):
        spans = None
        if o.baseline_value is not None and o.lower_95 is not None and o.upper_95 is not None:
            spans = o.lower_95 <= o.baseline_value <= o.upper_95
        outputs[o.run_id].append(DistrictOutputOut(**_output_fields(o), spans_zero=spans))
    return DistrictResultsOut(
        run_id=run_id,
        scenario_id=parent.scenario_id,
        status=parent.status,
        is_demo=parent.is_demo,
        boundary_version=db.scalar(
            select(BoundaryVersion.code)
            .join(Scenario, Scenario.boundary_version_id == BoundaryVersion.id)
            .where(Scenario.id == parent.scenario_id)
        ),
        districts=[
            DistrictResultOut(
                run_id=child.id,
                admin_code=code,
                admin_name_en=name_en,
                admin_name_bn=name_bn,
                status=child.status,
                null_reason=child.error_message,
                outputs=outputs[child.id],
            )
            for child, code, name_en, name_bn in children
        ],
    )


def list_scenarios(
    db: Session,
    audience: PublicationAudience,
    *,
    limit: int = 100,
    offset: int = 0,
    scenario_id: int | None = None,
) -> tuple[list[ScenarioSummaryOut], int]:
    visible = visible_scenarios(audience)
    if scenario_id is not None:
        visible = and_(visible, Scenario.id == scenario_id)
    total = int(db.scalar(select(func.count(Scenario.id)).where(visible)) or 0)
    rows = db.execute(
        select(
            Scenario.id,
            Scenario.slug,
            Scenario.name,
            Scenario.description,
            Scenario.scope,
            Scenario.is_demo,
            BoundaryVersion.code.label("boundary_version"),
            Scenario.target_period_label,
            Scenario.horizon_type,
            Scenario.parameters,
            Scenario.assumptions,
            Scenario.created_by,
            Scenario.created_role,
            Scenario.created_at,
            Scenario.data_nature,
            Scenario.is_hypothetical,
            AdminUnit.code.label("admin_code"),
            AdminUnit.name_en.label("admin_name_en"),
            AdminUnit.name_bn.label("admin_name_bn"),
            Crop.code.label("crop_code"),
            Crop.name_en.label("crop_name_en"),
        )
        .join(Crop, Crop.id == Scenario.crop_id)
        .outerjoin(AdminUnit, AdminUnit.id == Scenario.admin_unit_id)
        .outerjoin(BoundaryVersion, BoundaryVersion.id == Scenario.boundary_version_id)
        .where(visible)
        .order_by(Scenario.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    out: list[ScenarioSummaryOut] = []
    for r in rows:
        latest_run = db.execute(
            select(SimulationRun.id, SimulationRun.status)
            .where(SimulationRun.scenario_id == r.id, SimulationRun.parent_run_id.is_(None))
            .order_by(SimulationRun.id.desc())
            .limit(1)
        ).one_or_none()
        scope_code, scope_en, scope_bn = _scope_names(
            r.scope, r.admin_code, r.admin_name_en, r.admin_name_bn, is_demo=r.is_demo
        )
        out.append(
            ScenarioSummaryOut(
                id=r.id,
                scope=r.scope,
                is_demo=r.is_demo,
                boundary_version=r.boundary_version,
                slug=r.slug,
                name=r.name,
                description=r.description,
                scope_code=scope_code,
                scope_name_en=scope_en,
                scope_name_bn=scope_bn,
                crop_code=r.crop_code,
                crop_name_en=r.crop_name_en,
                target_period_label=r.target_period_label,
                horizon_type=r.horizon_type,
                parameters=r.parameters,
                assumptions=r.assumptions,
                created_by=r.created_by,
                created_role=r.created_role,
                created_at=r.created_at,
                data_nature=r.data_nature,
                is_hypothetical=r.is_hypothetical,
                latest_run_id=latest_run.id if latest_run else None,
                latest_run_status=latest_run.status if latest_run else None,
            )
        )
    return out, total


def district_runs(
    db: Session, admin_unit_id: int, audience: PublicationAudience, *, limit: int = 20
) -> list[ProfileRunOut]:
    """Finished runs for one district, alone or within a batch, newest first."""
    rows = db.execute(
        select(
            SimulationRun.id,
            Scenario.slug,
            Scenario.name,
            Scenario.target_period_label,
            Crop.code.label("crop_code"),
            SimulationRun.finished_at,
        )
        .join(Scenario, Scenario.id == SimulationRun.scenario_id)
        .join(Crop, Crop.id == Scenario.crop_id)
        .where(
            func.coalesce(SimulationRun.admin_unit_id, Scenario.admin_unit_id) == admin_unit_id,
            SimulationRun.status == SimulationRunStatus.SUCCEEDED,
            visible_scenarios(audience),
        )
        .order_by(SimulationRun.id.desc())
        .limit(limit)
    ).all()
    return [
        ProfileRunOut(
            run_id=r.id,
            scenario_slug=r.slug,
            scenario_name=r.name,
            crop_code=r.crop_code,
            target_period=r.target_period_label,
            finished_at=r.finished_at,
        )
        for r in rows
    ]


def render_scenario_brief_markdown(run: SimulationRunOut) -> str:
    """Generate a reproducible Markdown policy brief for a scenario run (DSS-05/GOV-04)."""
    demo_lines = ["> **SYNTHETIC DEMO DATA** - not real districts.", ""] if run.is_demo else []
    batch_lines = []
    if run.districts_total:
        batch_lines.append(
            f"- **Districts:** {run.districts_done} of {run.districts_total} finished, "
            f"{run.districts_failed} failed"
        )
        batch_lines.append(f"- **Note on districts:** {UNIFORM_COEFFICIENTS_NOTE}")
    if run.national_null_reason:
        batch_lines.append(f"- **National total:** {run.national_null_reason}")
    lines = [
        f"# Bangladesh Agricultural Digital Twin - Policy Scenario Brief (Run #{run.id})",
        "",
        "> **HYPOTHETICAL SCENARIO (`data_nature = scenario`)** - NOT a causal policy estimate "
        "(`supports_causal_claims = false`), NOT scientifically peer-reviewed (`SCI-08`), and "
        "NOT government-certified.",
        "",
        *demo_lines,
        "## Scenario Metadata & Reproducibility (REPRO-02)",
        f"- **Scenario:** {run.scenario_name} (`{run.scenario_slug}`)",
        f"- **Geography:** {run.scope_name_en} (`{run.scope_code}`)",
        (
            f"- **Crop & Horizon:** {run.crop_name_en} (`{run.crop_code}`) · "
            f"`{run.target_period_label}` (`{run.horizon_type.value}`)"
        ),
        f"- **Run status:** `{run.status.value}` · Execution time: `{run.execution_ms or 0} ms`",
        (
            f"- **Model version:** `{run.model_version_slug}` · "
            f"Code version: `{run.code_version}` · Seed: `{run.seed}`"
        ),
        f"- **Requested by:** `{run.requested_by}` (`{run.requested_role.value}`)",
        f"- **Food security risk flag:** `{run.food_security_risk or 'n/a'}`",
        *batch_lines,
        "",
        "## Baseline vs. Scenario Comparison (with 80% & 95% Uncertainty Intervals)",
        "",
        "| Metric | Unit | Baseline | Scenario | Delta (%) | 80% Interval | 95% Interval |",
        "| --- | --- | ---: | ---: | ---: | --- | --- |",
    ]
    for o in run.outputs:
        b = f"{o.baseline_value:,.2f}" if o.baseline_value is not None else "NULL"
        s = f"{o.scenario_value:,.2f}" if o.scenario_value is not None else "NULL"
        if o.delta_pct is not None:
            dp = f"{o.delta_pct:+.2f}%"
        elif o.delta_pct_null_reason == "baseline_zero":
            dp = "not defined: baseline is zero"
        else:
            dp = "n/a"
        i80 = (
            f"[{o.lower_80:,.2f}, {o.upper_80:,.2f}]"
            if o.lower_80 is not None and o.upper_80 is not None
            else "—"
        )
        i95 = (
            f"[{o.lower_95:,.2f}, {o.upper_95:,.2f}]"
            if o.lower_95 is not None and o.upper_95 is not None
            else "—"
        )
        lines.append(f"| {o.metric_label} | {o.unit} | {b} | {s} | {dp} | {i80} | {i95} |")

    lines.extend(["", "## Explicit Assumptions"])
    lines.extend(f"- {a}" for a in run.assumptions)
    lines.extend(["", "## Scientific Limitations & Data Gaps"])
    lines.extend(f"- {lim}" for lim in run.limitations)
    lines.extend(["", "## Input Dataset Checksums (SHA-256)"])
    for slug, sha in sorted(run.dataset_checksums.items()):
        lines.append(f"- `{slug}`: `{sha}`")
    lines.append("")
    return "\n".join(lines)


def list_audit_events(
    db: Session, *, limit: int = 100, offset: int = 0
) -> tuple[list[AuditEventOut], int]:
    total = int(db.scalar(select(func.count(AuditEvent.id))) or 0)
    rows = db.scalars(
        select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit).offset(offset)
    ).all()
    return (
        [
            AuditEventOut(
                id=e.id,
                occurred_at=e.occurred_at,
                actor_id=e.actor_id,
                actor_role=e.actor_role,
                action=e.action,
                resource_type=e.resource_type,
                resource_id=e.resource_id,
                request_id=e.request_id,
                details=e.details,
            )
            for e in rows
        ],
        total,
    )
