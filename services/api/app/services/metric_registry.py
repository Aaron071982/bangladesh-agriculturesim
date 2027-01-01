"""The metrics a map can be coloured by, and how each one is read from the database.

Every reader is pinned to one dataset. Every unit of the requested level gets a value or the
reason it has none; nothing is filled in or carried forward from another period.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, Integer, cast, extract, func, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.db.models import (
    AdminUnit,
    AdminUnitMetric,
    BoundaryVersion,
    Crop,
    Dataset,
    DatasetVariable,
    HazardExposureRecord,
    MarketPrice,
    Observation,
    WaterBalanceRecord,
)
from app.domain import AdminLevel, DataNature, HazardType, PriceStage
from app.errors import InvalidRequestError, NotFoundError

CROP_SLUG = "brri-bbs-district-rice-2012-2024"
WATER_SLUG = "fao56-nasa-water-balance-1996-2025"
FLOOD_SLUG = "fao-eve-flood-exposure-bgd"
PRICE_SLUG = "wfp-food-prices-bgd"
WORLDCOVER_SLUG = "esa-worldcover-2021-v200"
HYDRORIVERS_SLUG = "hydrorivers-v1-asia"
CLIMATE_SLUG = "nasa-power-ag-monthly-2012-2025"
SOIL_SLUG = "isric-soilgrids-v2-bgd"

RICE_COMMODITY = "rice_coarse"
MONTHS_IN_YEAR = 12

DISTRICT = (AdminLevel.DISTRICT,)
BOTH_LEVELS = (AdminLevel.DISTRICT, AdminLevel.UPAZILA)


@dataclass(frozen=True)
class Scope:
    """Units of one level in one boundary version."""

    session: Session
    bv_id: int
    level: AdminLevel

    def units(self) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
        return AdminUnit.boundary_version_id == self.bv_id, AdminUnit.level == self.level


@dataclass
class Reading:
    """Values by unit code, and the reasons known for units without one."""

    values: dict[str, float] = field(default_factory=dict)
    reasons: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Source:
    """`periods` lists labels newest first; `read` returns one period."""

    periods: Callable[[Scope], list[str]]
    read: Callable[[Scope, str], Reading]


@dataclass(frozen=True)
class MetricDef:
    id: str
    label_en: str
    label_bn: str
    unit: str
    levels: tuple[AdminLevel, ...]
    group: str
    data_nature: DataNature
    dataset_slug: str
    note_en: str
    note_bn: str
    source: Source
    diverging: bool = False  # signed values, read against zero


@dataclass(frozen=True)
class MetricValues:
    metric: MetricDef
    level: AdminLevel
    period: str | None
    available_periods: list[str]
    values: dict[str, float | None]
    null_reasons: dict[str, str]
    citation: str | None
    is_demo: bool


def same_kind(model: Any) -> ColumnElement[bool]:
    """Synthetic rows belong to synthetic units only, and real rows to real ones."""
    matches: ColumnElement[bool] = model.is_demo == AdminUnit.is_demo
    return matches


def _record_source(
    model: Any, value: InstrumentedAttribute[float | None], slug: str, *where: ColumnElement[bool]
) -> Source:
    """One row per unit and period in a table with period_label, period_start and dataset_id."""

    def periods(scope: Scope) -> list[str]:
        stmt = (
            select(model.period_label)
            .join(AdminUnit, AdminUnit.id == model.admin_unit_id)
            .join(Dataset, Dataset.id == model.dataset_id)
            .where(
                *scope.units(),
                same_kind(model),
                Dataset.slug == slug,
                value.is_not(None),
                *where,
            )
            .group_by(model.period_label)
            .order_by(func.max(model.period_start).desc())
        )
        return list(scope.session.scalars(stmt))

    def read(scope: Scope, period: str) -> Reading:
        stmt = (
            select(AdminUnit.code, value)
            .join(model, model.admin_unit_id == AdminUnit.id)
            .join(Dataset, Dataset.id == model.dataset_id)
            .where(
                *scope.units(),
                same_kind(model),
                Dataset.slug == slug,
                model.period_label == period,
                value.is_not(None),
                *where,
            )
        )
        rows = scope.session.execute(stmt).tuples()
        return Reading({code: v for code, v in rows if v is not None})

    return Source(periods, read)


def _boro(variable: str) -> Source:
    return _record_source(
        Observation,
        Observation.value,
        CROP_SLUG,
        Observation.crop_id.in_(select(Crop.id).where(Crop.code == "rice_boro")),
        Observation.variable_id.in_(
            select(DatasetVariable.id).where(DatasetVariable.code == variable)
        ),
    )


def _heat_source() -> Source:
    """Months above the threshold, only for years in which all twelve months are known."""
    year = cast(extract("year", WaterBalanceRecord.period_start), Integer)
    month = extract("month", WaterBalanceRecord.period_start)

    def rows(scope: Scope, only: int | None = None) -> list[tuple[str, int, int, int]]:
        stmt = (
            select(
                AdminUnit.code,
                year,
                func.count(month.distinct()),
                func.sum(WaterBalanceRecord.heat_stress_months),
            )
            .join(WaterBalanceRecord, WaterBalanceRecord.admin_unit_id == AdminUnit.id)
            .join(Dataset, Dataset.id == WaterBalanceRecord.dataset_id)
            .where(
                *scope.units(),
                same_kind(WaterBalanceRecord),
                Dataset.slug == WATER_SLUG,
                WaterBalanceRecord.record_kind == "monthly_drought",
                WaterBalanceRecord.heat_stress_months.is_not(None),
                WaterBalanceRecord.max_temp_c.is_not(None),
            )
            .group_by(AdminUnit.code, year)
        )
        if only is not None:
            stmt = stmt.where(year == only)
        found = scope.session.execute(stmt).tuples()
        return [(code, yr, known, hot or 0) for code, yr, known, hot in found]

    def periods(scope: Scope) -> list[str]:
        complete = {y for _, y, known, _ in rows(scope) if known == MONTHS_IN_YEAR}
        return [str(y) for y in sorted(complete, reverse=True)]

    def read(scope: Scope, period: str) -> Reading:
        out = Reading()
        known = {code: (n, total) for code, _, n, total in rows(scope, int(period))}
        for code in _unit_codes(scope):
            months, total = known.get(code, (0, 0))
            if months == MONTHS_IN_YEAR:
                out.values[code] = float(total)
            else:
                out.reasons[code] = (
                    f"Only {months} of {MONTHS_IN_YEAR} months of {period} have a temperature "
                    "and a heat flag."
                )
        return out

    return Source(periods, read)


@dataclass(frozen=True)
class PriceChange:
    """A month's price against the same calendar month one year earlier."""

    price: float
    pct: float | None
    reason: str | None


