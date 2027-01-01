"""Read-only query services for Phase 3 crops, climate (ENV-01), forecasts, and district reports.

Strictly SELECT-only so every API endpoint works under the least-privilege `bdtwin_api` role.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, defer, joinedload

from app.config import get_settings
from app.db.models import (
    AdminUnit,
    BoundaryVersion,
    Crop,
    Dataset,
    DatasetVariable,
    Forecast,
    ModelVersion,
    Observation,
)
from app.domain import AdminLevel, DataNature, ObservationQualityFlag, PublicationAudience
from app.errors import InvalidRequestError, NotFoundError
from app.etl.crops_climate import BRRI_DATASET_SLUG, FAOSTAT_DATASET_SLUG, NASA_DATASET_SLUG
from app.schemas.intelligence import (
    ClimateMonthOut,
    CropNationalYearRow,
    CropObservationOut,
    CropOut,
    CropSummaryOut,
    DistrictClimateSummaryOut,
    DistrictCropSnapshotOut,
    DistrictReportOut,
    FaostatReconciliationRow,
    ForecastPointOut,
    ModelVersionOut,
    PilotDistrictSummaryOut,
    ReportDatasetCitationOut,
)
from app.services import geography

PILOT_REGIMES: dict[str, str] = {
    "BD5064": "Northwest Barind Tract (groundwater-irrigated)",
    "BD6090": "Northeast Haor Basin (pre-monsoon flash-flood exposed)",
    "BD4087": "Southwest Coastal Belt (dry-season salinity)",
    "BD2003": "Chittagong Hill Tracts (upland relief; overlaps 3D terrain pilot)",
}

VALID_CROP_VARIABLES: frozenset[str] = frozenset({"area_ha", "yield_t_ha", "production_mt"})


def list_crops(session: Session) -> list[CropOut]:
    rows = session.scalars(select(Crop).order_by(Crop.is_pilot.desc(), Crop.code)).all()
    return [
        CropOut(
            code=r.code,
            name_en=r.name_en,
            name_bn=r.name_bn,
            season=r.season,
            growing_window=r.growing_window,
            description=r.description,
            is_pilot=r.is_pilot,
        )
        for r in rows
    ]


def _resolve_crop(session: Session, crop_code: str) -> Crop:
    crop = session.scalars(select(Crop).where(Crop.code == crop_code)).one_or_none()
    if crop is None:
        valid = [c.code for c in session.scalars(select(Crop).order_by(Crop.code)).all()]
        raise InvalidRequestError(
            f"Unknown crop '{crop_code}'. Supported crops: {', '.join(valid) or 'none loaded'}."
        )
    return crop


def _resolve_district(session: Session, bv: BoundaryVersion, admin_code: str) -> AdminUnit:
    unit = session.scalars(
        select(AdminUnit)
        .options(defer(AdminUnit.geom), defer(AdminUnit.label_point))
        .where(
            AdminUnit.boundary_version_id == bv.id,
            AdminUnit.code == admin_code,
        )
    ).one_or_none()
    if unit is None:
        raise NotFoundError(
            f"Administrative unit '{admin_code}' not found in boundary version '{bv.code}'."
        )
    if unit.level is not AdminLevel.DISTRICT:
        raise InvalidRequestError(
            f"District-level crop and climate series require a district code; "
            f"'{admin_code}' is level '{unit.level.value}'."
        )
    return unit


def list_crop_observations(
    session: Session,
    audience: PublicationAudience,
    *,
    crop_code: str | None = None,
    admin_code: str | None = None,
    variable_code: str | None = None,
    period_label: str | None = None,
    boundary_version: str | None = None,
    limit: int = 500,
    offset: int = 0,
) -> tuple[list[CropObservationOut], int]:
    bv = geography.resolve_boundary_version(session, boundary_version, audience)
    if variable_code is not None and variable_code not in VALID_CROP_VARIABLES:
        raise InvalidRequestError(
            f"Unknown crop variable '{variable_code}'. "
            f"Choose one of: {', '.join(sorted(VALID_CROP_VARIABLES))}."
        )
    crop_id: int | None = None
    if crop_code is not None:
        crop_id = _resolve_crop(session, crop_code).id
    unit_id: int | None = None
    if admin_code is not None:
        unit_id = _resolve_district(session, bv, admin_code).id

    stmt = (
        select(
            AdminUnit.code,
            AdminUnit.name_en,
            AdminUnit.name_bn,
            Crop.code,
            Crop.name_en,
            DatasetVariable.code,
            DatasetVariable.unit,
            Observation.period_label,
            Observation.period_start,
            Observation.period_end,
            Observation.value,
            Observation.data_nature,
            Observation.quality_flag,
            Observation.quality_notes,
            Dataset.slug,
            Dataset.citation,
            Observation.source_page,
            Observation.source_url,
            Observation.is_demo,
        )
        .select_from(Observation)
        .join(AdminUnit, Observation.admin_unit_id == AdminUnit.id)
        .join(DatasetVariable, Observation.variable_id == DatasetVariable.id)
        .join(Dataset, Observation.dataset_id == Dataset.id)
        .join(Crop, Observation.crop_id == Crop.id)
        .where(
            AdminUnit.boundary_version_id == bv.id,
            Observation.is_demo == AdminUnit.is_demo,
            Observation.crop_id.is_not(None),
        )
    )
    if crop_id is not None:
        stmt = stmt.where(Observation.crop_id == crop_id)
    if unit_id is not None:
        stmt = stmt.where(Observation.admin_unit_id == unit_id)
    if variable_code is not None:
        stmt = stmt.where(DatasetVariable.code == variable_code)
    if period_label is not None:
        stmt = stmt.where(Observation.period_label == period_label)

    all_rows = session.execute(
        stmt.order_by(
            Observation.period_start,
            AdminUnit.code,
            Crop.code,
            DatasetVariable.code,
        )
    ).all()
    total = len(all_rows)
    page = all_rows[offset : offset + limit]
    items = [
        CropObservationOut(
            admin_code=r[0],
            admin_name_en=r[1],
            admin_name_bn=r[2],
            crop_code=r[3],
            crop_name_en=r[4],
            variable_code=r[5],
            unit=r[6],
            period_label=r[7],
            period_start=r[8],
            period_end=r[9],
            value=r[10],
            data_nature=r[11],
            quality_flag=r[12],
            quality_notes=r[13],
            dataset_slug=r[14],
            citation=r[15],
            source_page=r[16],
            source_url=r[17],
            is_demo=r[18],
        )
        for r in page
    ]
    return items, total


def _load_reconciliation() -> list[FaostatReconciliationRow]:
    root = Path(os.environ.get("DATA_ROOT") or get_settings().data_root)
    recon_path = root / "processed" / "crops" / "faostat_reconciliation_v1.json"
    if not recon_path.is_file():
        return []
    payload = json.loads(recon_path.read_text(encoding="utf-8"))
    rows = payload.get("rows", [])
    return [FaostatReconciliationRow.model_validate(item) for item in rows]


def crop_summary(
    session: Session,
    audience: PublicationAudience,
    *,
    boundary_version: str | None = None,
) -> CropSummaryOut:
    bv = geography.resolve_boundary_version(session, boundary_version, audience)
    ds = session.scalars(select(Dataset).where(Dataset.slug == BRRI_DATASET_SLUG)).one_or_none()
    obs = session.execute(
        select(
            Observation.period_label,
            Observation.period_start,
            Crop.code,
            Crop.name_en,
            DatasetVariable.code,
            Observation.value,
            Observation.quality_flag,
            AdminUnit.code,
            AdminUnit.name_en,
            AdminUnit.name_bn,
        )
        .select_from(Observation)
        .join(AdminUnit, Observation.admin_unit_id == AdminUnit.id)
        .join(DatasetVariable, Observation.variable_id == DatasetVariable.id)
        .join(Crop, Observation.crop_id == Crop.id)
        .where(
            AdminUnit.boundary_version_id == bv.id,
            Observation.is_demo == AdminUnit.is_demo,
            Observation.crop_id.is_not(None),
            DatasetVariable.code.in_(["area_ha", "production_mt", "yield_t_ha"]),
        )
    ).all()
    if not obs:
        return CropSummaryOut(
            latest_crop_year=None,
            national_totals_by_crop=[],
            annual_series=[],
            pilot_districts=[],
            reconciliation=_load_reconciliation(),
            dataset_slug=ds.slug if ds else None,
            citation=ds.citation if ds else None,
            license_name=ds.license_name if ds else None,
        )

    # Aggregate national totals per (period_label, crop_code) without loading PostGIS geometries.
    agg: dict[tuple[str, str], dict[str, Any]] = {}
    pilot_series: dict[str, dict[str, dict[str, float | None]]] = {}
    pilot_meta: dict[str, tuple[str, str, str | None]] = {}
    periods_order: dict[str, date] = {}

    for (
        period_label,
        period_start,
        crop_code,
        crop_name_en,
        var_code,
        val,
        q_flag,
        admin_code,
        admin_name_en,
        admin_name_bn,
    ) in obs:
        periods_order[period_label] = period_start
        key = (period_label, crop_code)
        bucket = agg.setdefault(
            key,
            {
                "period_label": period_label,
                "crop_code": crop_code,
                "crop_name_en": crop_name_en,
                "area": 0.0,
                "prod": 0.0,
                "districts": set(),
                "flagged": set(),
            },
        )
        if var_code == "area_ha" and val is not None:
            bucket["area"] += val
            bucket["districts"].add(admin_code)
        elif var_code == "production_mt" and val is not None:
            bucket["prod"] += val
        if q_flag is not ObservationQualityFlag.OK:
            bucket["flagged"].add(admin_code)

        if crop_code == "rice_boro" and admin_code in PILOT_REGIMES:
            pilot_meta[admin_code] = (admin_code, admin_name_en, admin_name_bn)
            pilot_series.setdefault(admin_code, {}).setdefault(period_label, {})[var_code] = val

    sorted_periods = sorted(periods_order.keys(), key=lambda lbl: periods_order[lbl])
    latest_period = sorted_periods[-1]

    annual_series: list[CropNationalYearRow] = []
    for period in sorted_periods:
        for crop_code in ("rice_boro", "rice_aman", "rice_aus"):
            b = agg.get((period, crop_code))
            if not b:
                continue
            area = round(float(b["area"]), 2)
            prod = round(float(b["prod"]), 2)
            wy = round(prod / area, 3) if area > 0 else None
            annual_series.append(
                CropNationalYearRow(
                    period_label=period,
                    crop_code=crop_code,
                    crop_name_en=str(b["crop_name_en"]),
                    total_area_ha=area,
                    total_production_mt=prod,
                    weighted_yield_t_ha=wy,
                    districts_reporting=len(b["districts"]),
                    flagged_districts=len(b["flagged"]),
                )
            )

    latest_rows = [r for r in annual_series if r.period_label == latest_period]

    pilot_out: list[PilotDistrictSummaryOut] = []
    for pcode, regime in PILOT_REGIMES.items():
        meta = pilot_meta.get(pcode)
        if meta is None:
            continue
        p_code, p_name_en, p_name_bn = meta
        p_by_yr = pilot_series.get(pcode, {})
        latest_vals = p_by_yr.get(latest_period, {})
        all_yields = [float(y) for v in p_by_yr.values() if (y := v.get("yield_t_ha")) is not None]
        pilot_out.append(
            PilotDistrictSummaryOut(
                code=p_code,
                name_en=p_name_en,
                name_bn=p_name_bn,
                agro_regime=regime,
                latest_period=latest_period,
                boro_area_ha=latest_vals.get("area_ha"),
                boro_production_mt=latest_vals.get("production_mt"),
                boro_yield_t_ha=latest_vals.get("yield_t_ha"),
                mean_yield_2012_2024_t_ha=(
                    round(sum(all_yields) / len(all_yields), 3) if all_yields else None
                ),
            )
        )

    return CropSummaryOut(
        latest_crop_year=latest_period,
        national_totals_by_crop=latest_rows,
        annual_series=annual_series,
        pilot_districts=pilot_out,
        reconciliation=_load_reconciliation(),
        dataset_slug=ds.slug if ds else None,
        citation=ds.citation if ds else None,
        license_name=ds.license_name if ds else None,
        data_nature=ds.data_nature if ds else DataNature.OBSERVED,
        is_demo=bool(ds.is_demo) if ds else False,
    )


def list_climate_months(
    session: Session,
    audience: PublicationAudience,
    *,
    admin_code: str,
    start_year: int | None = None,
    end_year: int | None = None,
    boundary_version: str | None = None,
) -> list[ClimateMonthOut]:
    bv = geography.resolve_boundary_version(session, boundary_version, audience)
    unit = _resolve_district(session, bv, admin_code)
    if start_year is not None and end_year is not None and end_year < start_year:
        raise InvalidRequestError("end_year must be greater than or equal to start_year.")

    stmt = (
        select(Observation)
        .join(Observation.dataset)
        .join(Observation.variable)
        .options(joinedload(Observation.variable), joinedload(Observation.dataset))
        .where(
            Observation.admin_unit_id == unit.id,
            Observation.is_demo == unit.is_demo,
            Dataset.slug == NASA_DATASET_SLUG,
        )
    )
    if start_year is not None:
        stmt = stmt.where(Observation.period_start >= date_floor(start_year))
    if end_year is not None:
        stmt = stmt.where(Observation.period_start <= date_ceil(end_year))

    rows = list(session.scalars(stmt.order_by(Observation.period_start)).unique())
    by_period: dict[str, dict[str, Any]] = {}
    for o in rows:
        bucket = by_period.setdefault(
            o.period_label,
            {
                "period_label": o.period_label,
                "period_start": o.period_start,
                "period_end": o.period_end,
                "data_nature": o.data_nature,
                "dataset_slug": o.dataset.slug,
                "citation": o.dataset.citation,
                "values": {},
            },
        )
        bucket["values"][o.variable.code] = o.value

    out: list[ClimateMonthOut] = []
    for label in sorted(by_period.keys()):
        b = by_period[label]
        vals: dict[str, float | None] = b["values"]
        out.append(
            ClimateMonthOut(
                admin_code=unit.code,
                admin_name_en=unit.name_en,
                admin_name_bn=unit.name_bn,
                period_label=label,
                period_start=b["period_start"],
                period_end=b["period_end"],
                precip_mm=vals.get("precip_mm"),
                temp_mean_c=vals.get("temp_mean_c"),
                temp_min_c=vals.get("temp_min_c"),
                temp_max_c=vals.get("temp_max_c"),
                rh_mean_pct=vals.get("rh_mean_pct"),
                soil_wetness_root=vals.get("soil_wetness_root"),
                solar_rad_mj_m2_d=vals.get("solar_rad_mj_m2_d"),
                data_nature=b["data_nature"],
                dataset_slug=b["dataset_slug"],
                citation=b["citation"],
            )
        )
    return out


def date_floor(year: int) -> date:
    return date(year, 1, 1)


def date_ceil(year: int) -> date:
    return date(year, 12, 31)


def _model_to_out(mv: ModelVersion) -> ModelVersionOut:
    return ModelVersionOut(
        slug=mv.slug,
        name=mv.name,
        algorithm=mv.algorithm,
        crop_code=mv.crop.code,
        crop_name_en=mv.crop.name_en,
        target_variable=mv.target_variable,
        target_unit=mv.target_unit,
        training_start=mv.training_start,
        training_end=mv.training_end,
        split_strategy=mv.split_strategy,
        horizon_type=mv.horizon_type,
        seed=mv.seed,
        is_baseline=mv.is_baseline,
        beats_baselines=mv.beats_baselines,
        model_card=mv.model_card,
        backtest_metrics=mv.backtest_metrics,
        dataset_checksums=mv.dataset_checksums,
        is_active=mv.is_active,
        is_demo=mv.is_demo,
    )


def list_models(
    session: Session,
    *,
    crop_code: str | None = None,
    target_variable: str | None = None,
) -> list[ModelVersionOut]:
    stmt = (
        select(ModelVersion)
        .join(ModelVersion.crop)
        .options(joinedload(ModelVersion.crop))
        .where(ModelVersion.is_active.is_(True))
    )
    if crop_code is not None:
        _resolve_crop(session, crop_code)
        stmt = stmt.where(Crop.code == crop_code)
    if target_variable is not None:
        stmt = stmt.where(ModelVersion.target_variable == target_variable)
    rows = list(
        session.scalars(
            stmt.order_by(
                ModelVersion.target_variable, ModelVersion.is_baseline.desc(), ModelVersion.slug
            )
        ).unique()
    )
    return [_model_to_out(r) for r in rows]


def get_model(session: Session, slug: str) -> ModelVersionOut:
    mv = (
        session.scalars(
            select(ModelVersion)
            .options(joinedload(ModelVersion.crop))
            .where(ModelVersion.slug == slug)
        )
        .unique()
        .one_or_none()
    )
    if mv is None:
        raise NotFoundError(f"Forecast model '{slug}' not found.")
    return _model_to_out(mv)


def list_forecasts(
    session: Session,
    audience: PublicationAudience,
    *,
    model_slug: str | None = None,
    admin_code: str | None = None,
    variable_code: str | None = None,
    include_backtest: bool = True,
    boundary_version: str | None = None,
    limit: int = 1000,
    offset: int = 0,
) -> tuple[list[ForecastPointOut], int]:
    bv = geography.resolve_boundary_version(session, boundary_version, audience)
    unit_id: int | None = None
    if admin_code is not None:
        unit_id = _resolve_district(session, bv, admin_code).id
    if model_slug is not None:
        get_model(session, model_slug)

    stmt = (
        select(
            ModelVersion.slug,
            ModelVersion.name,
            AdminUnit.code,
            AdminUnit.name_en,
            AdminUnit.name_bn,
            Crop.code,
            Forecast.variable_code,
            Forecast.unit,
            Forecast.period_label,
            Forecast.period_start,
            Forecast.period_end,
            Forecast.horizon_type,
            Forecast.data_nature,
            Forecast.point_estimate,
            Forecast.lower_80,
            Forecast.upper_80,
            Forecast.lower_95,
            Forecast.upper_95,
            Forecast.actual_value,
            Forecast.is_backtest,
            Forecast.is_pilot_district,
            Forecast.is_demo,
        )
        .select_from(Forecast)
        .join(ModelVersion, Forecast.model_version_id == ModelVersion.id)
        .join(AdminUnit, Forecast.admin_unit_id == AdminUnit.id)
        .join(Crop, Forecast.crop_id == Crop.id)
        .where(AdminUnit.boundary_version_id == bv.id, Forecast.is_demo == AdminUnit.is_demo)
    )
    if model_slug is not None:
        stmt = stmt.where(ModelVersion.slug == model_slug)
    if unit_id is not None:
        stmt = stmt.where(Forecast.admin_unit_id == unit_id)
    if variable_code is not None:
        stmt = stmt.where(Forecast.variable_code == variable_code)
    if not include_backtest:
        stmt = stmt.where(Forecast.is_backtest.is_(False))

    all_rows = session.execute(
        stmt.order_by(
            ModelVersion.slug,
            AdminUnit.code,
            Forecast.period_start,
            Forecast.is_backtest.desc(),
        )
    ).all()
    total = len(all_rows)
    page = all_rows[offset : offset + limit]
    items = [
        ForecastPointOut(
            model_slug=r[0],
            model_name=r[1],
            admin_code=r[2],
            admin_name_en=r[3],
            admin_name_bn=r[4],
            crop_code=r[5],
            variable_code=r[6],
            unit=r[7],
            period_label=r[8],
            period_start=r[9],
            period_end=r[10],
            horizon_type=r[11],
            data_nature=r[12],
            point_estimate=r[13],
            lower_80=r[14],
            upper_80=r[15],
            lower_95=r[16],
            upper_95=r[17],
            actual_value=r[18],
            is_backtest=r[19],
            is_pilot_district=r[20],
            is_demo=r[21],
        )
        for r in page
    ]
    return items, total


def build_district_report(
    session: Session,
    audience: PublicationAudience,
    *,
    admin_code: str,
    boundary_version: str | None = None,
) -> DistrictReportOut:
    bv = geography.resolve_boundary_version(session, boundary_version, audience)
    unit = _resolve_district(session, bv, admin_code)
    parent = session.get(AdminUnit, unit.parent_id) if unit.parent_id else None

    obs, _ = list_crop_observations(
        session, audience, admin_code=unit.code, boundary_version=bv.code, limit=5000, offset=0
    )
    by_crop_period: dict[tuple[str, str], dict[str, Any]] = {}
    for o in obs:
        key = (o.crop_code, o.period_label)
        bucket = by_crop_period.setdefault(
            key,
            {
                "crop_code": o.crop_code,
                "crop_name_en": o.crop_name_en,
                "period_label": o.period_label,
                "period_start": o.period_start,
                "area_ha": None,
                "yield_t_ha": None,
                "production_mt": None,
                "quality_flag": o.quality_flag,
                "quality_notes": o.quality_notes,
            },
        )
        bucket[o.variable_code] = o.value
        if o.quality_flag is not ObservationQualityFlag.OK:
            bucket["quality_flag"] = o.quality_flag
            bucket["quality_notes"] = o.quality_notes

    crops_bn = {c.code: c.name_bn for c in session.scalars(select(Crop)).all()}
    periods = sorted(
        {v["period_label"] for v in by_crop_period.values()},
        key=lambda p: int(p.split("-", maxsplit=1)[0]),
    )
    latest_period = periods[-1] if periods else None

    crop_latest: list[DistrictCropSnapshotOut] = []
    if latest_period:
        for cc in ("rice_boro", "rice_aman", "rice_aus"):
            b = by_crop_period.get((cc, latest_period))
            if b:
                crop_latest.append(
                    DistrictCropSnapshotOut(
                        crop_code=cc,
                        crop_name_en=str(b["crop_name_en"]),
                        crop_name_bn=crops_bn.get(cc),
                        period_label=latest_period,
                        area_ha=b["area_ha"],
                        yield_t_ha=b["yield_t_ha"],
                        production_mt=b["production_mt"],
                        quality_flag=b["quality_flag"],
                        quality_notes=b["quality_notes"],
                    )
                )

    boro_history: list[DistrictCropSnapshotOut] = []
    for p in periods:
        b = by_crop_period.get(("rice_boro", p))
        if b:
            boro_history.append(
                DistrictCropSnapshotOut(
                    crop_code="rice_boro",
                    crop_name_en=str(b["crop_name_en"]),
                    crop_name_bn=crops_bn.get("rice_boro"),
                    period_label=p,
                    area_ha=b["area_ha"],
                    yield_t_ha=b["yield_t_ha"],
                    production_mt=b["production_mt"],
                    quality_flag=b["quality_flag"],
                    quality_notes=b["quality_notes"],
                )
            )

    climate = list_climate_months(session, audience, admin_code=unit.code, boundary_version=bv.code)
    clim_summary: DistrictClimateSummaryOut | None = None
    if climate:
        precip_by_yr: dict[int, float] = {}
        temps: list[float] = []
        max_temps: list[float] = []
        wetness: list[float] = []
        for c in climate:
            if c.precip_mm is not None:
                yr = c.period_start.year
                precip_by_yr[yr] = precip_by_yr.get(yr, 0.0) + c.precip_mm
            if c.temp_mean_c is not None:
                temps.append(c.temp_mean_c)
            if c.temp_max_c is not None:
                max_temps.append(c.temp_max_c)
            if c.soil_wetness_root is not None:
                wetness.append(c.soil_wetness_root)
        clim_summary = DistrictClimateSummaryOut(
            period_start=climate[0].period_label,
            period_end=climate[-1].period_label,
            months_count=len(climate),
            mean_annual_precip_mm=(
                round(sum(precip_by_yr.values()) / len(precip_by_yr), 1) if precip_by_yr else None
            ),
            mean_temp_c=round(sum(temps) / len(temps), 2) if temps else None,
            max_temp_c=round(max(max_temps), 2) if max_temps else None,
            mean_soil_wetness=round(sum(wetness) / len(wetness), 3) if wetness else None,
            dataset_slug=NASA_DATASET_SLUG,
            data_nature=DataNature.ESTIMATED,
        )

    forecasts, _ = list_forecasts(
        session, audience, admin_code=unit.code, boundary_version=bv.code, limit=500, offset=0
    )
    models = list_models(session, crop_code="rice_boro")

    dataset_slugs = [BRRI_DATASET_SLUG, NASA_DATASET_SLUG, FAOSTAT_DATASET_SLUG]
    if bv.dataset_id:
        bv_ds = session.get(Dataset, bv.dataset_id)
        if bv_ds:
            dataset_slugs.insert(0, bv_ds.slug)
    ds_rows = list(
        session.scalars(
            select(Dataset)
            .options(joinedload(Dataset.source))
            .where(Dataset.slug.in_(dataset_slugs))
            .order_by(Dataset.slug)
        ).unique()
    )
    citations = [
        ReportDatasetCitationOut(
            slug=d.slug,
            title=d.title,
            publisher=d.source.publisher,
            data_nature=d.data_nature,
            license_name=d.license_name,
            license_status=d.license_status.value,
            citation=d.citation,
            checksum_sha256=d.checksum_sha256,
            source_url=d.source_url,
        )
        for d in ds_rows
    ]

    return DistrictReportOut(
        generated_at=datetime.now(UTC),
        admin_code=unit.code,
        admin_name_en=unit.name_en,
        admin_name_bn=unit.name_bn,
        division_name_en=parent.name_en if parent else None,
        division_name_bn=parent.name_bn if parent else None,
        boundary_version=bv.code,
        is_demo=unit.is_demo,
        source_area_sqkm=unit.source_area_sqkm,
        is_pilot_district=unit.code in PILOT_REGIMES,
        pilot_agro_regime=PILOT_REGIMES.get(unit.code),
        latest_crop_year=latest_period,
        crop_latest=crop_latest,
        boro_history=boro_history,
        climate_summary=clim_summary,
        forecasts=forecasts,
        models=models,
        datasets=citations,
        disclaimers=[
            "Internal analytical report generated by the Bangladesh Agricultural Digital Twin.",
            "Observed rice values are milled/cleaned rice reported by BRRI/BBS Yearbooks.",
            "Climate series are NASA POWER 0.5-deg satellite/reanalysis estimates, not BMD gauges.",
            "Forecasts are correlational statistical projections with bootstrap intervals; "
            "not peer-reviewed, legally cleared (GOV-01), or government-certified.",
        ],
    )


def render_district_report_markdown(report: DistrictReportOut) -> str:
    """Render an audit-ready Markdown district profile with units, intervals, and citations."""
    lines: list[str] = [
        f"# District Agricultural Profile: {report.admin_name_en}"
        + (f" ({report.admin_name_bn})" if report.admin_name_bn else ""),
        "",
        *(["> **SYNTHETIC DEMO DATA** - not a real district.", ""] if report.is_demo else []),
        f"- **P-Code:** `{report.admin_code}`",
        f"- **Division:** {report.division_name_en or 'Unknown'}"
        + (f" ({report.division_name_bn})" if report.division_name_bn else ""),
        f"- **Boundary Version:** `{report.boundary_version}`",
        f"- **Generated (UTC):** {report.generated_at.isoformat()}",
    ]
    if report.is_pilot_district and report.pilot_agro_regime:
        lines.append(f"- **Pilot Regime (CROP-02):** {report.pilot_agro_regime}")
    lines.extend(["", "## Disclaimers & Governance Status", ""])
    for d in report.disclaimers:
        lines.append(f"- {d}")

    lines.extend(["", f"## Latest Rice Production ({report.latest_crop_year or 'n/a'})", ""])
    lines.append("| Season | Area (ha) | Yield (t/ha) | Production (t, milled) | Quality Flag |")
    lines.append("|---|---:|---:|---:|---|")
    for c in report.crop_latest:
        a = f"{c.area_ha:,.1f}" if c.area_ha is not None else "NULL"
        y = f"{c.yield_t_ha:.3f}" if c.yield_t_ha is not None else "NULL"
        p = f"{c.production_mt:,.1f}" if c.production_mt is not None else "NULL"
        lines.append(f"| {c.crop_name_en} | {a} | {y} | {p} | `{c.quality_flag.value}` |")

    lines.extend(["", "## Boro Rice Historical Series (Observed, BRRI/BBS)", ""])
    lines.append("| Crop Year | Area (ha) | Yield (t/ha) | Production (t) |")
    lines.append("|---|---:|---:|---:|")
    for h in report.boro_history:
        a = f"{h.area_ha:,.1f}" if h.area_ha is not None else "NULL"
        y = f"{h.yield_t_ha:.3f}" if h.yield_t_ha is not None else "NULL"
        p = f"{h.production_mt:,.1f}" if h.production_mt is not None else "NULL"
        lines.append(f"| {h.period_label} | {a} | {y} | {p} |")

    if report.climate_summary:
        cs = report.climate_summary
        lines.extend(["", "## Agroclimatic Summary (Estimated, NASA POWER)", ""])
        lines.append(
            f"- **Window:** {cs.period_start} to {cs.period_end} ({cs.months_count} months)"
        )
        precip_str = (
            f"{cs.mean_annual_precip_mm:,.1f} mm/yr"
            if cs.mean_annual_precip_mm is not None
            else "NULL"
        )
        temp_str = f"{cs.mean_temp_c:.2f} °C" if cs.mean_temp_c is not None else "NULL"
        max_str = f"{cs.max_temp_c:.2f} °C" if cs.max_temp_c is not None else "NULL"
        wet_str = (
            f"{cs.mean_soil_wetness:.3f} (0-1)" if cs.mean_soil_wetness is not None else "NULL"
        )
        lines.append(f"- **Mean annual precipitation:** {precip_str}")
        lines.append(f"- **Mean 2 m air temperature:** {temp_str}")
        lines.append(f"- **Peak monthly max temperature:** {max_str}")
        lines.append(f"- **Mean root-zone soil wetness:** {wet_str}")

    forward_yield = [
        f for f in report.forecasts if not f.is_backtest and f.variable_code == "yield_t_ha"
    ]
    if forward_yield:
        lines.extend(["", "## Boro Yield Near-Term Forecasts (Forecast, Not Observed)", ""])
        lines.append(
            "| Model | Period | Point (t/ha) | 80% Interval (t/ha) | 95% Interval (t/ha) |"
        )
        lines.append("|---|---|---:|---:|---:|")
        for f in forward_yield:
            lines.append(
                f"| `{f.model_slug}` | {f.period_label} | {f.point_estimate:.3f} | "
                f"{f.lower_80:.3f} to {f.upper_80:.3f} | {f.lower_95:.3f} to {f.upper_95:.3f} |"
            )

    lines.extend(["", "## Data Provenance, Licences & Checksums", ""])
    for ds in report.datasets:
        lines.append(f"### `{ds.slug}` — {ds.title}")
        lines.append(f"- **Publisher:** {ds.publisher}")
        lines.append(f"- **Data nature:** `{ds.data_nature.value}`")
        lines.append(f"- **Licence:** {ds.license_name or 'Unverified'} (`{ds.license_status}`)")
        if ds.citation:
            lines.append(f"- **Citation:** {ds.citation}")
        if ds.checksum_sha256:
            lines.append(f"- **SHA-256:** `{ds.checksum_sha256}`")
        if ds.source_url:
            lines.append(f"- **Source URL:** {ds.source_url}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
