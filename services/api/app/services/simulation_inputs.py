"""Baseline inputs for scenario runs, read from three pinned datasets.

Nothing is substituted. An input that is missing, null or unpaired raises
`BaselineUnavailableError` naming what is missing and where.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    AdminUnit,
    Crop,
    Dataset,
    DatasetVariable,
    FoodBalanceRecord,
    Observation,
    Scenario,
    WaterBalanceRecord,
)
from app.domain import AdminLevel
from app.errors import AppError, NotFoundError
from app.services.metric_registry import CROP_SLUG, WATER_SLUG
from app.services.simulation_engine import SimBaseline

FOOD_SLUG = "faostat-food-balance-bgd"
INPUT_SLUGS = (CROP_SLUG, WATER_SLUG, FOOD_SLUG)
RICE_BALANCE_ITEM = "rice_products"
NAMES_SHOWN = 5

Season = tuple[float | None, float | None, float | None, float | None]


class BaselineUnavailableError(AppError):
    """The data cannot give this scope a baseline. The message says what is missing."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "baseline_unavailable"


@dataclass(frozen=True)
class FoodBalanceBaseline:
    year: int
    production_kt: float
    import_kt: float
    export_kt: float
    domestic_supply_kt: float


@dataclass(frozen=True)
class CropWaterInputs:
    """Crop and water rows for every district of one boundary version."""

    crop_code: str
    crop_name: str
    target_period_label: str
    districts: dict[int, tuple[str, str]]  # id -> code, name
    crop_period: str
    area_ha: dict[int, float | None]
    production_t: dict[int, float | None]
    seasons: dict[int, dict[str, Season]]


def dataset_checksums(db: Session) -> dict[str, str]:
    rows = db.execute(
        select(Dataset.slug, Dataset.checksum_sha256).where(Dataset.slug.in_(INPUT_SLUGS))
    ).tuples()
    return {slug: checksum or "unhashed" for slug, checksum in rows}


def resolve_food_balance(db: Session, is_demo: bool) -> FoodBalanceBaseline:
    """The latest national rice balance."""
    row = db.scalars(
        select(FoodBalanceRecord)
        .join(Dataset, Dataset.id == FoodBalanceRecord.dataset_id)
        .where(
            Dataset.slug == FOOD_SLUG,
            FoodBalanceRecord.item_code == RICE_BALANCE_ITEM,
            FoodBalanceRecord.is_demo == is_demo,
        )
        .order_by(FoodBalanceRecord.year.desc())
        .limit(1)
    ).one_or_none()
    if row is None:
        raise BaselineUnavailableError("The national rice food balance is missing.")
    fields = {
        "production": row.production_kt,
        "imports": row.import_kt,
        "exports": row.export_kt,
        "domestic supply": row.domestic_supply_kt,
    }
    gaps = [name for name, value in fields.items() if value is None]
    if gaps:
        raise BaselineUnavailableError(
            f"The national rice food balance for {row.year} has no value for {', '.join(gaps)}."
        )
    production, imports, exports, supply = (float(v) for v in fields.values() if v is not None)
    return FoodBalanceBaseline(row.year, production, imports, exports, supply)


def load_crop_water(db: Session, scenario: Scenario) -> CropWaterInputs:
    """Rows for the scenario's crop, boundary version and demo flag. Gaps are kept as gaps."""
    crop = db.get(Crop, scenario.crop_id)
    if crop is None:
        raise NotFoundError(f"Crop id {scenario.crop_id} not found.")
    if scenario.boundary_version_id is None:
        raise BaselineUnavailableError("The scenario does not record its boundary version.")
    districts = {
        unit_id: (code, name)
        for unit_id, code, name in db.execute(
            select(AdminUnit.id, AdminUnit.code, AdminUnit.name_en)
            .where(
                AdminUnit.boundary_version_id == scenario.boundary_version_id,
                AdminUnit.level == AdminLevel.DISTRICT,
            )
            .order_by(AdminUnit.code)
        ).tuples()
    }
    crop_rows = (
        select(Observation)
        .join(Dataset, Dataset.id == Observation.dataset_id)
        .join(DatasetVariable, DatasetVariable.id == Observation.variable_id)
        .where(
            Dataset.slug == CROP_SLUG,
            DatasetVariable.code.in_(("area_ha", "production_mt")),
            Observation.crop_id == crop.id,
            Observation.is_demo == scenario.is_demo,
            Observation.admin_unit_id.in_(districts),
        )
    )
    period = db.scalar(crop_rows.with_only_columns(func.max(Observation.period_label)))
    if period is None:
        raise BaselineUnavailableError(f"No {crop.name_en} area and production data is held.")
    figures: dict[str, dict[int, float | None]] = {"area_ha": {}, "production_mt": {}}
    for code, unit_id, value in db.execute(
        crop_rows.where(Observation.period_label == period).with_only_columns(
            DatasetVariable.code, Observation.admin_unit_id, Observation.value
        )
    ).tuples():
        figures[code][unit_id] = value

    seasons: dict[int, dict[str, Season]] = defaultdict(dict)
    for unit_id, label, *values in db.execute(
        select(
            WaterBalanceRecord.admin_unit_id,
            WaterBalanceRecord.period_label,
            WaterBalanceRecord.etc_mm,
            WaterBalanceRecord.precip_mm,
            WaterBalanceRecord.effective_precip_mm,
            WaterBalanceRecord.irrigation_efficiency,
        )
        .join(Dataset, Dataset.id == WaterBalanceRecord.dataset_id)
        .where(
            Dataset.slug == WATER_SLUG,
            WaterBalanceRecord.record_kind == "seasonal_irrigation",
            WaterBalanceRecord.crop_id == crop.id,
            WaterBalanceRecord.is_demo == scenario.is_demo,
            WaterBalanceRecord.admin_unit_id.in_(districts),
        )
        .order_by(WaterBalanceRecord.admin_unit_id, WaterBalanceRecord.period_start)
    ).all():
        seasons[unit_id][label] = (values[0], values[1], values[2], values[3])
    return CropWaterInputs(
        crop_code=crop.code,
        crop_name=crop.name_en,
        target_period_label=scenario.target_period_label,
        districts=districts,
        crop_period=period,
        area_ha=figures["area_ha"],
        production_t=figures["production_mt"],
        seasons=dict(seasons),
    )


