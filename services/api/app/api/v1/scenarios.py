"""Phase 6 routes: Food Balance Sheets, Policy Scenario Lab, Async Runs, Briefs & Audit Trail."""

from typing import Annotated

from fastapi import APIRouter, Path, Query, Request, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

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
from app.config import Settings
from app.domain import ScenarioScope
from app.schemas.envelope import Envelope, PageEnvelope, PageMeta
from app.schemas.phase6 import (
    AuditEventOut,
    DistrictResultsOut,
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
from app.services.simulation_batch import request_run
from app.worker.scenarios import dispatch_run, finish_active_batches, queue_available

router = APIRouter(tags=["scenarios-food-security"])

ItemCodeQ = Annotated[str | None, Query(max_length=64, pattern=r"^[a-z0-9_]+$")]
RowId = Annotated[int, Path(ge=1, le=2**31 - 1)]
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
    items, total = phase6.list_scenarios(db, audience, limit=limit, offset=offset)
    return PageEnvelope(data=items, meta=PageMeta(total=total, limit=limit, offset=offset))


def _clear_the_way(write_db: Session, scope: ScenarioScope, settings: Settings) -> None:
    """With no queue there is no worker, so an interrupted batch would block new ones for good."""
    if scope is ScenarioScope.ALL_DISTRICTS and not queue_available(settings):
        finish_active_batches(write_db)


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
    if payload.run_immediately:
        _clear_the_way(write_db, payload.scope, settings)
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
        run = request_run(
            write_db, scenario, audience, seed=payload.seed, actor=actor, request_id=req_id
        )
        write_db.commit()
        dispatch_run(write_db, run.id, settings, sync=sync)
        run_out = phase6.get_simulation_run(write_db, run.id, audience)
    else:
        write_db.commit()

    summaries, _ = phase6.list_scenarios(write_db, audience, limit=1, scenario_id=scenario.id)
    return Envelope(data=ScenarioCreateOut(scenario=summaries[0], run=run_out))


@router.post(
    "/scenarios/{scenario_id}/runs",
    response_model=Envelope[SimulationRunOut],
    responses=ERRORS,
)
def trigger_scenario_run(
    scenario_id: RowId,
    payload: ScenarioRunCreateIn,
    request: Request,
    write_db: WriteDbSession,
    audience: Audience,
    actor: ScenarioActor,
    settings: AppSettings,
    sync: bool = False,
) -> Envelope[SimulationRunOut]:
    scenario = phase6.get_scenario(write_db, scenario_id, audience)
    req_id = getattr(request.state, "request_id", None)
    _clear_the_way(write_db, scenario.scope, settings)
    run = request_run(
        write_db, scenario, audience, seed=payload.seed, actor=actor, request_id=req_id
    )
    write_db.commit()
    dispatch_run(write_db, run.id, settings, sync=sync)
    return Envelope(data=phase6.get_simulation_run(write_db, run.id, audience))


@router.get(
    "/scenarios/runs/{run_id}",
    response_model=Envelope[SimulationRunOut],
    responses=ERRORS,
)
def get_simulation_run(
    run_id: RowId,
    db: DbSession,
    audience: Audience,
    response: Response,
) -> Envelope[SimulationRunOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=phase6.get_simulation_run(db, run_id, audience))


@router.get(
    "/scenarios/runs/{run_id}/districts",
    response_model=Envelope[DistrictResultsOut],
    responses=ERRORS,
)
def get_district_results(
    run_id: RowId, db: DbSession, audience: Audience, response: Response
) -> Envelope[DistrictResultsOut]:
    """Results by district for an all-district run; 400 for any other run."""
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(data=phase6.district_results(db, run_id, audience))


@router.get(
    "/scenarios/runs/{run_id}/brief",
    response_class=PlainTextResponse,
    responses=ERRORS,
)
def download_scenario_brief_markdown(
    run_id: RowId,
    db: DbSession,
    audience: Audience,
) -> PlainTextResponse:
    run = phase6.get_simulation_run(db, run_id, audience)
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