def rice_price_changes(
    scope: Scope, *, commodity: str = RICE_COMMODITY
) -> dict[date, dict[str, PriceChange]]:
    """Every month with at least one real year-on-year pair, keyed by the month's first day."""
    stmt = (
        select(AdminUnit.code, MarketPrice.period_start, MarketPrice.value)
        .join(MarketPrice, MarketPrice.admin_unit_id == AdminUnit.id)
        .join(Dataset, Dataset.id == MarketPrice.dataset_id)
        .where(
            *scope.units(),
            same_kind(MarketPrice),
            Dataset.slug == PRICE_SLUG,
            MarketPrice.commodity_code == commodity,
            MarketPrice.price_stage == PriceStage.RETAIL,
            MarketPrice.value.is_not(None),
        )
    )
    prices = {
        (code, start.replace(day=1)): float(value)
        for code, start, value in scope.session.execute(stmt).tuples()
        if value is not None
    }
    months: dict[date, dict[str, PriceChange]] = defaultdict(dict)
    for (code, month), price in prices.items():
        earlier = month.replace(year=month.year - 1)
        before = prices.get((code, earlier))
        pct: float | None = None
        reason: str | None = None
        if before is None:
            reason = f"No price for {earlier:%Y-%m}, the same month a year earlier."
        elif before <= 0:
            reason = f"The price for {earlier:%Y-%m} is zero, so there is no percentage change."
        else:
            pct = (price - before) / before * 100
        months[month][code] = PriceChange(price, pct, reason)
    return {m: c for m, c in months.items() if any(x.pct is not None for x in c.values())}


def _price_source() -> Source:
    def periods(scope: Scope) -> list[str]:
        return [f"{m:%Y-%m}" for m in sorted(rice_price_changes(scope), reverse=True)]

    def read(scope: Scope, period: str) -> Reading:
        out = Reading()
        for code, change in rice_price_changes(scope)[date.fromisoformat(f"{period}-01")].items():
            if change.pct is not None:
                out.values[code] = change.pct
            elif change.reason is not None:
                out.reasons[code] = change.reason
        return out

    return Source(periods, read)


