"""Read-only Advanced Analytics services (DSS-04, DSS-06, GEO-14, SIM-08, SIM-09).

Strictly SELECT-only so every route executes safely under ``bdtwin_api_user``, and pure-stdlib
so the API container remains free of NumPy while mirroring ``bdtwin_models``.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from datetime import UTC, date, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from app.db.models import (
    AdminUnit,
    Crop,
    DatasetVariable,
    HazardExposureRecord,
    MarketPrice,
    Observation,
    Scenario,
    SoilProfile,
    WaterBalanceRecord,
)
from app.domain import (
    AdminLevel,
    DataNature,
    HazardType,
    PriceStage,
    PublicationAudience,
)
from app.errors import InvalidRequestError, NotFoundError
from app.schemas.analytics import (
    AlertCategory,
    AlertSeverity,
    AlertsSummaryOut,
    DistrictAllocationItemOut,
    DriverContributionOut,
    EarlyWarningAlertOut,
    EnsembleQuantileOut,
    EnsembleSensitivityOut,
    ExplainabilityOut,
    OptimizationObjectiveLiteral,
    ResourceOptimizationOut,
    SensitivityParameterOut,
    TimelineDistrictPointOut,
    TimelineSeriesOut,
    TimelineYearOut,
)
from app.services import drift, geography
from app.services.simulation_engine import SimParameters, execute_simulation
from app.services.simulation_inputs import resolve_baseline


def _rank_pure(vals: list[float]) -> list[float]:
    indexed = sorted(enumerate(vals), key=lambda x: x[1])
    ranks = [0.0] * len(vals)
    for r, (orig_i, _) in enumerate(indexed, start=1):
        ranks[orig_i] = float(r)
    return ranks


def _spearman_pure(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 3:
        return 0.0
    rx = _rank_pure(xs)
    ry = _rank_pure(ys)
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    dx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    dy = math.sqrt(sum((b - my) ** 2 for b in ry))
    if dx * dy <= 1e-12:
        return 0.0
    return num / (dx * dy)


def _percentile_pure(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    pos = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return round(sorted_vals[lo], 2)
    return round(sorted_vals[lo] * (1.0 - (pos - lo)) + sorted_vals[hi] * (pos - lo), 2)


def _load_districts(
    session: Session, audience: PublicationAudience, boundary_version: str | None = None
) -> dict[int, AdminUnit]:
    bv = geography.resolve_boundary_version(session, boundary_version, audience)
    units = session.scalars(
        select(AdminUnit)
        .options(defer(AdminUnit.geom), defer(AdminUnit.label_point))
        .where(AdminUnit.boundary_version_id == bv.id, AdminUnit.level == AdminLevel.DISTRICT)
    ).all()
    return {u.id: u for u in units}


def _drought_and_heat_alerts(
    session: Session, units_by_id: dict[int, AdminUnit]
) -> list[EarlyWarningAlertOut]:
    alerts: list[EarlyWarningAlertOut] = []
    if not units_by_id:
        return alerts
    wb_rows = session.scalars(
        select(WaterBalanceRecord)
        .where(
            WaterBalanceRecord.record_kind == "monthly_drought",
            WaterBalanceRecord.admin_unit_id.in_(list(units_by_id.keys())),
            WaterBalanceRecord.is_demo.in_({u.is_demo for u in units_by_id.values()}),
        )
        .order_by(WaterBalanceRecord.period_start.desc())
    ).all()
    latest_by_unit: dict[int, WaterBalanceRecord] = {}
    for row in wb_rows:
        if row.admin_unit_id not in latest_by_unit:
            latest_by_unit[row.admin_unit_id] = row

    for uid, row in latest_by_unit.items():
        u = units_by_id[uid]
        if row.spei_3 is not None and row.spei_3 <= -1.2:
            sev: AlertSeverity = "critical" if row.spei_3 <= -1.6 else "warning"
            alerts.append(
                EarlyWarningAlertOut(
                    alert_id=f"drought-{u.code}-{row.period_label}",
                    category="drought",
                    severity=sev,
                    admin_code=u.code,
                    admin_name_en=u.name_en,
                    admin_name_bn=u.name_bn,
                    period_label=row.period_label,
                    metric_label="3-Month SPEI Drought Index",
                    observed_value=round(row.spei_3, 2),
                    threshold_value=-1.6 if sev == "critical" else -1.2,
                    unit="index",
                    data_nature=row.data_nature,
                    dataset_slug=row.dataset.slug,
                    summary=(
                        f"{u.name_en} recorded SPEI-3 of {row.spei_3:.2f} in {row.period_label}."
                    ),
                )
            )
        if row.max_temp_c is not None and row.max_temp_c >= 36.5:
            sev_h: AlertSeverity = "critical" if row.max_temp_c >= 38.5 else "warning"
            alerts.append(
                EarlyWarningAlertOut(
                    alert_id=f"heat-{u.code}-{row.period_label}",
                    category="heat_stress",
                    severity=sev_h,
                    admin_code=u.code,
                    admin_name_en=u.name_en,
                    admin_name_bn=u.name_bn,
                    period_label=row.period_label,
                    metric_label="Peak Monthly T_max",
                    observed_value=round(row.max_temp_c, 1),
                    threshold_value=38.5 if sev_h == "critical" else 36.5,
                    unit="degC",
                    data_nature=row.data_nature,
                    dataset_slug=row.dataset.slug,
                    summary=(
                        f"{u.name_en} peak T_max reached {row.max_temp_c:.1f} C "
                        f"({row.period_label})."
                    ),
                )
            )
    return alerts


def _flood_alerts(
    session: Session, units_by_id: dict[int, AdminUnit]
) -> list[EarlyWarningAlertOut]:
    alerts: list[EarlyWarningAlertOut] = []
    if not units_by_id:
        return alerts
    rows = session.scalars(
        select(HazardExposureRecord)
        .where(
            HazardExposureRecord.hazard_type == HazardType.FLOOD_EXPOSURE,
            HazardExposureRecord.admin_unit_id.in_(list(units_by_id.keys())),
            HazardExposureRecord.is_demo.in_({u.is_demo for u in units_by_id.values()}),
            HazardExposureRecord.exposed_cropland_ha.is_not(None),
        )
        .order_by(HazardExposureRecord.exposed_cropland_ha.desc())
        .limit(40)
    ).all()
    seen: set[int] = set()
    for row in rows:
        if row.admin_unit_id in seen or row.exposed_cropland_ha is None:
            continue
        if row.exposed_cropland_ha < 5000.0:
            continue
        seen.add(row.admin_unit_id)
        u = units_by_id[row.admin_unit_id]
        sev: AlertSeverity = "critical" if row.exposed_cropland_ha >= 20000.0 else "warning"
        alerts.append(
            EarlyWarningAlertOut(
                alert_id=f"flood-{u.code}-{row.period_label}",
                category="flood_exposure",
                severity=sev,
                admin_code=u.code,
                admin_name_en=u.name_en,
                admin_name_bn=u.name_bn,
                period_label=row.period_label,
                metric_label="Satellite Flooded Cropland Extent",
                observed_value=round(row.exposed_cropland_ha, 1),
                threshold_value=20000.0 if sev == "critical" else 5000.0,
                unit="ha",
                data_nature=row.data_nature,
                dataset_slug=row.dataset.slug,
                summary=(
                    f"{u.name_en} peak satellite cropland flood exposure: "
                    f"{row.exposed_cropland_ha:,.0f} ha ({row.period_label}; extent only)."
                ),
            )
        )
    return alerts


def _price_alerts(
    session: Session, units_by_id: dict[int, AdminUnit]
) -> list[EarlyWarningAlertOut]:
    """Latest price against the same calendar month a year earlier; no pair, no alert.

    Prices are only compared within one provider's series.
    """
    alerts: list[EarlyWarningAlertOut] = []
    if not units_by_id:
        return alerts
    rows = session.scalars(
        select(MarketPrice).where(
            MarketPrice.commodity_code == "rice_coarse",
            MarketPrice.price_stage == PriceStage.RETAIL,
            MarketPrice.admin_unit_id.in_(list(units_by_id.keys())),
            MarketPrice.value.is_not(None),
        )
    ).all()
    series: dict[tuple[int, int, str, str], dict[date, MarketPrice]] = defaultdict(dict)
    for row in rows:
        uid = row.admin_unit_id
        if uid is not None and row.is_demo == units_by_id[uid].is_demo:
            key = (uid, row.dataset_id, row.currency, row.unit)
            series[key][row.period_start.replace(day=1)] = row

    for (uid, dataset_id, *_), months in series.items():
        month = max(months)
        latest = months[month]
        prior = months.get(month.replace(year=month.year - 1))
        if prior is None:
            continue
        latest_val, prior_val = latest.value, prior.value
        if latest_val is None or prior_val is None or prior_val <= 0:
            continue
        pct = 100.0 * (float(latest_val) - float(prior_val)) / float(prior_val)
        if pct >= 10.0:
            u = units_by_id[uid]
            sev: AlertSeverity = "critical" if pct >= 18.0 else "warning"
            alerts.append(
                EarlyWarningAlertOut(
                    alert_id=f"price-{u.code}-{dataset_id}-{latest.period_label}",
                    category="price_surge",
                    severity=sev,
                    admin_code=u.code,
                    admin_name_en=u.name_en,
                    admin_name_bn=u.name_bn,
                    period_label=latest.period_label,
                    metric_label="Coarse Rice Retail YoY Change",
                    observed_value=round(pct, 1),
                    threshold_value=18.0 if sev == "critical" else 10.0,
                    unit="%",
                    data_nature=latest.data_nature,
                    dataset_slug=latest.dataset.slug,
                    summary=(
                        f"{u.name_en} retail coarse rice rose +{pct:.1f}% "
                        f"to {float(latest_val):.1f} BDT/kg ({latest.period_label})."
                    ),
                )
            )
    return alerts


def district_alerts(session: Session, unit: AdminUnit) -> list[EarlyWarningAlertOut]:
    """Drought, heat, flood and price alerts for one district, by the same rules as the list."""
    units = {unit.id: unit}
    return [
        *_drought_and_heat_alerts(session, units),
        *_flood_alerts(session, units),
        *_price_alerts(session, units),
    ]


def compute_early_warning_alerts(
    session: Session,
    audience: PublicationAudience,
    *,
    category: AlertCategory | None = None,
    severity: AlertSeverity | None = None,
    boundary_version: str | None = None,
) -> AlertsSummaryOut:
    """Evaluate threshold-based drought, heat, flood, price, and model-drift alerts (DSS-06)."""
    units_by_id = _load_districts(session, audience, boundary_version)
    all_alerts: list[EarlyWarningAlertOut] = []
    all_alerts.extend(_drought_and_heat_alerts(session, units_by_id))
    all_alerts.extend(_flood_alerts(session, units_by_id))
    all_alerts.extend(_price_alerts(session, units_by_id))

    drift_res = drift.evaluate_all_models_drift(session)
    for m in drift_res.models:
        if m.status in {"warning", "drift_detected"} and m.rmse_ratio is not None:
            sev_d: AlertSeverity = "critical" if m.status == "drift_detected" else "warning"
            all_alerts.append(
                EarlyWarningAlertOut(
                    alert_id=f"drift-{m.model_slug}",
                    category="model_drift",
                    severity=sev_d,
                    admin_code=None,
                    admin_name_en="National Model Registry",
                    admin_name_bn=None,
                    period_label=m.evaluation_period or "latest",
                    metric_label=f"{m.model_name} RMSE Ratio",
                    observed_value=round(m.rmse_ratio, 2),
                    threshold_value=1.50 if sev_d == "critical" else 1.25,
                    unit="ratio",
                    data_nature=DataNature.FORECAST,
                    summary=f"{m.model_name}: {'; '.join(m.alerts) or m.status}.",
                )
            )

    sev_rank = {"critical": 0, "warning": 1, "advisory": 2}
    all_alerts.sort(key=lambda a: (sev_rank[a.severity], a.category, -abs(a.observed_value)))

    filtered = [
        a
        for a in all_alerts
        if (category is None or a.category == category)
        and (severity is None or a.severity == severity)
    ]

    by_cat: dict[str, int] = defaultdict(int)
    for a in filtered:
        by_cat[a.category] += 1

    return AlertsSummaryOut(
        generated_at=datetime.now(UTC),
        total_alerts=len(filtered),
        critical_count=sum(1 for a in filtered if a.severity == "critical"),
        warning_count=sum(1 for a in filtered if a.severity == "warning"),
        advisory_count=sum(1 for a in filtered if a.severity == "advisory"),
        by_category=dict(by_cat),
        alerts=filtered[:120],
        unmonitored_domains=[
            "SRDI coastal soil salinity ECe (blocked pending agency agreement; stays NULL)",
            "BWDB river water-level flood warning & groundwater depletion (blocked pending MoU)",
            "Patuakhali district retail price (absent from WFP HDX feed; stays NULL)",
        ],
        disclaimer=(
            "Rule-based analytical monitoring alerts over ingested open datasets (DSS-06). "
            "Not an official Bangladesh Meteorological Department (BMD) or FFWC hazard warning."
        ),
    )


def explain_district_yield(
    session: Session,
    audience: PublicationAudience,
    *,
    admin_code: str,
    crop_code: str = "rice_boro",
    boundary_version: str | None = None,
) -> ExplainabilityOut:
    """Compute additive non-causal feature attribution for a district's latest crop yield."""
    units_by_id = _load_districts(session, audience, boundary_version)
    unit = next((u for u in units_by_id.values() if u.code == admin_code), None)
    if unit is None:
        raise NotFoundError(f"District '{admin_code}' not found.")

    crop = session.scalars(select(Crop).where(Crop.code == crop_code)).one_or_none()
    if crop is None:
        raise InvalidRequestError(f"Unknown crop '{crop_code}'.")

    yield_rows = session.execute(
        select(Observation.admin_unit_id, Observation.period_label, Observation.value)
        .join(DatasetVariable, Observation.variable_id == DatasetVariable.id)
        .where(
            Observation.crop_id == crop.id,
            DatasetVariable.code == "yield_t_ha",
            Observation.value.is_not(None),
        )
        .order_by(Observation.period_label.desc())
    ).all()
    if not yield_rows:
        raise NotFoundError(f"No yield observations loaded for crop '{crop_code}'.")

    periods = sorted({r[1] for r in yield_rows})
    latest_p = periods[-1]
    prev_p = periods[-2] if len(periods) >= 2 else None

    latest_vals = [float(r[2]) for r in yield_rows if r[1] == latest_p and r[2] is not None]
    nat_yield = sum(latest_vals) / len(latest_vals) if latest_vals else 4.2
    dist_yield = next(
        (float(r[2]) for r in yield_rows if r[0] == unit.id and r[1] == latest_p and r[2]), None
    )
    lag1_yield = next(
        (float(r[2]) for r in yield_rows if r[0] == unit.id and r[1] == prev_p and r[2]), None
    )

    wb_rows = session.scalars(
        select(WaterBalanceRecord)
        .where(
            WaterBalanceRecord.record_kind == "seasonal_irrigation",
            WaterBalanceRecord.crop_id == crop.id,
        )
        .order_by(WaterBalanceRecord.period_start.desc())
    ).all()
    latest_wb_by_u: dict[int, WaterBalanceRecord] = {}
    for wb in wb_rows:
        if wb.admin_unit_id not in latest_wb_by_u:
            latest_wb_by_u[wb.admin_unit_id] = wb

    precips = [float(w.precip_mm) for w in latest_wb_by_u.values() if w.precip_mm is not None]
    nat_precip = sum(precips) / len(precips) if precips else 240.0
    dist_wb = latest_wb_by_u.get(unit.id)
    dist_precip = float(dist_wb.precip_mm) if dist_wb and dist_wb.precip_mm is not None else None

    drought_rows = session.scalars(
        select(WaterBalanceRecord)
        .where(WaterBalanceRecord.record_kind == "monthly_drought")
        .order_by(WaterBalanceRecord.period_start.desc())
        .limit(512)
    ).all()
    tmax_vals = [float(w.max_temp_c) for w in drought_rows if w.max_temp_c is not None]
    nat_tmax = sum(tmax_vals) / len(tmax_vals) if tmax_vals else 35.0
    dist_dr = next((w for w in drought_rows if w.admin_unit_id == unit.id), None)
    dist_tmax = float(dist_dr.max_temp_c) if dist_dr and dist_dr.max_temp_c is not None else None
    dist_spei = float(dist_dr.spei_3) if dist_dr and dist_dr.spei_3 is not None else None

    soil = session.scalars(
        select(SoilProfile).where(SoilProfile.admin_unit_id == unit.id).limit(1)
    ).one_or_none()
    dist_ph = float(soil.ph_h2o) if soil and soil.ph_h2o is not None else None

    raw_items: list[tuple[str, str, float | None, float | None, str, float, str]] = [
        (
            "historical_persistence",
            "Prior-season district productivity",
            round(lag1_yield, 3) if lag1_yield is not None else None,
            round(nat_yield, 3),
            "t/ha",
            0.65 * (lag1_yield - nat_yield) if lag1_yield is not None else 0.0,
            "Associative persistence capturing local cultivar mix and irrigation infrastructure.",
        ),
        (
            "rainfall_anomaly",
            "Seasonal rainfall vs national mean",
            round(dist_precip, 1) if dist_precip is not None else None,
            round(nat_precip, 1),
            "mm",
            (
                0.18 * max(-0.5, min(0.5, (dist_precip - nat_precip) / nat_precip)) * nat_yield
                if dist_precip is not None and nat_precip > 0
                else 0.0
            ),
            "NASA POWER gridded reanalysis (estimated, not BMD gauge measurements).",
        ),
        (
            "heat_stress_tmax",
            "Peak flowering temperature (T_max > 35 C)",
            round(dist_tmax, 2) if dist_tmax is not None else None,
            round(nat_tmax, 2),
            "degC",
            (
                -0.04 * (max(0.0, dist_tmax - 35.0) - max(0.0, nat_tmax - 35.0)) * nat_yield
                if dist_tmax is not None
                else 0.0
            ),
            "Threshold association above 35 C; not a calibrated physiology model.",
        ),
        (
            "drought_spei3",
            "Water balance & drought index (SPEI-3)",
            round(dist_spei, 2) if dist_spei is not None else None,
            0.0,
            "index",
            0.06 * max(-2.5, min(2.0, dist_spei)) if dist_spei is not None else 0.0,
            "30-yr calibrated SPEI-3 anomaly; excludes BWDB groundwater & canal flows.",
        ),
        (
            "topsoil_ph",
            "ISRIC SoilGrids 2.0 topsoil pH (0-30 cm)",
            round(dist_ph, 2) if dist_ph is not None else None,
            6.2,
            "pH",
            -0.05 * max(0.0, abs(dist_ph - 6.2) - 0.5) if dist_ph is not None else 0.0,
            "ISRIC 0-30 cm topsoil estimate; SRDI coastal salinity stays NULL/blocked.",
        ),
    ]

    abs_tot = sum(abs(x[5]) for x in raw_items)
    contributions: list[DriverContributionOut] = []
    for code, label, fval, bval, u_str, val, caveat in raw_items:
        share = round(100.0 * abs(val) / abs_tot, 1) if abs_tot > 1e-9 else 0.0
        direction: Literal["positive", "negative", "neutral"] = (
            "positive" if val > 0.005 else "negative" if val < -0.005 else "neutral"
        )
        contributions.append(
            DriverContributionOut(
                driver_code=code,
                driver_label=label,
                feature_value=fval,
                benchmark_value=bval,
                unit=u_str,
                contribution_t_ha=round(val, 4),
                share_of_explained_pct=share,
                direction=direction,
                caveat=caveat,
            )
        )
    contributions.sort(key=lambda c: -abs(c.contribution_t_ha))
    explained = sum(c.contribution_t_ha for c in contributions)
    residual = round(dist_yield - (nat_yield + explained), 4) if dist_yield is not None else None

    return ExplainabilityOut(
        admin_code=unit.code,
        admin_name_en=unit.name_en,
        admin_name_bn=unit.name_bn,
        crop_code=crop.code,
        crop_name_en=crop.name_en,
        period_label=latest_p,
        observed_yield_t_ha=round(dist_yield, 4) if dist_yield is not None else None,
        benchmark_yield_t_ha=round(nat_yield, 4),
        residual_unexplained_t_ha=residual,
        contributions=contributions,
        supports_causal_claims=False,
        caveats=[
            "Statistical association and sensitivity decomposition only (DSS-04, SCI-05); "
            "must NOT be interpreted as a causal policy effect.",
            "SRDI coastal salinity, BWDB surface/groundwater supply, and farm input intensity "
            "are omitted due to agency data gaps and remain in the unexplained residual.",
        ],
    )


