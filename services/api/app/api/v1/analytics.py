"""Read-only Advanced Analytics routes (DSS-04, DSS-06, GEO-14, SIM-08, SIM-09)."""

from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from app.api.deps import Audience, DbSession
from app.api.v1.admin_units import ERRORS, BoundaryVersionQ, CodeQ
from app.schemas.analytics import (
    AlertCategory,
    AlertSeverity,
    AlertsSummaryOut,
    EnsembleSensitivityOut,
    ExplainabilityOut,
    OptimizationObjectiveLiteral,
    ResourceOptimizationOut,
    TimelineSeriesOut,
)
from app.schemas.envelope import Envelope
from app.services import analytics
from app.services.http_cache import spatial_cache_headers

router = APIRouter(prefix="/analytics", tags=["analytics"])

CropCodeQ = Annotated[str, Query(max_length=64, pattern=r"^[a-z0-9_]+$")]
AdminCodePath = Annotated[str, Path(max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")]


@router.get(
    "/alerts",
    response_model=Envelope[AlertsSummaryOut],
    responses=ERRORS,
    summary="Rule-based drought, heat, flood, price & model-drift alerts (DSS-06)",
)
def list_alerts(
    db: DbSession,
    audience: Audience,
    response: Response,
    category: AlertCategory | None = None,
    severity: AlertSeverity | None = None,
    boundary_version: BoundaryVersionQ = None,
) -> Envelope[AlertsSummaryOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(
        data=analytics.compute_early_warning_alerts(
            db,
            audience,
            category=category,
            severity=severity,
            boundary_version=boundary_version,
        )
    )


@router.get(
    "/explain/{admin_code}",
    response_model=Envelope[ExplainabilityOut],
    responses=ERRORS,
    summary="Non-causal additive driver attribution for a district yield (DSS-04)",
)
def explain_district(
    db: DbSession,
    audience: Audience,
    response: Response,
    admin_code: AdminCodePath,
    crop_code: CropCodeQ = "rice_boro",
    boundary_version: BoundaryVersionQ = None,
) -> Envelope[ExplainabilityOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(
        data=analytics.explain_district_yield(
            db,
            audience,
            admin_code=admin_code,
            crop_code=crop_code,
            boundary_version=boundary_version,
        )
    )


@router.get(
    "/timeline",
    response_model=Envelope[TimelineSeriesOut],
    responses=ERRORS,
    summary="Multi-year national & district crop/water timeline panel (GEO-14)",
)
def multiyear_timeline(
    db: DbSession,
    audience: Audience,
    response: Response,
    crop_code: CropCodeQ = "rice_boro",
    boundary_version: BoundaryVersionQ = None,
) -> Envelope[TimelineSeriesOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(
        data=analytics.get_multiyear_timeline(
            db,
            audience,
            crop_code=crop_code,
            boundary_version=boundary_version,
        )
    )


@router.get(
    "/optimize",
    response_model=Envelope[ResourceOptimizationOut],
    responses=ERRORS,
    summary="Bounded LP water & fertilizer subsidy allocation optimizer (SIM-08)",
)
def optimize_allocation(
    db: DbSession,
    audience: Audience,
    response: Response,
    crop_code: CropCodeQ = "rice_boro",
    objective: OptimizationObjectiveLiteral = "production",
    water_budget_pct: float = Query(default=95.0, ge=50.0, le=120.0),
    min_equity_floor_pct: float = Query(default=80.0, ge=50.0, le=110.0),
    max_district_cap_pct: float = Query(default=110.0, ge=60.0, le=150.0),
    subsidy_budget_m_bdt: float = Query(default=5000.0, ge=0.0, le=200000.0),
    boundary_version: BoundaryVersionQ = None,
) -> Envelope[ResourceOptimizationOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(
        data=analytics.optimize_district_resources(
            db,
            audience,
            crop_code=crop_code,
            objective=objective,
            water_budget_pct=water_budget_pct,
            min_equity_floor_pct=min_equity_floor_pct,
            max_district_cap_pct=max_district_cap_pct,
            subsidy_budget_m_bdt=subsidy_budget_m_bdt,
            boundary_version=boundary_version,
        )
    )


@router.get(
    "/sensitivity",
    response_model=Envelope[EnsembleSensitivityOut],
    responses=ERRORS,
    summary="Seeded Latin-Hypercube ensemble & tornado sensitivity analysis (SIM-09)",
)
def ensemble_sensitivity(
    db: DbSession,
    audience: Audience,
    response: Response,
    admin_code: CodeQ = None,
    crop_code: CropCodeQ = "rice_boro",
    n_samples: int = Query(default=80, ge=20, le=400),
    seed: int = Query(default=20261230, ge=1, le=2_147_483_647),
    boundary_version: BoundaryVersionQ = None,
) -> Envelope[EnsembleSensitivityOut]:
    response.headers.update(spatial_cache_headers(audience))
    return Envelope(
        data=analytics.run_ensemble_sensitivity_api(
            db,
            audience,
            admin_code=admin_code,
            crop_code=crop_code,
            n_samples=n_samples,
            seed=seed,
            boundary_version=boundary_version,
        )
    )