def _landscape(code: str, slug: str) -> Source:
    """Rows computed by `bdtwin ingest unit-profiles`, which store their own null reasons."""

    def rows(scope: Scope) -> list[tuple[str, str, float | None, str | None]]:
        stmt = (
            select(
                AdminUnit.code,
                AdminUnitMetric.period_label,
                AdminUnitMetric.value,
                AdminUnitMetric.null_reason,
            )
            .join(AdminUnitMetric, AdminUnitMetric.admin_unit_id == AdminUnit.id)
            .join(Dataset, Dataset.id == AdminUnitMetric.dataset_id)
            .where(
                *scope.units(),
                same_kind(AdminUnitMetric),
                Dataset.slug == slug,
                AdminUnitMetric.metric_code == code,
            )
        )
        return list(scope.session.execute(stmt).tuples())

    def periods(scope: Scope) -> list[str]:
        return sorted({period for _, period, _, _ in rows(scope)}, reverse=True)

    def read(scope: Scope, period: str) -> Reading:
        out = Reading()
        for unit, label, value, reason in rows(scope):
            if label != period:
                continue
            if value is not None:
                out.values[unit] = value
            elif reason is not None:
                out.reasons[unit] = reason
        return out

    return Source(periods, read)


_COVER_EN = "Share of ESA WorldCover 2021 10 m cells in the unit."
_COVER_BN = "ইউনিটের ভেতরে ESA WorldCover ২০২১-এর ১০ মিটার ঘরের অংশ।"
_BORO_EN = "District rice statistics compiled by BRRI from BBS."
_BORO_BN = "বিবিএসের তথ্য থেকে ব্রি সংকলিত জেলাভিত্তিক ধানের পরিসংখ্যান।"

METRICS: dict[str, MetricDef] = {
    m.id: m
    for m in (
        MetricDef(
            "boro_yield",
            "Boro rice yield",
            "বোরো ধানের ফলন",
            "t/ha",
            DISTRICT,
            "crops",
            DataNature.OBSERVED,
            CROP_SLUG,
            _BORO_EN,
            _BORO_BN,
            _boro("yield_t_ha"),
        ),
        MetricDef(
            "boro_production",
            "Boro rice production",
            "বোরো ধানের উৎপাদন",
            "t",
            DISTRICT,
            "crops",
            DataNature.OBSERVED,
            CROP_SLUG,
            _BORO_EN,
            _BORO_BN,
            _boro("production_mt"),
        ),
        MetricDef(
            "boro_area",
            "Boro rice area",
            "বোরো ধানের জমি",
            "ha",
            DISTRICT,
            "crops",
            DataNature.OBSERVED,
            CROP_SLUG,
            _BORO_EN,
            _BORO_BN,
            _boro("area_ha"),
        ),
        MetricDef(
            "spei3",
            "Drought index (SPEI-3)",
            "খরা সূচক (SPEI-3)",
            "index",
            DISTRICT,
            "climate",
            DataNature.ESTIMATED,
            WATER_SLUG,
            "Three-month water balance against 1996-2025. Negative is drier than usual.",
            "১৯৯৬-২০২৫ সালের তুলনায় তিন মাসের পানির ভারসাম্য। ঋণাত্মক মান মানে স্বাভাবিকের চেয়ে শুষ্ক।",
            _record_source(
                WaterBalanceRecord,
                WaterBalanceRecord.spei_3,
                WATER_SLUG,
                WaterBalanceRecord.record_kind == "monthly_drought",
            ),
            diverging=True,
        ),
        MetricDef(
            "heat_stress_months",
            "Months with heat stress",
            "তাপপীড়নের মাস",
            "months",
            DISTRICT,
            "climate",
            DataNature.ESTIMATED,
            WATER_SLUG,
            "Months in the year whose maximum temperature was above 35 °C.",
            "বছরের যে মাসগুলোতে সর্বোচ্চ তাপমাত্রা ৩৫ °সে-এর বেশি ছিল।",
            _heat_source(),
        ),
        MetricDef(
            "flooded_cropland",
            "Flooded cropland",
            "প্লাবিত ফসলি জমি",
            "ha",
            DISTRICT,
            "flood",
            DataNature.OBSERVED,
            FLOOD_SLUG,
            "Cropland under water seen by satellite in a 10-day period. Not flood depth.",
            "১০ দিনের সময়কালে উপগ্রহে দেখা প্লাবিত ফসলি জমি। এটি বন্যার গভীরতা নয়।",
            _record_source(
                HazardExposureRecord,
                HazardExposureRecord.exposed_cropland_ha,
                FLOOD_SLUG,
                HazardExposureRecord.hazard_type == HazardType.FLOOD_EXPOSURE,
            ),
        ),
        MetricDef(
            "rice_price_yoy",
            "Rice price change in a year",
            "এক বছরে চালের দামের পরিবর্তন",
            "%",
            DISTRICT,
            "prices",
            DataNature.OBSERVED,
            PRICE_SLUG,
            "Coarse rice retail price against the same month a year earlier. Not farm-gate.",
            "আগের বছরের একই মাসের তুলনায় মোটা চালের খুচরা দাম। এটি কৃষকের বিক্রয়মূল্য নয়।",
            _price_source(),
            diverging=True,
        ),
        MetricDef(
            "cropland_share",
            "Cropland",
            "ফসলি জমি",
            "%",
            BOTH_LEVELS,
            "landscape",
            DataNature.ESTIMATED,
            WORLDCOVER_SLUG,
            _COVER_EN,
            _COVER_BN,
            _landscape("lc_40", WORLDCOVER_SLUG),
        ),
        MetricDef(
            "tree_cover_share",
            "Tree cover",
            "বৃক্ষ আচ্ছাদন",
            "%",
            BOTH_LEVELS,
            "landscape",
            DataNature.ESTIMATED,
            WORLDCOVER_SLUG,
            _COVER_EN,
            _COVER_BN,
            _landscape("lc_10", WORLDCOVER_SLUG),
        ),
        MetricDef(
            "water_share",
            "Permanent water",
            "স্থায়ী জলাশয়",
            "%",
            BOTH_LEVELS,
            "landscape",
            DataNature.ESTIMATED,
            WORLDCOVER_SLUG,
            _COVER_EN,
            _COVER_BN,
            _landscape("lc_80", WORLDCOVER_SLUG),
        ),
        MetricDef(
            "drainage_density",
            "River density",
            "নদীর ঘনত্ব",
            "km/km2",
            BOTH_LEVELS,
            "landscape",
            DataNature.ESTIMATED,
            HYDRORIVERS_SLUG,
            "HydroRIVERS length per area. A modelled river network, not surveyed channels.",
            "আয়তন অনুযায়ী HydroRIVERS নদীর দৈর্ঘ্য। এটি মডেলভিত্তিক নদীজাল, জরিপ করা নদী নয়।",
            _landscape("drainage_density_km_km2", HYDRORIVERS_SLUG),
        ),
    )
}