def baseline_for(
    inputs: CropWaterInputs, food: FoodBalanceBaseline, admin_unit_id: int | None
) -> SimBaseline:
    """One district's baseline, or the country's when `admin_unit_id` is None."""
    if admin_unit_id is None:
        scope = list(inputs.districts)
        scope_code, scope_name = "NATIONAL", "National (all 64 districts)"
    elif admin_unit_id in inputs.districts:
        scope = [admin_unit_id]
        scope_code, scope_name = inputs.districts[admin_unit_id]
    else:
        raise BaselineUnavailableError("The scenario's district is not in its boundary version.")
    if not scope:
        raise BaselineUnavailableError("The boundary version has no districts.")

    def named(unit_ids: list[int]) -> str:
        names = [f"{inputs.districts[u][1]} ({inputs.districts[u][0]})" for u in unit_ids]
        more = len(names) - NAMES_SHOWN
        return ", ".join(names[:NAMES_SHOWN]) + (f" and {more} more" if more > 0 else "")

    def total(figures: dict[int, float | None], what: str) -> float:
        gaps = [u for u in scope if figures.get(u) is None]
        if gaps:
            raise BaselineUnavailableError(
                f"{inputs.crop_name} {what} for {inputs.crop_period} is missing for {named(gaps)}."
            )
        return sum(v for u in scope if (v := figures[u]) is not None)

    area = total(inputs.area_ha, "area")
    production = total(inputs.production_t, "production")
    if area <= 0 or production <= 0:
        raise BaselineUnavailableError(
            f"{inputs.crop_name} area or production for {inputs.crop_period} is zero for "
            f"{scope_name}, so there is no baseline yield."
        )

    water = _mean_seasons(inputs, scope, named)
    return SimBaseline(
        scope_code=scope_code,
        scope_name=scope_name,
        crop_code=inputs.crop_code,
        crop_name=inputs.crop_name,
        target_period_label=inputs.target_period_label,
        area_ha=round(area, 2),
        yield_t_ha=round(production / area, 4),
        etc_mm=round(water[0], 2),
        precip_mm=round(water[1], 2),
        effective_precip_mm=round(water[2], 2),
        irrigation_efficiency=round(water[3], 3),
        fbs_year=food.year,
        fbs_production_kt=food.production_kt,
        fbs_import_kt=food.import_kt,
        fbs_export_kt=food.export_kt,
        fbs_domestic_supply_kt=food.domestic_supply_kt,
    )


def _mean_seasons(
    inputs: CropWaterInputs, scope: list[int], named: Callable[[list[int]], str]
) -> list[float]:
    """Average over every season held; each district must hold them all, with no null field."""
    what = f"The {inputs.crop_name} water balance"
    without = [u for u in scope if u not in inputs.seasons]
    if without:
        raise BaselineUnavailableError(f"{what} is missing for {named(without)}.")
    expected = sorted({label for held in inputs.seasons.values() for label in held})
    rows: list[list[float]] = []
    for label in expected:
        season = {u: inputs.seasons[u].get(label) for u in scope}
        gaps = [u for u, values in season.items() if values is None or None in values]
        if gaps:
            raise BaselineUnavailableError(
                f"{what} for {label} is missing or incomplete for {named(gaps)}."
            )
        rows.extend([v for v in values if v is not None] for values in season.values() if values)
    return [sum(column) / len(rows) for column in zip(*rows, strict=True)]


def resolve_baseline(db: Session, scenario: Scenario, admin_unit_id: int | None) -> SimBaseline:
    return baseline_for(
        load_crop_water(db, scenario), resolve_food_balance(db, scenario.is_demo), admin_unit_id
    )
