"""Everything held about one district or upazila, each value with its source or a reason.

Map metrics come from `metric_registry`, so a profile and the map cannot disagree. District-only
figures never appear in an upazila's own sections; they sit under `parent_district`.
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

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
    SoilProfile,
    WaterBalanceRecord,
)
from app.domain import AdminLevel, DataNature, HazardType, PriceStage, PublicationAudience
from app.errors import InvalidRequestError
from app.schemas.profile import (
    DistrictSectionsOut,
    ParentDistrictOut,
    ProfileAlertsOut,
    ProfileAncestorOut,
    ProfileIdentityOut,
    ProfileItemOut,
    ProfilePointOut,
    ProfileSectionOut,
    ProfileSeriesOut,
    ProfileSimulationsOut,
    ProfileSourceOut,
    UnitProfileOut,
)
from app.services import analytics, geography, phase6
from app.services import metric_registry as reg

NO_UPAZILA_DATA = "No verified upazila figures are held. See the district-level values."
NO_LANDSCAPE = "Landscape figures have not been computed for this unit."
NO_SALINITY = "Coastal soil salinity needs an SRDI data agreement; no value is held."

Label = tuple[str, str]

LANDSCAPE_LABELS: dict[str, Label] = {
    "landscape_type": ("Landscape type", "ভূপ্রকৃতির ধরন"),
    "lc_10": ("Tree cover", "বৃক্ষ আচ্ছাদন"),
    "lc_20": ("Shrubland", "ঝোপঝাড়"),
    "lc_30": ("Grassland", "তৃণভূমি"),
    "lc_40": ("Cropland", "ফসলি জমি"),
    "lc_50": ("Built-up", "নির্মিত এলাকা"),
    "lc_60": ("Bare or sparse vegetation", "উন্মুক্ত বা স্বল্প উদ্ভিদের জমি"),
    "lc_70": ("Snow and ice", "তুষার ও বরফ"),
    "lc_80": ("Permanent water", "স্থায়ী জলাশয়"),
    "lc_90": ("Herbaceous wetland", "তৃণময় জলাভূমি"),
    "lc_95": ("Mangroves", "ম্যানগ্রোভ বন"),
    "lc_100": ("Moss and lichen", "শৈবাল ও লাইকেন"),
    "lc_unclassified": ("Unclassified", "অশ্রেণিবদ্ধ"),
    "river_length_km": ("River length", "নদীর দৈর্ঘ্য"),
    "drainage_density_km_km2": ("River density", "নদীর ঘনত্ব"),
    "max_stream_order": ("Largest stream order", "সর্বোচ্চ স্রোতক্রম"),
    "elevation_min_m": ("Lowest height", "সর্বনিম্ন উচ্চতা"),
    "elevation_mean_m": ("Mean height", "গড় উচ্চতা"),
    "elevation_max_m": ("Highest height", "সর্বোচ্চ উচ্চতা"),
}
AREA_LABEL: Label = ("Area", "আয়তন")

CROPS: dict[str, tuple[str, str, str]] = {
    "rice_boro": ("boro", "Boro rice", "বোরো ধানের"),
    "rice_aman": ("aman", "Aman rice", "আমন ধানের"),
    "rice_aus": ("aus", "Aus rice", "আউশ ধানের"),
}
CROP_VARIABLES: dict[str, tuple[str, str, str, str]] = {
    "yield_t_ha": ("yield", "yield", "ফলন", "t/ha"),
    "production_mt": ("production", "production", "উৎপাদন", "t"),
    "area_ha": ("area", "area", "জমি", "ha"),
}

CLIMATE: dict[str, tuple[str, Label, str, str]] = {
    "precip_mm": (
        "rain_annual",
        ("Rainfall in the year", "বছরের মোট বৃষ্টিপাত"),
        "mm",
        "Sum of the 12 monthly totals, NASA POWER grid estimate.",
    ),
    "temp_mean_c": (
        "temp_mean",
        ("Mean temperature", "গড় তাপমাত্রা"),
        "°C",
        "Mean of the 12 monthly means, NASA POWER grid estimate.",
    ),
    "temp_max_c": (
        "temp_max",
        ("Highest monthly maximum temperature", "সর্বোচ্চ মাসিক তাপমাত্রা"),
        "°C",
        "Highest of the 12 monthly maxima, NASA POWER grid estimate.",
    ),
}

SOIL_FIELDS: tuple[tuple[str, str, Label, str], ...] = (
    ("ph", "ph_h2o", ("Soil pH", "মাটির পিএইচ"), "pH"),
    ("organic_carbon", "soc_g_kg", ("Organic carbon", "জৈব কার্বন"), "g/kg"),
    ("clay", "clay_pct", ("Clay", "এঁটেল কণা"), "%"),
    ("silt", "silt_pct", ("Silt", "পলি কণা"), "%"),
    ("sand", "sand_pct", ("Sand", "বালি কণা"), "%"),
    ("bulk_density", "bulk_density_kg_dm3", ("Bulk density", "মাটির ঘনত্ব"), "kg/dm3"),
    (
        "suitability_boro",
        "suitability_boro",
        ("Suitability for Boro", "বোরো চাষের উপযোগিতা"),
        "class",
    ),
    (
        "suitability_aman",
        "suitability_aman",
        ("Suitability for Aman", "আমন চাষের উপযোগিতা"),
        "class",
    ),
    (
        "suitability_aus",
        "suitability_aus",
        ("Suitability for Aus", "আউশ চাষের উপযোগিতা"),
        "class",
    ),
)
SALINITY_LABEL: Label = ("Soil salinity", "মাটির লবণাক্ততা")
SOIL_NOTE = "ISRIC SoilGrids 2.0 model estimate for 0-30 cm. Suitability leaves out salinity."


def _missing(item_id: str, label: Label, reason: str, unit: str | None = None) -> ProfileItemOut:
    return ProfileItemOut(
        id=item_id, label_en=label[0], label_bn=label[1], unit=unit, null_reason=reason
    )


def _from_registry(
    session: Session, bv: BoundaryVersion, unit: AdminUnit, metric_id: str
) -> ProfileItemOut:
    found = reg.metric_values(session, bv, metric_id, unit.level)
    metric = found.metric
    return ProfileItemOut(
        id=metric.id,
        label_en=metric.label_en,
        label_bn=metric.label_bn,
        value=found.values[unit.code],
        unit=metric.unit,
        period=found.period,
        data_nature=metric.data_nature,
        dataset_slug=metric.dataset_slug,
        note=metric.note_en,
        note_bn=metric.note_bn,
        null_reason=found.null_reasons.get(unit.code),
    )


def _landscape_items(session: Session, unit: AdminUnit) -> dict[str, ProfileItemOut]:
    rows = session.execute(
        select(AdminUnitMetric, Dataset.slug)
        .join(Dataset, Dataset.id == AdminUnitMetric.dataset_id)
        .where(AdminUnitMetric.admin_unit_id == unit.id, AdminUnitMetric.is_demo == unit.is_demo)
    ).tuples()
    labels = {**LANDSCAPE_LABELS, "area_km2": AREA_LABEL}
    return {
        row.metric_code: ProfileItemOut(
            id=row.metric_code,
            label_en=labels[row.metric_code][0],
            label_bn=labels[row.metric_code][1],
            value=row.value if row.value is not None else row.value_text,
            unit=row.unit,
            period=row.period_label,
            data_nature=row.data_nature,
            dataset_slug=slug,
            note=row.method_note,
            null_reason=row.null_reason,
        )
        for row, slug in rows
        if row.metric_code in labels
    }


def _crops(session: Session, unit: AdminUnit) -> ProfileSectionOut:
    """Latest crop year for each rice season, and its full series with gaps left as gaps."""
    keys = (Crop.code, DatasetVariable.code, Observation.period_label)
    base = (
        select(*keys)
        .join(Dataset, Dataset.id == Observation.dataset_id)
        .join(Crop, Crop.id == Observation.crop_id)
        .join(DatasetVariable, DatasetVariable.id == Observation.variable_id)
        .where(
            Dataset.slug == reg.CROP_SLUG,
            Crop.code.in_(CROPS),
            Observation.is_demo == unit.is_demo,
        )
    )
    held = (
        base.join(AdminUnit, AdminUnit.id == Observation.admin_unit_id)
        .where(
            AdminUnit.boundary_version_id == unit.boundary_version_id,
            AdminUnit.level == unit.level,
            Observation.value.is_not(None),
        )
        .group_by(*keys)
        .order_by(func.max(Observation.period_start))
    )
    periods: dict[tuple[str, str], list[str]] = defaultdict(list)
    for crop, variable, period in session.execute(held).tuples():
        periods[crop, variable].append(period)
    own = {
        (crop, variable, period): value
        for crop, variable, period, value in session.execute(
            base.add_columns(Observation.value).where(Observation.admin_unit_id == unit.id)
        ).tuples()
    }

    section = ProfileSectionOut(items=[])
    for crop, (crop_id, crop_en, crop_bn) in CROPS.items():
        for variable, (var_id, var_en, var_bn, measure) in CROP_VARIABLES.items():
            item_id, label = f"{crop_id}_{var_id}", (f"{crop_en} {var_en}", f"{crop_bn} {var_bn}")
            years = periods[crop, variable]
            if not years:
                section.items.append(
                    _missing(item_id, label, "No crop statistics are loaded.", measure)
                )
                continue
            value = own.get((crop, variable, years[-1]))
            section.items.append(
                ProfileItemOut(
                    id=item_id,
                    label_en=label[0],
                    label_bn=label[1],
                    value=value,
                    unit=measure,
                    period=years[-1],
                    data_nature=DataNature.OBSERVED,
                    dataset_slug=reg.CROP_SLUG,
                    null_reason=reg.no_value_reason(years[-1]) if value is None else None,
                )
            )
            points = {p: own.get((crop, variable, p)) for p in _with_gaps(years)}
            if any(v is not None for v in points.values()):
                section.series.append(
                    ProfileSeriesOut(
                        id=item_id,
                        label_en=label[0],
                        label_bn=label[1],
                        unit=measure,
                        data_nature=DataNature.OBSERVED,
                        dataset_slug=reg.CROP_SLUG,
                        points=[ProfilePointOut(period=p, value=v) for p, v in points.items()],
                    )
                )
    return section


def _with_gaps(labels: list[str]) -> list[str]:
    """Every crop year from the first to the last, including years no district reported."""
    first, last = int(labels[0][:4]), int(labels[-1][:4])
    return [f"{year}-{(year + 1) % 100:02d}" for year in range(first, last + 1)]


def _climate(session: Session, unit: AdminUnit) -> ProfileSectionOut:
    """Yearly climate figures, only for years in which all twelve months are known."""
    rows = session.execute(
        select(DatasetVariable.code, Observation.period_start, Observation.value)
        .join(Dataset, Dataset.id == Observation.dataset_id)
        .join(DatasetVariable, DatasetVariable.id == Observation.variable_id)
        .where(
            Observation.admin_unit_id == unit.id,
            Observation.is_demo == unit.is_demo,
            Dataset.slug == reg.CLIMATE_SLUG,
            DatasetVariable.code.in_(CLIMATE),
            Observation.value.is_not(None),
        )
    ).tuples()
    years: dict[tuple[str, int], list[float]] = defaultdict(list)
    for variable, start, value in rows:
        if value is not None:
            years[variable, start.year].append(value)
    items = []
    for variable, (item_id, label, measure, note) in CLIMATE.items():
        complete = [
            (year, values)
            for (code, year), values in years.items()
            if code == variable and len(values) == reg.MONTHS_IN_YEAR
        ]
        if not complete:
            items.append(_missing(item_id, label, "No year has all 12 months of data.", measure))
            continue
        year, values = max(complete)
        total = {
            "precip_mm": sum(values),
            "temp_mean_c": sum(values) / len(values),
            "temp_max_c": max(values),
        }[variable]
        items.append(
            ProfileItemOut(
                id=item_id,
                label_en=label[0],
                label_bn=label[1],
                value=round(total, 2),
                unit=measure,
                period=str(year),
                data_nature=DataNature.ESTIMATED,
                dataset_slug=reg.CLIMATE_SLUG,
                note=note,
            )
        )
    items.append(_irrigation(session, unit))
    return ProfileSectionOut(items=items)


def _irrigation(session: Session, unit: AdminUnit) -> ProfileItemOut:
    label = ("Boro irrigation need", "বোরো ধানের সেচের চাহিদা")
    row = session.execute(
        select(WaterBalanceRecord.gross_irrigation_mm, WaterBalanceRecord.period_label)
        .join(Dataset, Dataset.id == WaterBalanceRecord.dataset_id)
        .join(Crop, Crop.id == WaterBalanceRecord.crop_id)
        .where(
            WaterBalanceRecord.admin_unit_id == unit.id,
            WaterBalanceRecord.is_demo == unit.is_demo,
            WaterBalanceRecord.record_kind == "seasonal_irrigation",
            WaterBalanceRecord.gross_irrigation_mm.is_not(None),
            Dataset.slug == reg.WATER_SLUG,
            Crop.code == "rice_boro",
        )
        .order_by(WaterBalanceRecord.period_start.desc())
        .limit(1)
    ).one_or_none()
    if row is None:
        return _missing("boro_irrigation", label, "No irrigation estimate is held.", "mm")
    return ProfileItemOut(
        id="boro_irrigation",
        label_en=label[0],
        label_bn=label[1],
        value=row[0],
        unit="mm",
        period=row[1],
        data_nature=DataNature.ESTIMATED,
        dataset_slug=reg.WATER_SLUG,
        note="FAO-56 crop water need less effective rain, at an assumed 60% efficiency.",
    )


def _flood_peak(session: Session, unit: AdminUnit) -> ProfileItemOut:
    label = ("Largest flooded cropland on record", "নথিভুক্ত সর্বোচ্চ প্লাবিত ফসলি জমি")
    row = session.execute(
        select(HazardExposureRecord.exposed_cropland_ha, HazardExposureRecord.period_label)
        .join(Dataset, Dataset.id == HazardExposureRecord.dataset_id)
        .where(
            HazardExposureRecord.admin_unit_id == unit.id,
            HazardExposureRecord.is_demo == unit.is_demo,
            HazardExposureRecord.hazard_type == HazardType.FLOOD_EXPOSURE,
            HazardExposureRecord.exposed_cropland_ha.is_not(None),
            Dataset.slug == reg.FLOOD_SLUG,
        )
        .order_by(HazardExposureRecord.exposed_cropland_ha.desc())
        .limit(1)
    ).one_or_none()
    if row is None:
        return _missing("flood_peak", label, "No flood observation is held.", "ha")
    return ProfileItemOut(
        id="flood_peak",
        label_en=label[0],
        label_bn=label[1],
        value=row[0],
        unit="ha",
        period=row[1],
        data_nature=DataNature.OBSERVED,
        dataset_slug=reg.FLOOD_SLUG,
        note="Largest 10-day satellite flood extent since the record began. Not flood depth.",
    )


def _latest_price(session: Session, unit: AdminUnit) -> ProfileItemOut:
    label = ("Coarse rice retail price", "মোটা চালের খুচরা দাম")
    row = session.execute(
        select(MarketPrice.value, MarketPrice.unit, MarketPrice.period_label)
        .join(Dataset, Dataset.id == MarketPrice.dataset_id)
        .where(
            MarketPrice.admin_unit_id == unit.id,
            MarketPrice.is_demo == unit.is_demo,
            MarketPrice.commodity_code == reg.RICE_COMMODITY,
            MarketPrice.price_stage == PriceStage.RETAIL,
            MarketPrice.value.is_not(None),
            Dataset.slug == reg.PRICE_SLUG,
        )
        .order_by(MarketPrice.period_start.desc())
        .limit(1)
    ).one_or_none()
    if row is None:
        return _missing("rice_price", label, "No market in this district reports a price.")
    return ProfileItemOut(
        id="rice_price",
        label_en=label[0],
        label_bn=label[1],
        value=row[0],
        unit=row[1],
        period=row[2],
        data_nature=DataNature.OBSERVED,
        dataset_slug=reg.PRICE_SLUG,
        note="Latest month this district reported. A retail price, not a farm-gate price.",
    )


def _soil(session: Session, unit: AdminUnit) -> ProfileSectionOut:
    soil = session.scalars(
        select(SoilProfile)
        .join(Dataset, Dataset.id == SoilProfile.dataset_id)
        .where(
            SoilProfile.admin_unit_id == unit.id,
            SoilProfile.is_demo == unit.is_demo,
            Dataset.slug == reg.SOIL_SLUG,
        )
        .order_by(SoilProfile.depth_interval)
        .limit(1)
    ).one_or_none()
    items = []
    for item_id, attr, label, measure in SOIL_FIELDS:
        value = getattr(soil, attr) if soil is not None else None
        if value is None:
            items.append(_missing(item_id, label, "The soil source has no value.", measure))
            continue
        items.append(
            ProfileItemOut(
                id=item_id,
                label_en=label[0],
                label_bn=label[1],
                value=value,
                unit=measure,
                period="static",
                data_nature=DataNature.ESTIMATED,
                dataset_slug=reg.SOIL_SLUG,
                note=SOIL_NOTE,
            )
        )
    items.append(_missing("salinity", SALINITY_LABEL, NO_SALINITY, "dS/m"))
    return ProfileSectionOut(items=items)


def _district_sections(
    session: Session, bv: BoundaryVersion, unit: AdminUnit, audience: PublicationAudience
) -> DistrictSectionsOut:
    def metric(metric_id: str) -> ProfileItemOut:
        return _from_registry(session, bv, unit, metric_id)

    runs = phase6.district_runs(session, unit.id, audience)
    return DistrictSectionsOut(
        crops=_crops(session, unit),
        climate=_climate(session, unit),
        drought_heat=ProfileSectionOut(items=[metric("spei3"), metric("heat_stress_months")]),
        flood=ProfileSectionOut(items=[metric("flooded_cropland"), _flood_peak(session, unit)]),
        soil=_soil(session, unit),
        prices=ProfileSectionOut(items=[_latest_price(session, unit), metric("rice_price_yoy")]),
        alerts=ProfileAlertsOut(items=analytics.district_alerts(session, unit)),
        simulations=ProfileSimulationsOut(
            runs=runs,
            null_reason=None if runs else "No scenario has been run for this district.",
        ),
    )


def _upazila_sections() -> DistrictSectionsOut:
    def empty() -> ProfileSectionOut:
        return ProfileSectionOut(items=[], null_reason=NO_UPAZILA_DATA)

    return DistrictSectionsOut(
        crops=empty(),
        climate=empty(),
        drought_heat=empty(),
        flood=empty(),
        soil=empty(),
        prices=empty(),
        alerts=ProfileAlertsOut(items=[], null_reason="Alerts are worked out by district."),
        simulations=ProfileSimulationsOut(
            runs=[], null_reason="Scenarios run by district, not by upazila."
        ),
    )


def _sources(session: Session, slugs: set[str]) -> list[ProfileSourceOut]:
    rows = session.execute(
        select(
            Dataset.slug,
            Dataset.title,
            Dataset.citation,
            Dataset.license_name,
            Dataset.source_url,
            Dataset.data_nature,
            Dataset.is_demo,
        )
        .where(Dataset.slug.in_(slugs))
        .order_by(Dataset.slug)
    ).all()
    return [
        ProfileSourceOut(
            dataset_slug=r.slug,
            title=r.title,
            citation=r.citation,
            license_name=r.license_name,
            source_url=r.source_url,
            data_nature=r.data_nature,
            is_demo=r.is_demo,
        )
        for r in rows
    ]


def build_profile(
    session: Session, bv: BoundaryVersion, code: str, audience: PublicationAudience
) -> UnitProfileOut:
    unit = geography.find_unit(session, bv, code, load_geom=False)
    if unit.level is AdminLevel.DIVISION or unit.parent is None:
        raise InvalidRequestError("Profiles are held for districts and upazilas, not divisions.")
    ancestors: list[AdminUnit] = []
    parent: AdminUnit | None = unit.parent
    while parent is not None:
        ancestors.insert(0, parent)
        parent = parent.parent

    held = _landscape_items(session, unit)
    area = held.pop("area_km2", None) or _missing("area_km2", AREA_LABEL, NO_LANDSCAPE, "km2")
    landscape = ProfileSectionOut(
        items=[held[c] for c in LANDSCAPE_LABELS if c in held],
        null_reason=None if held else NO_LANDSCAPE,
    )
    district = unit if unit.level is AdminLevel.DISTRICT else unit.parent
    sections = _district_sections(session, bv, district, audience)
    own = sections if district is unit else _upazila_sections()

    shown = [area, *landscape.items]
    for part in (
        sections.crops,
        sections.climate,
        sections.drought_heat,
        sections.flood,
        sections.soil,
        sections.prices,
    ):
        shown.extend(part.items)
    slugs = {item.dataset_slug for item in shown if item.dataset_slug}
    slugs |= {s.dataset_slug for s in sections.crops.series}
    slugs |= {a.dataset_slug for a in sections.alerts.items if a.dataset_slug}

    identity = geography.get_unit(session, bv, code)
    return UnitProfileOut(
        **{name: getattr(own, name) for name in DistrictSectionsOut.model_fields},
        boundary_version=bv.code,
        identity=ProfileIdentityOut(**identity.model_dump(), area=area),
        hierarchy=[
            ProfileAncestorOut(level=a.level, code=a.code, name_en=a.name_en, name_bn=a.name_bn)
            for a in ancestors
        ],
        landscape=landscape,
        parent_district=None
        if district is unit
        else ParentDistrictOut(
            code=district.code,
            name_en=district.name_en,
            name_bn=district.name_bn,
            sections=sections,
        ),
        sources=_sources(session, slugs),
    )