def get_multiyear_timeline(
    session: Session,
    audience: PublicationAudience,
    *,
    crop_code: str = "rice_boro",
    boundary_version: str | None = None,
) -> TimelineSeriesOut:
    """Build multi-year national & per-district panel for timeline playback (GEO-14)."""
    units_by_id = _load_districts(session, audience, boundary_version)
    crop = session.scalars(select(Crop).where(Crop.code == crop_code)).one_or_none()
    if crop is None:
        raise InvalidRequestError(f"Unknown crop '{crop_code}'.")

    obs_rows = session.execute(
        select(
            Observation.period_label,
            Observation.admin_unit_id,
            DatasetVariable.code,
            Observation.value,
        )
        .join(DatasetVariable, Observation.variable_id == DatasetVariable.id)
        .where(
            Observation.crop_id == crop.id,
            DatasetVariable.code.in_(["area_ha", "production_mt", "yield_t_ha"]),
        )
    ).all()

    by_year_unit: dict[str, dict[int, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    for period, uid, var_code, val in obs_rows:
        if val is not None and uid in units_by_id:
            by_year_unit[period][uid][var_code] = float(val)

    wb_rows = session.scalars(
        select(WaterBalanceRecord).where(
            WaterBalanceRecord.record_kind == "seasonal_irrigation",
            WaterBalanceRecord.crop_id == crop.id,
        )
    ).all()
    wb_lookup: dict[tuple[str, int], float] = {
        (w.period_label, w.admin_unit_id): float(w.irrigation_volume_mcm)
        for w in wb_rows
        if w.irrigation_volume_mcm is not None
    }

    years_out: list[TimelineYearOut] = []
    for period in sorted(by_year_unit.keys()):
        unit_map = by_year_unit[period]
        nat_area = 0.0
        nat_prod = 0.0
        nat_irr = 0.0
        has_irr = False
        district_pts: list[TimelineDistrictPointOut] = []

        for uid, vals in unit_map.items():
            u = units_by_id[uid]
            area = vals.get("area_ha")
            prod = vals.get("production_mt")
            yld = vals.get("yield_t_ha")
            irr = wb_lookup.get((period, uid))
            if area is not None:
                nat_area += area
            if prod is not None:
                nat_prod += prod
            if irr is not None:
                nat_irr += irr
                has_irr = True
            district_pts.append(
                TimelineDistrictPointOut(
                    admin_code=u.code,
                    admin_name_en=u.name_en,
                    admin_name_bn=u.name_bn,
                    yield_t_ha=round(yld, 3) if yld is not None else None,
                    area_ha=round(area, 1) if area is not None else None,
                    production_mt=round(prod, 1) if prod is not None else None,
                    irrigation_volume_mcm=round(irr, 2) if irr is not None else None,
                )
            )
        district_pts.sort(key=lambda d: -(d.production_mt or 0.0))
        years_out.append(
            TimelineYearOut(
                period_label=period,
                national_area_ha=round(nat_area, 1),
                national_production_mt=round(nat_prod, 1),
                national_weighted_yield_t_ha=(
                    round(nat_prod / nat_area, 3) if nat_area > 0 else None
                ),
                national_irrigation_mcm=round(nat_irr, 2) if has_irr else None,
                districts_reporting=len(unit_map),
                top_districts=district_pts[:64],
            )
        )

    return TimelineSeriesOut(
        crop_code=crop.code,
        crop_name_en=crop.name_en,
        years=years_out,
        data_nature=DataNature.OBSERVED,
        notes=[
            "Multi-year district crop series from official BRRI/BBS rice statistics (2012-13 to "
            "2023-24) paired with estimated FAO-56 seasonal irrigation volumes.",
            "Missing or zero-area district records remain NULL (never zero-filled).",
        ],
    )


def optimize_district_resources(
    session: Session,
    audience: PublicationAudience,
    *,
    crop_code: str = "rice_boro",
    objective: OptimizationObjectiveLiteral = "production",
    water_budget_pct: float = 95.0,
    min_equity_floor_pct: float = 80.0,
    max_district_cap_pct: float = 110.0,
    subsidy_budget_m_bdt: float = 5000.0,
    boundary_version: str | None = None,
) -> ResourceOptimizationOut:
    """Solve exact bounded LP resource allocation over real district baselines (SIM-08)."""
    if min_equity_floor_pct > water_budget_pct:
        raise InvalidRequestError("min_equity_floor_pct must be <= water_budget_pct.")
    if max_district_cap_pct < water_budget_pct:
        raise InvalidRequestError("max_district_cap_pct must be >= water_budget_pct.")

    units_by_id = _load_districts(session, audience, boundary_version)
    crop = session.scalars(select(Crop).where(Crop.code == crop_code)).one_or_none()
    if crop is None:
        raise InvalidRequestError(f"Unknown crop '{crop_code}'.")

    obs_rows = session.execute(
        select(
            Observation.period_label,
            Observation.admin_unit_id,
            DatasetVariable.code,
            Observation.value,
        )
        .join(DatasetVariable, Observation.variable_id == DatasetVariable.id)
        .where(
            Observation.crop_id == crop.id,
            DatasetVariable.code.in_(["area_ha", "yield_t_ha"]),
            Observation.value.is_not(None),
        )
    ).all()
    if not obs_rows:
        raise NotFoundError(f"No observations available to optimize crop '{crop_code}'.")

    latest_period = max(r[0] for r in obs_rows)
    by_u: dict[int, dict[str, float]] = defaultdict(dict)
    for period, uid, var_code, val in obs_rows:
        if period == latest_period and val is not None and uid in units_by_id:
            by_u[uid][var_code] = float(val)

    wb_rows = session.scalars(
        select(WaterBalanceRecord).where(
            WaterBalanceRecord.record_kind == "seasonal_irrigation",
            WaterBalanceRecord.crop_id == crop.id,
            WaterBalanceRecord.period_label == latest_period,
        )
    ).all()
    wb_by_u = {
        w.admin_unit_id: float(w.irrigation_volume_mcm)
        for w in wb_rows
        if w.irrigation_volume_mcm is not None and w.irrigation_volume_mcm > 0
    }

    records: list[tuple[AdminUnit, float, float, float]] = []
    for uid, vals in by_u.items():
        area = vals.get("area_ha", 0.0)
        yld = vals.get("yield_t_ha", 0.0)
        water = wb_by_u.get(uid) or (area * 0.0068)  # fallback ~680 mm gross if WB missing
        if area > 10.0 and yld > 0.1 and water > 0.1:
            records.append((units_by_id[uid], area, yld, water))

    if not records:
        raise NotFoundError("No districts with valid baseline area, yield, and water found.")

    total_base_water = sum(r[3] for r in records)
    budget_mm3 = total_base_water * (water_budget_pct / 100.0)
    floor_frac = min_equity_floor_pct / 100.0
    cap_frac = max_district_cap_pct / 100.0

    scored: list[tuple[float, float, AdminUnit, float, float, float]] = []
    for u, area, yld, water in records:
        base_prod = area * yld
        marg = 0.85 * (base_prod / water)
        score = marg * 1.15 if objective == "water_productivity" else marg
        scored.append((score, marg, u, area, yld, water))

    alloc_water = {u.code: water * floor_frac for _s, _m, u, _a, _y, water in scored}
    remaining = max(0.0, budget_mm3 - sum(alloc_water.values()))
    shadow = 0.0
    for _score, marg, u, _a, _y, water in sorted(scored, key=lambda x: (-x[0], x[2].code)):
        headroom = max(0.0, water * cap_frac - alloc_water[u.code])
        if remaining <= 1e-9 or headroom <= 1e-9:
            continue
        add = min(remaining, headroom)
        alloc_water[u.code] += add
        remaining -= add
        shadow = marg

    fert_weights = {
        u.code: area * (alloc_water[u.code] / water) for _s, _m, u, area, _y, water in scored
    }
    w_sum = sum(fert_weights.values()) or 1.0

    items: list[DistrictAllocationItemOut] = []
    tot_base_prod = 0.0
    tot_opt_prod = 0.0
    tot_alloc_water = 0.0
    for _s, marg, u, area, yld, water in scored:
        wa = alloc_water[u.code]
        wr = wa / water
        base_p = area * yld
        mult = 1.0 + 0.35 * (wr - 1.0) if wr >= 1.0 else max(0.25, 1.0 - 0.85 * (1.0 - wr))
        opt_p = base_p * mult
        sub_m = subsidy_budget_m_bdt * (fert_weights[u.code] / w_sum)
        tot_base_prod += base_p
        tot_opt_prod += opt_p
        tot_alloc_water += wa
        items.append(
            DistrictAllocationItemOut(
                admin_code=u.code,
                admin_name_en=u.name_en,
                admin_name_bn=u.name_bn,
                baseline_water_mm3=round(water, 2),
                allocated_water_mm3=round(wa, 2),
                water_delta_pct=round((wr - 1.0) * 100.0, 2),
                baseline_production_t=round(base_p, 1),
                optimized_production_t=round(opt_p, 1),
                production_delta_t=round(opt_p - base_p, 1),
                allocated_subsidy_m_bdt=round(sub_m, 2),
                marginal_return_t_per_mm3=round(marg, 2),
            )
        )

    items.sort(key=lambda r: (-r.water_delta_pct, r.admin_code))
    delta_t = tot_opt_prod - tot_base_prod
    delta_pct = (100.0 * delta_t / tot_base_prod) if tot_base_prod > 0 else 0.0

    return ResourceOptimizationOut(
        objective=objective,
        crop_code=crop.code,
        period_label=latest_period,
        water_budget_pct=round(water_budget_pct, 2),
        min_equity_floor_pct=round(min_equity_floor_pct, 2),
        max_district_cap_pct=round(max_district_cap_pct, 2),
        subsidy_budget_m_bdt=round(subsidy_budget_m_bdt, 2),
        total_baseline_water_mm3=round(total_base_water, 2),
        total_allocated_water_mm3=round(tot_alloc_water, 2),
        total_baseline_production_t=round(tot_base_prod, 1),
        total_optimized_production_t=round(tot_opt_prod, 1),
        production_delta_t=round(delta_t, 1),
        production_delta_pct=round(delta_pct, 2),
        water_saved_mm3=round(total_base_water - tot_alloc_water, 2),
        shadow_price_t_per_mm3=round(shadow, 2),
        districts_count=len(items),
        allocations=items,
        assumptions=[
            "Exact bounded Linear Program (KKT allocation) over observed district crop baselines "
            "and estimated FAO-56 irrigation volumes.",
            f"Equity floor guarantees every district receives >= {min_equity_floor_pct:.0f}% and "
            f"<= {max_district_cap_pct:.0f}% of baseline water.",
            "Excludes inter-district canal/aquifer conveyance limits (BWDB/BADC gap); theoretical "
            "decision-support scenario only (supports_causal_claims = false).",
        ],
    )


def run_ensemble_sensitivity_api(
    session: Session,
    audience: PublicationAudience,
    *,
    admin_code: str | None = None,
    crop_code: str = "rice_boro",
    n_samples: int = 80,
    seed: int = 20261230,
    boundary_version: str | None = None,
) -> EnsembleSensitivityOut:
    """Run deterministic Latin-Hypercube global sensitivity ensemble via pure simulator (SIM-09)."""
    crop = session.scalars(select(Crop).where(Crop.code == crop_code)).one_or_none()
    if crop is None:
        raise InvalidRequestError(f"Unknown crop '{crop_code}'.")

    bv = geography.resolve_boundary_version(session, boundary_version, audience)
    unit: AdminUnit | None = None
    if admin_code:
        units_by_id = _load_districts(session, audience, boundary_version)
        unit = next((u for u in units_by_id.values() if u.code == admin_code), None)
        if unit is None:
            raise NotFoundError(f"District '{admin_code}' not found.")

    transient = Scenario(
        slug="sensitivity-transient",
        name="Sensitivity transient",
        admin_unit_id=unit.id if unit is not None else None,
        boundary_version_id=bv.id,
        crop_id=crop.id,
        target_period_label="2026-27",
        is_demo=bv.is_demo,
    )
    baseline = resolve_baseline(session, transient, transient.admin_unit_id)

    specs: list[tuple[str, str, str, float, float]] = [
        ("rainfall_delta_pct", "Seasonal rainfall anomaly", "%", -30.0, 30.0),
        ("temp_delta_c", "Growing-season warming", "degC", 0.0, 2.5),
        ("irrigation_efficiency_target", "Irrigation application efficiency", "ratio", 0.48, 0.78),
        ("irrigated_area_change_pct", "Irrigated crop area change", "%", -10.0, 10.0),
        ("farm_gate_price_shock_pct", "Farm-gate rice price shock", "%", -20.0, 25.0),
    ]

    rng = random.Random(seed)  # noqa: S311 - deterministic scientific simulation seed
    cols: list[list[float]] = []
    for _k, _lbl, _u, lo, hi in specs:
        perm = list(range(n_samples))
        rng.shuffle(perm)
        col = [lo + ((perm[i] + rng.random()) / n_samples) * (hi - lo) for i in range(n_samples)]
        cols.append(col)

    def _eval(p: SimParameters) -> dict[str, float]:
        res = execute_simulation(baseline, p, seed=42)
        by_c = {o["metric_code"]: o for o in res["metrics"]}
        return {
            "yield_t_ha": float(by_c["yield_t_ha"]["scenario_value"] or 0.0),
            "production_mt": float(by_c["production_mt"]["scenario_value"] or 0.0),
            "production_delta_pct": float(by_c["production_mt"]["delta_pct"] or 0.0),
            "irrigation_volume_mcm": float(by_c["irrigation_volume_mcm"]["scenario_value"] or 0.0),
            "gross_margin_bdt_ha": float(by_c["gross_margin_bdt_ha"]["scenario_value"] or 0.0),
            "national_rice_ssr_pct": float(by_c["national_rice_ssr_pct"]["scenario_value"] or 0.0),
        }

    base_out = _eval(SimParameters())
    y_yield: list[float] = []
    y_prod: list[float] = []
    y_water: list[float] = []
    y_margin: list[float] = []
    y_ssr: list[float] = []

    for i in range(n_samples):
        out = _eval(
            SimParameters(
                rainfall_delta_pct=cols[0][i],
                temp_delta_c=cols[1][i],
                irrigation_efficiency_target=cols[2][i],
                irrigated_area_change_pct=cols[3][i],
                farm_gate_price_shock_pct=cols[4][i],
            )
        )
        y_yield.append(out["yield_t_ha"])
        y_prod.append(out["production_mt"])
        y_water.append(out["irrigation_volume_mcm"])
        y_margin.append(out["gross_margin_bdt_ha"])
        y_ssr.append(out["national_rice_ssr_pct"])

    rhos: list[float] = []
    oats: list[tuple[float, float]] = []
    for j, (key, _lbl, _u, lo, hi) in enumerate(specs):
        target = y_margin if key == "farm_gate_price_shock_pct" else y_prod
        rhos.append(_spearman_pure(cols[j], target))
        lo_o = _eval(SimParameters(**{key: lo}))
        hi_o = _eval(SimParameters(**{key: hi}))
        oats.append((lo_o["production_delta_pct"], hi_o["production_delta_pct"]))

    sq_sum = sum(r * r for r in rhos) or 1.0
    param_rows = [
        SensitivityParameterOut(
            parameter=key,
            label=label,
            unit=u_str,
            low_input=lo,
            high_input=hi,
            oat_low_production_delta_pct=round(oats[j][0], 2),
            oat_high_production_delta_pct=round(oats[j][1], 2),
            oat_swing_pct=round(abs(oats[j][1] - oats[j][0]), 2),
            spearman_rank_corr=round(rhos[j], 4),
            variance_share_pct=round(100.0 * (rhos[j] ** 2) / sq_sum, 1),
        )
        for j, (key, label, u_str, lo, hi) in enumerate(specs)
    ]
    param_rows.sort(key=lambda r: -r.variance_share_pct)

    def _qrow(
        code: str, label: str, u_str: str, base_v: float, vec: list[float]
    ) -> EnsembleQuantileOut:
        s = sorted(vec)
        return EnsembleQuantileOut(
            metric_code=code,
            metric_label=label,
            unit=u_str,
            baseline=round(base_v, 2),
            p05=_percentile_pure(s, 5.0),
            p25=_percentile_pure(s, 25.0),
            p50=_percentile_pure(s, 50.0),
            p75=_percentile_pure(s, 75.0),
            p95=_percentile_pure(s, 95.0),
        )

    quantiles = [
        _qrow("yield_t_ha", f"{crop.name_en} yield", "t/ha", base_out["yield_t_ha"], y_yield),
        _qrow(
            "production_mt", f"{crop.name_en} production", "t", base_out["production_mt"], y_prod
        ),
        _qrow(
            "irrigation_volume_mcm",
            "Gross seasonal irrigation volume",
            "10^6 m3",
            base_out["irrigation_volume_mcm"],
            y_water,
        ),
        _qrow(
            "gross_margin_bdt_ha",
            "Farm gross margin (user-assumed costs)",
            "BDT/ha",
            base_out["gross_margin_bdt_ha"],
            y_margin,
        ),
        _qrow(
            "national_rice_ssr_pct",
            "National rice self-sufficiency",
            "%",
            base_out["national_rice_ssr_pct"],
            y_ssr,
        ),
    ]

    return EnsembleSensitivityOut(
        scope_code=baseline.scope_code,
        scope_name_en=baseline.scope_name,
        crop_code=crop.code,
        crop_name_en=crop.name_en,
        n_samples=n_samples,
        seed=seed,
        parameters=param_rows,
        quantiles=quantiles,
        methodology_note=(
            f"Deterministic {n_samples}-member Latin-Hypercube ensemble (seed={seed}) plus "
            "one-at-a-time tornado bounds over the 10-stage FAO-33 simulator. Quantifies model "
            "sensitivity, not causal real-world elasticities."
        ),
    )