def _unit_codes(scope: Scope) -> list[str]:
    stmt = select(AdminUnit.code).where(*scope.units()).order_by(AdminUnit.code)
    return list(scope.session.scalars(stmt))


def no_value_reason(period: str) -> str:
    return f"The source has no value for {period}."


def get_metric(metric_id: str) -> MetricDef:
    metric = METRICS.get(metric_id)
    if metric is None:
        raise NotFoundError(f"Unknown metric '{metric_id}'. Known metrics: {', '.join(METRICS)}.")
    return metric


def dataset_facts(session: Session, slugs: set[str]) -> dict[str, tuple[str | None, bool]]:
    """Citation and demo flag by dataset slug."""
    stmt = select(Dataset.slug, Dataset.citation, Dataset.is_demo).where(Dataset.slug.in_(slugs))
    return {slug: (citation, demo) for slug, citation, demo in session.execute(stmt).tuples()}


def available_periods(session: Session, bv: BoundaryVersion, metric: MetricDef) -> list[str]:
    return metric.source.periods(Scope(session, bv.id, metric.levels[0]))


def metric_values(
    session: Session,
    bv: BoundaryVersion,
    metric_id: str,
    level: AdminLevel | None = None,
    period: str | None = None,
) -> MetricValues:
    """One metric for every unit of a level, at `period` or the newest one with data."""
    metric = get_metric(metric_id)
    level = level or metric.levels[0]
    if level is AdminLevel.DIVISION:
        raise InvalidRequestError(
            f"Metric '{metric.id}' has no {level.value} values. Valid levels: "
            f"{', '.join(x.value for x in metric.levels)}."
        )
    held = level in metric.levels
    scope = Scope(session, bv.id, level)
    periods = metric.source.periods(scope if held else Scope(session, bv.id, metric.levels[0]))
    if period is not None and period not in periods:
        raise InvalidRequestError(
            f"Metric '{metric.id}' has no data for period '{period}'. "
            + (f"Newest period: {periods[0]}." if periods else "No period has data.")
        )
    chosen = (period or (periods[0] if periods else None)) if held else None
    reading = metric.source.read(scope, chosen) if chosen else Reading()
    if not held:
        fallback = f"Held by {metric.levels[0].value} only."
    elif chosen:
        fallback = no_value_reason(chosen)
    else:
        fallback = "No data is loaded for this metric."
    codes = _unit_codes(scope)
    citation, _ = dataset_facts(session, {metric.dataset_slug}).get(
        metric.dataset_slug, (None, False)
    )
    return MetricValues(
        metric=metric,
        level=level,
        period=chosen,
        available_periods=periods,
        values={code: reading.values.get(code) for code in codes},
        null_reasons={
            code: reading.reasons.get(code, fallback)
            for code in codes
            if code not in reading.values
        },
        citation=citation,
        is_demo=bv.is_demo,
    )
