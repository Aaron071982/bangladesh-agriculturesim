"""Phase 6 routes: Food Balance Sheets, Policy Scenario Lab, Async Runs, Briefs & Audit Trail."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import PlainTextResponse

from app.api.deps import (
    AppSettings,
    Audience,
    AuditActor,
    DbSession,
    Limit,
    Offset,
    ScenarioActor,
    WriteDbSession,
)
from app.api.v1.admin_units import ERRORS, BoundaryVersionQ
from app.db.models import Scenario
from app.errors import NotFoundError
from app.schemas.envelope import Envelope, PageEnvelope, PageMeta
from app.schemas.phase6 import (
    AuditEventOut,
    FoodBalanceRowOut,
    FoodBalanceSummaryOut,
    ScenarioCreateIn,
    ScenarioCreateOut,
    ScenarioRunCreateIn,
    ScenarioSummaryOut,
    SimulationRunOut,
)
from app.services import phase6
from app.services.http_cache import spatial_cache_headers
from app.worker.scenarios import enqueue_simulation_run

router = APIRouter(tags=["scenarios-food-security"])

ItemCodeQ = Annotated[str | None, Query(max_length=64, pattern=r"^[a-z0-9_]+$")]
YearQ = Annotated[int | None, Query(ge=1990, le=2035)]


@router.get(
    "/food-balance/summary", response_model=Envelope[FoodBalanceSummaryOut], responses=ERRORS
)
def get_food_balance_summary(
    db: DbSession,
    audience: Audience,
    response: Response,
) -> Envelope[FoodBalanceSummaryOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=phase6.food_balance_summary(db))


@router.get("/food-balance", response_model=PageEnvelope[FoodBalanceRowOut], responses=ERRORS)
def list_food_balance(
    db: DbSession,
    audience: Audience,
    response: Response,
    item_code: ItemCodeQ = None,
    start_year: YearQ = None,
    end_year: YearQ = None,
    limit: Limit = 500,
    offset: Offset = 0,
) -> PageEnvelope[FoodBalanceRowOut]:
    response.headers.update(spatial_cache_headers(audience))
    items, total = phase6.list_food_balance(
        db,
        item_code=item_code,
        start_year=start_year,
        end_year=end_year,
        limit=limit,
        offset=offset,
    )
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.get("/scenarios", response_model=PageEnvelope[ScenarioSummaryOut], responses=ERRORS)
def list_scenarios(
    db: DbSession,
    audience: Audience,
    response: Response,
    limit: Limit = 100,
    offset: Offset = 0,
) -> PageEnvelope[ScenarioSummaryOut]:
    response.headers.update(spatial_cache_headers(audience))
    items, total = phase6.list_scenarios(db, limit=limit, offset=offset)
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.post("/scenarios", response_model=Envelope[ScenarioCreateOut], responses=ERRORS)
def create_scenario(
    payload: ScenarioCreateIn,
    request: Request,
    write_db: WriteDbSession,
    audience: Audience,
    actor: ScenarioActor,
    settings: AppSettings,
    boundary_version: BoundaryVersionQ = None,
    sync: bool = False,
) -> Envelope[ScenarioCreateOut]:
    req_id = getattr(request.state, "request_id", None)
    scenario = phase6.create_scenario(
        write_db,
        audience,
        payload,
        actor=actor,
        request_id=req_id,
        boundary_version=boundary_version,
    )
    run_out: SimulationRunOut | None = None
    if payload.run_immediately:
        run = phase6.create_simulation_run(
            write_db, scenario, audience, seed=payload.seed, actor=actor, request_id=req_id
        )
        write_db.commit()
        if sync or not enqueue_simulation_run(run.id, settings):
            phase6.execute_simulation_run(write_db, run.id)
            write_db.commit()
        run_out = phase6.get_simulation_run(write_db, run.id)
    else:
        write_db.commit()

    summaries, _ = phase6.list_scenarios(write_db, limit=1, offset=0)
    summary = next(
        (s for s in summaries if s.id == scenario.id),
        ScenarioSummaryOut(
            id=scenario.id,
            slug=scenario.slug,
            name=scenario.name,
            description=scenario.description,
            scope_code=payload.admin_code or "NATIONAL",
            scope_name_en=payload.admin_code or "National (all 64 districts)",
            scope_name_bn=None,
            crop_code=payload.crop_code,
            crop_name_en=payload.crop_code,
            target_period_label=scenario.target_period_label,
            horizon_type=scenario.horizon_type,
            parameters=scenario.parameters,
            assumptions=scenario.assumptions,
            created_by=scenario.created_by,
            created_role=scenario.created_role,
            created_at=scenario.created_at,
            data_nature=scenario.data_nature,
            is_hypothetical=scenario.is_hypothetical,
            latest_run_id=run_out.id if run_out else None,
            latest_run_status=run_out.status if run_out else None,
        ),
    )
    return Envelope(data=ScenarioCreateOut(scenario=summary, run=run_out))


@router.post(
    "/scenarios/{scenario_id}/runs",
    response_model=Envelope[SimulationRunOut],
    responses=ERRORS,
)
def trigger_scenario_run(
    scenario_id: int,
    payload: ScenarioRunCreateIn,
    request: Request,
    write_db: WriteDbSession,
    audience: Audience,
    actor: ScenarioActor,
    settings: AppSettings,
    sync: bool = False,
) -> Envelope[SimulationRunOut]:
    scenario = write_db.get(Scenario, scenario_id)
    if scenario is None:
        raise NotFoundError(f"Scenario {scenario_id} not found.")
    req_id = getattr(request.state, "request_id", None)
    run = phase6.create_simulation_run(
        write_db, scenario, audience, seed=payload.seed, actor=actor, request_id=req_id
    )
    write_db.commit()
    if sync or not enqueue_simulation_run(run.id, settings):
        phase6.execute_simulation_run(write_db, run.id)
        write_db.commit()
    return Envelope(data=phase6.get_simulation_run(write_db, run.id))


@router.get(
    "/scenarios/runs/{run_id}",
    response_model=Envelope[SimulationRunOut],
    responses=ERRORS,
)
def get_simulation_run(
    run_id: int,
    db: DbSession,
    audience: Audience,
    response: Response,
) -> Envelope[SimulationRunOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=phase6.get_simulation_run(db, run_id))


@router.get(
    "/scenarios/runs/{run_id}/brief",
    response_class=PlainTextResponse,
    responses=ERRORS,
)
def download_scenario_brief_markdown(
    run_id: int,
    db: DbSession,
    audience: Audience,
) -> PlainTextResponse:
    run = phase6.get_simulation_run(db, run_id)
    md = phase6.render_scenario_brief_markdown(run)
    headers = dict(spatial_cache_headers(audience))
    headers["Content-Disposition"] = f'attachment; filename="bdtwin-scenario-run-{run_id}.md"'
    return PlainTextResponse(content=md, media_type="text/markdown; charset=utf-8", headers=headers)


@router.get("/audit/events", response_model=PageEnvelope[AuditEventOut], responses=ERRORS)
def list_audit_events(
    db: DbSession,
    audience: Audience,
    actor: AuditActor,
    response: Response,
    limit: Limit = 100,
    offset: Offset = 0,
) -> PageEnvelope[AuditEventOut]:
    _ = actor
    response.headers.update(spatial_cache_headers(audience))
    items, total = phase6.list_audit_events(db, limit=limit, offset=offset)
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))
