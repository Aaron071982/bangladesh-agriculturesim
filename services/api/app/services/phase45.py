"""Read-only query services for Phase 4 (Economics) and Phase 5 (Water, Flood, Soil).

Performance invariant: NEVER load `AdminUnit.geom` or `AdminUnit.label_point` on tabular queries;
always select explicit scalar columns (`AdminUnit.code`, `AdminUnit.name_en`, `AdminUnit.name_bn`).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import (
    AdminUnit,
    Crop,
    Dataset,
    HazardExposureRecord,
    MarketPrice,
    SoilProfile,
    WaterBalanceRecord,
)
from app.domain import HazardType, PriceStage, PublicationAudience
from app.schemas.phase45 import (
    CommoditySnapshotOut,
    EconomicsSummaryOut,
    HazardExposureOut,
    MarketPriceOut,
    PilotWaterSnapshotOut,
    PriceForecastSuiteOut,
    SoilProfileOut,
    WaterBalanceOut,
    WaterSummaryOut,
)
from app.services import geography

PILOT_REGIMES: dict[str, str] = {
    "BD5064": "Barind drought-prone",
    "BD6090": "Haor flash-flood",
    "BD4087": "Coastal salinity",
    "BD2003": "Chattogram Hill Tracts",
}

WFP_MISSING_DISTRICTS: list[str] = ["BD1078 (Patuakhali - absent in WFP VAM; kept NULL)"]


def economics_summary(
    db: Session,
    audience: PublicationAudience,
    *,
    boundary_version: str | None = None,
) -> EconomicsSummaryOut:
    """Summarize ingested WFP market prices & FAOSTAT national producer prices."""
    geography.resolve_boundary_version(db, boundary_version, audience)

    wfp_ds = db.scalars(select(Dataset).where(Dataset.slug == "wfp-food-prices-bgd")).one_or_none()
    fao_ds = db.scalars(
        select(Dataset).where(Dataset.slug == "faostat-producer-prices-bgd")
    ).one_or_none()

    wfp_latest: str | None = None
    wfp_districts = 0
    if wfp_ds is not None:
        wfp_latest = db.scalar(
            select(func.max(MarketPrice.period_label)).where(MarketPrice.dataset_id == wfp_ds.id)
        )
        wfp_districts = int(
            db.scalar(
                select(func.count(func.distinct(MarketPrice.admin_unit_id))).where(
                    MarketPrice.dataset_id == wfp_ds.id,
                    MarketPrice.admin_unit_id.is_not(None),
                )
            )
            or 0
        )

    fao_latest: str | None = None
    if fao_ds is not None:
        fao_latest = db.scalar(
            select(func.max(MarketPrice.period_label)).where(MarketPrice.dataset_id == fao_ds.id)
        )

    # National series rows (`admin_unit_id IS NULL`) for quick commodity snapshots.
    nat_rows = db.execute(
        select(
            MarketPrice.commodity_code,
            MarketPrice.commodity_name,
            MarketPrice.price_stage,
            MarketPrice.unit,
            MarketPrice.period_label,
            MarketPrice.period_start,
            MarketPrice.value,
            Dataset.slug.label("dataset_slug"),
        )
        .join(Dataset, Dataset.id == MarketPrice.dataset_id)
        .where(MarketPrice.admin_unit_id.is_(None))
        .order_by(
            MarketPrice.commodity_code,
            MarketPrice.price_stage,
            MarketPrice.period_start,
        )
    ).all()

    grouped: dict[tuple[str, PriceStage], list[Any]] = {}
    for r in nat_rows:
        grouped.setdefault((r.commodity_code, r.price_stage), []).append(r)

    snapshots: list[CommoditySnapshotOut] = []
    for (_code, _stage), series in sorted(grouped.items()):
        latest = series[-1]
        yoy_pct: float | None = None
        if latest.value is not None:
            target_prev_yr = latest.period_start.year - 1
            prev = next(
                (
                    s
                    for s in reversed(series[:-1])
                    if s.period_start.year == target_prev_yr
                    and s.period_start.month == latest.period_start.month
                    and s.value
                ),
                None,
            )
            if prev is not None and prev.value:
                yoy_pct = round(((latest.value - prev.value) / prev.value) * 100.0, 2)
        snapshots.append(
            CommoditySnapshotOut(
                commodity_code=latest.commodity_code,
                commodity_name=latest.commodity_name,
                price_stage=latest.price_stage,
                unit=latest.unit,
                latest_period=latest.period_label,
                latest_value=latest.value,
                yoy_change_pct=yoy_pct,
                observations_count=len(series),
                dataset_slug=latest.dataset_slug,
            )
        )

    return EconomicsSummaryOut(
        wfp_latest_period=wfp_latest,
        wfp_districts_reporting=wfp_districts,
        wfp_missing_districts=WFP_MISSING_DISTRICTS,
        faostat_latest_year=fao_latest,
        commodities=snapshots,
        data_gap_notices=[
            "WFP observations measure retail and wholesale market prices (BDT/kg), NOT farm-gate "
            "prices. Patuakhali (BD1078) has no WFP market coverage and stays NULL.",
            "ECON-02 (district input costs: seed, fertilizer, diesel, labour) and FIN-01 (MoF "
            "iBAS++ agricultural budget/subsidy disbursements) have no open machine-readable API; "
            "interactive Gross Margin and Investment NPV calculators require transparent "
            "user-entered assumptions.",
        ],
        wfp_citation=wfp_ds.citation if wfp_ds else None,
        faostat_citation=fao_ds.citation if fao_ds else None,
    )


def list_market_prices(
    db: Session,
    audience: PublicationAudience,
    *,
    commodity_code: str | None = None,
    price_stage: PriceStage | None = None,
    admin_code: str | None = None,
    national_only: bool = False,
    start_year: int | None = None,
    end_year: int | None = None,
    boundary_version: str | None = None,
    limit: int = 500,
    offset: int = 0,
) -> tuple[list[MarketPriceOut], int]:
    """List WFP market prices or FAOSTAT national producer prices (scalar-only SQL)."""
    bv = geography.resolve_boundary_version(db, boundary_version, audience)

    base = (
        select(
            AdminUnit.code.label("admin_code"),
            AdminUnit.name_en.label("admin_name_en"),
            AdminUnit.name_bn.label("admin_name_bn"),
            MarketPrice.commodity_code,
            MarketPrice.commodity_name,
            MarketPrice.price_stage,
            MarketPrice.unit,
            MarketPrice.currency,
            MarketPrice.period_label,
            MarketPrice.period_start,
            MarketPrice.period_end,
            MarketPrice.value,
            MarketPrice.market_count,
            MarketPrice.data_nature,
            MarketPrice.quality_flag,
            MarketPrice.is_demo,
            Dataset.slug.label("dataset_slug"),
            Dataset.citation.label("citation"),
        )
        .join(Dataset, Dataset.id == MarketPrice.dataset_id)
        .outerjoin(AdminUnit, AdminUnit.id == MarketPrice.admin_unit_id)
    )
    count_q = (
        select(func.count(MarketPrice.id))
        .select_from(MarketPrice)
        .outerjoin(AdminUnit, AdminUnit.id == MarketPrice.admin_unit_id)
    )

    filters: list[Any] = []
    if commodity_code:
        filters.append(MarketPrice.commodity_code == commodity_code)
    if price_stage:
        filters.append(MarketPrice.price_stage == price_stage)
    if national_only:
        filters.append(MarketPrice.admin_unit_id.is_(None))
    elif admin_code:
        filters.append(AdminUnit.code == admin_code)
        filters.append(AdminUnit.boundary_version_id == bv.id)
    if start_year is not None:
        filters.append(MarketPrice.period_start >= date(start_year, 1, 1))
    if end_year is not None:
        filters.append(MarketPrice.period_start <= date(end_year, 12, 31))

    if filters:
        base = base.where(*filters)
        count_q = count_q.where(*filters)

    total = int(db.scalar(count_q) or 0)
    rows = db.execute(
        base.order_by(MarketPrice.period_start, MarketPrice.commodity_code, AdminUnit.code)
        .limit(limit)
        .offset(offset)
    ).all()

    items = [
        MarketPriceOut(
            admin_code=r.admin_code,
            admin_name_en=r.admin_name_en,
            admin_name_bn=r.admin_name_bn,
            commodity_code=r.commodity_code,
            commodity_name=r.commodity_name,
            price_stage=r.price_stage,
            unit=r.unit,
            currency=r.currency,
            period_label=r.period_label,
            period_start=r.period_start,
            period_end=r.period_end,
            value=r.value,
            market_count=r.market_count,
            data_nature=r.data_nature,
            quality_flag=r.quality_flag,
            dataset_slug=r.dataset_slug,
            citation=r.citation,
            is_demo=r.is_demo,
        )
        for r in rows
    ]
    return items, total


def get_price_forecasts(artifact_path: Path | None = None) -> PriceForecastSuiteOut:
    """Load the validated MKT-03 coarse rice retail price forecast artifact."""
    path = artifact_path or (
        get_settings().resolved_data_root()
        / "processed"
        / "economics"
        / "rice_price_forecasts_v1.json"
    )
    if not path.is_file():
        return PriceForecastSuiteOut(
            generated_at=None,
            commodity_code="rice_coarse",
            commodity_name="Rice (coarse)",
            price_stage="retail",
            unit="BDT/kg",
            series_metadata={"note": "Forecast artifact not yet generated on this host."},
            history=[],
            models=[],
        )
    payload = json.loads(path.read_text(encoding="utf-8"))
    return PriceForecastSuiteOut.model_validate(payload)


def water_summary(
    db: Session,
    audience: PublicationAudience,
    *,
    boundary_version: str | None = None,
) -> WaterSummaryOut:
    """Summarize FAO-56 irrigation demand, 30-yr SPI/SPEI drought, flood exposure, and soil."""
    bv = geography.resolve_boundary_version(db, boundary_version, audience)

    water_ds = db.scalars(
        select(Dataset).where(Dataset.slug == "fao56-nasa-water-balance-1996-2025")
    ).one_or_none()
    flood_ds = db.scalars(
        select(Dataset).where(Dataset.slug == "fao-eve-flood-exposure-bgd")
    ).one_or_none()
    soil_ds = db.scalars(
        select(Dataset).where(Dataset.slug == "isric-soilgrids-v2-bgd")
    ).one_or_none()

    boro_id = db.scalar(select(Crop.id).where(Crop.code == "rice_boro"))

    # Find latest crop year that actually has irrigation_volume_mcm populated (BRRI area available).
    latest_cy = db.scalar(
        select(func.max(WaterBalanceRecord.period_label)).where(
            WaterBalanceRecord.record_kind == "seasonal_irrigation",
            WaterBalanceRecord.crop_id == boro_id,
            WaterBalanceRecord.irrigation_volume_mcm.is_not(None),
        )
    )
    if latest_cy is None:
        latest_cy = db.scalar(
            select(func.max(WaterBalanceRecord.period_label)).where(
                WaterBalanceRecord.record_kind == "seasonal_irrigation"
            )
        )

    latest_drought = db.scalar(
        select(func.max(WaterBalanceRecord.period_label)).where(
            WaterBalanceRecord.record_kind == "monthly_drought"
        )
    )

    nat_mcm: float | None = None
    mean_mm: float | None = None
    if latest_cy is not None and boro_id is not None:
        agg = db.execute(
            select(
                func.sum(WaterBalanceRecord.irrigation_volume_mcm),
                func.avg(WaterBalanceRecord.gross_irrigation_mm),
            ).where(
                WaterBalanceRecord.record_kind == "seasonal_irrigation",
                WaterBalanceRecord.crop_id == boro_id,
                WaterBalanceRecord.period_label == latest_cy,
            )
        ).one()
        nat_mcm = round(float(agg[0]), 2) if agg[0] is not None else None
        mean_mm = round(float(agg[1]), 1) if agg[1] is not None else None

    wb_districts = int(
        db.scalar(select(func.count(func.distinct(WaterBalanceRecord.admin_unit_id)))) or 0
    )
    flood_districts = int(
        db.scalar(select(func.count(func.distinct(HazardExposureRecord.admin_unit_id)))) or 0
    )
    soil_districts = int(
        db.scalar(select(func.count(func.distinct(SoilProfile.admin_unit_id)))) or 0
    )

    pilot_units = db.execute(
        select(AdminUnit.id, AdminUnit.code, AdminUnit.name_en, AdminUnit.name_bn).where(
            AdminUnit.boundary_version_id == bv.id,
            AdminUnit.code.in_(list(PILOT_REGIMES.keys())),
        )
    ).all()

    pilot_out: list[PilotWaterSnapshotOut] = []
    for u in sorted(pilot_units, key=lambda x: x.code):
        boro_row = (
            db.execute(
                select(
                    WaterBalanceRecord.etc_mm,
                    WaterBalanceRecord.effective_precip_mm,
                    WaterBalanceRecord.gross_irrigation_mm,
                    WaterBalanceRecord.irrigation_volume_mcm,
                ).where(
                    WaterBalanceRecord.admin_unit_id == u.id,
                    WaterBalanceRecord.record_kind == "seasonal_irrigation",
                    WaterBalanceRecord.crop_id == boro_id,
                    WaterBalanceRecord.period_label == latest_cy,
                )
            ).one_or_none()
            if latest_cy and boro_id
            else None
        )
        drought_row = (
            db.execute(
                select(WaterBalanceRecord.spi_3, WaterBalanceRecord.spei_3).where(
                    WaterBalanceRecord.admin_unit_id == u.id,
                    WaterBalanceRecord.record_kind == "monthly_drought",
                    WaterBalanceRecord.period_label == latest_drought,
                )
            ).one_or_none()
            if latest_drought
            else None
        )
        peak_flood = db.scalar(
            select(func.max(HazardExposureRecord.exposed_cropland_ha)).where(
                HazardExposureRecord.admin_unit_id == u.id,
                HazardExposureRecord.hazard_type == HazardType.FLOOD_EXPOSURE,
            )
        )
        soil_row = db.execute(
            select(
                SoilProfile.ph_h2o,
                SoilProfile.suitability_boro,
                SoilProfile.salinity_status,
            ).where(SoilProfile.admin_unit_id == u.id)
        ).one_or_none()

        pilot_out.append(
            PilotWaterSnapshotOut(
                admin_code=u.code,
                admin_name_en=u.name_en,
                admin_name_bn=u.name_bn,
                agro_regime=PILOT_REGIMES[u.code],
                latest_crop_year=latest_cy or "",
                boro_etc_mm=boro_row.etc_mm if boro_row else None,
                boro_effective_precip_mm=boro_row.effective_precip_mm if boro_row else None,
                boro_gross_irrigation_mm=boro_row.gross_irrigation_mm if boro_row else None,
                boro_irrigation_volume_mcm=boro_row.irrigation_volume_mcm if boro_row else None,
                latest_spi_3=drought_row.spi_3 if drought_row else None,
                latest_spei_3=drought_row.spei_3 if drought_row else None,
                latest_drought_period=latest_drought,
                peak_flood_cropland_ha=round(float(peak_flood), 1)
                if peak_flood is not None
                else None,
                soil_ph=soil_row.ph_h2o if soil_row else None,
                suitability_boro=soil_row.suitability_boro if soil_row else None,
                salinity_status=soil_row.salinity_status if soil_row else None,
            )
        )

    return WaterSummaryOut(
        latest_crop_year=latest_cy,
        latest_drought_period=latest_drought,
        national_boro_gross_irrigation_mcm=nat_mcm,
        mean_boro_gross_irrigation_mm=mean_mm,
        irrigation_efficiency=0.60,
        districts_with_water_balance=wb_districts,
        districts_with_flood_exposure=flood_districts,
        districts_with_soil_profiles=soil_districts,
        pilot_districts=pilot_out,
        data_gap_notices=[
            "WATER-04 (BWDB river-gauge water levels & discharge) and WATER-05 (BADC/BWDB "
            "groundwater piezometer & abstraction tables) remain BLOCKED pending agency data "
            "agreements.",
            "ENV-02 (FAO EVE) reports satellite-observed flood extent/cropland exposure, NOT "
            "hydraulic flood depth or river stage.",
            "ENV-05 (coastal soil salinity ECe) remains NULL/BLOCKED pending custodian SRDI data; "
            "ISRIC SoilGrids 2.0 topsoil suitability excludes salinity.",
            "WATER-03 seasonal gross irrigation volume uses documented conveyance/application "
            "efficiency eta=0.60 and BRRI/BBS harvested area (BADC minor-irrigation survey gap).",
        ],
        water_citation=water_ds.citation if water_ds else None,
        flood_citation=flood_ds.citation if flood_ds else None,
        soil_citation=soil_ds.citation if soil_ds else None,
    )


def list_water_balance(
    db: Session,
    audience: PublicationAudience,
    *,
    record_kind: str,
    admin_code: str | None = None,
    crop_code: str | None = None,
    period_label: str | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    boundary_version: str | None = None,
    limit: int = 500,
    offset: int = 0,
) -> tuple[list[WaterBalanceOut], int]:
    """List seasonal FAO-56 irrigation demand or monthly 30-yr SPI/SPEI drought records."""
    bv = geography.resolve_boundary_version(db, boundary_version, audience)

    base = (
        select(
            AdminUnit.code.label("admin_code"),
            AdminUnit.name_en.label("admin_name_en"),
            AdminUnit.name_bn.label("admin_name_bn"),
            Crop.code.label("crop_code"),
            Crop.name_en.label("crop_name_en"),
            WaterBalanceRecord.record_kind,
            WaterBalanceRecord.period_label,
            WaterBalanceRecord.period_start,
            WaterBalanceRecord.period_end,
            WaterBalanceRecord.et0_mm,
            WaterBalanceRecord.etc_mm,
            WaterBalanceRecord.precip_mm,
            WaterBalanceRecord.effective_precip_mm,
            WaterBalanceRecord.net_irrigation_mm,
            WaterBalanceRecord.gross_irrigation_mm,
            WaterBalanceRecord.irrigation_volume_mcm,
            WaterBalanceRecord.irrigation_efficiency,
            WaterBalanceRecord.spi_3,
            WaterBalanceRecord.spei_3,
            WaterBalanceRecord.heat_stress_months,
            WaterBalanceRecord.max_temp_c,
            WaterBalanceRecord.data_nature,
            WaterBalanceRecord.method_note,
            Dataset.slug.label("dataset_slug"),
            Dataset.citation.label("citation"),
        )
        .join(AdminUnit, AdminUnit.id == WaterBalanceRecord.admin_unit_id)
        .join(Dataset, Dataset.id == WaterBalanceRecord.dataset_id)
        .outerjoin(Crop, Crop.id == WaterBalanceRecord.crop_id)
        .where(
            AdminUnit.boundary_version_id == bv.id,
            WaterBalanceRecord.record_kind == record_kind,
        )
    )
    count_q = (
        select(func.count(WaterBalanceRecord.id))
        .select_from(WaterBalanceRecord)
        .join(AdminUnit, AdminUnit.id == WaterBalanceRecord.admin_unit_id)
        .outerjoin(Crop, Crop.id == WaterBalanceRecord.crop_id)
        .where(
            AdminUnit.boundary_version_id == bv.id,
            WaterBalanceRecord.record_kind == record_kind,
        )
    )

    filters: list[Any] = []
    if admin_code:
        filters.append(AdminUnit.code == admin_code)
    if crop_code:
        filters.append(Crop.code == crop_code)
    if period_label:
        filters.append(WaterBalanceRecord.period_label == period_label)
    if start_year is not None:
        filters.append(WaterBalanceRecord.period_start >= date(start_year, 1, 1))
    if end_year is not None:
        filters.append(WaterBalanceRecord.period_start <= date(end_year, 12, 31))

    if filters:
        base = base.where(*filters)
        count_q = count_q.where(*filters)

    total = int(db.scalar(count_q) or 0)
    rows = db.execute(
        base.order_by(AdminUnit.code, WaterBalanceRecord.period_start, Crop.code)
        .limit(limit)
        .offset(offset)
    ).all()

    return (
        [
            WaterBalanceOut(
                admin_code=r.admin_code,
                admin_name_en=r.admin_name_en,
                admin_name_bn=r.admin_name_bn,
                crop_code=r.crop_code,
                crop_name_en=r.crop_name_en,
                record_kind=r.record_kind,
                period_label=r.period_label,
                period_start=r.period_start,
                period_end=r.period_end,
                et0_mm=r.et0_mm,
                etc_mm=r.etc_mm,
                precip_mm=r.precip_mm,
                effective_precip_mm=r.effective_precip_mm,
                net_irrigation_mm=r.net_irrigation_mm,
                gross_irrigation_mm=r.gross_irrigation_mm,
                irrigation_volume_mcm=r.irrigation_volume_mcm,
                irrigation_efficiency=r.irrigation_efficiency,
                spi_3=r.spi_3,
                spei_3=r.spei_3,
                heat_stress_months=r.heat_stress_months,
                max_temp_c=r.max_temp_c,
                data_nature=r.data_nature,
                method_note=r.method_note,
                dataset_slug=r.dataset_slug,
                citation=r.citation,
            )
            for r in rows
        ],
        total,
    )


def list_hazard_exposures(
    db: Session,
    audience: PublicationAudience,
    *,
    admin_code: str | None = None,
    hazard_type: HazardType | None = None,
    boundary_version: str | None = None,
    limit: int = 500,
    offset: int = 0,
) -> tuple[list[HazardExposureOut], int]:
    """List FAO EVE satellite-observed flood exposure records (scalar-only SQL)."""
    bv = geography.resolve_boundary_version(db, boundary_version, audience)

    base = (
        select(
            AdminUnit.code.label("admin_code"),
            AdminUnit.name_en.label("admin_name_en"),
            AdminUnit.name_bn.label("admin_name_bn"),
            HazardExposureRecord.hazard_type,
            HazardExposureRecord.period_label,
            HazardExposureRecord.period_start,
            HazardExposureRecord.period_end,
            HazardExposureRecord.exposed_area_ha,
            HazardExposureRecord.exposed_cropland_ha,
            HazardExposureRecord.exposed_share_pct,
            HazardExposureRecord.severity_index,
            HazardExposureRecord.unit,
            HazardExposureRecord.data_nature,
            HazardExposureRecord.source_notes,
            Dataset.slug.label("dataset_slug"),
            Dataset.citation.label("citation"),
        )
        .join(AdminUnit, AdminUnit.id == HazardExposureRecord.admin_unit_id)
        .join(Dataset, Dataset.id == HazardExposureRecord.dataset_id)
        .where(AdminUnit.boundary_version_id == bv.id)
    )
    count_q = (
        select(func.count(HazardExposureRecord.id))
        .select_from(HazardExposureRecord)
        .join(AdminUnit, AdminUnit.id == HazardExposureRecord.admin_unit_id)
        .where(AdminUnit.boundary_version_id == bv.id)
    )

    filters: list[Any] = []
    if admin_code:
        filters.append(AdminUnit.code == admin_code)
    if hazard_type:
        filters.append(HazardExposureRecord.hazard_type == hazard_type)
    if filters:
        base = base.where(*filters)
        count_q = count_q.where(*filters)

    total = int(db.scalar(count_q) or 0)
    rows = db.execute(
        base.order_by(HazardExposureRecord.period_start, AdminUnit.code).limit(limit).offset(offset)
    ).all()

    return (
        [
            HazardExposureOut(
                admin_code=r.admin_code,
                admin_name_en=r.admin_name_en,
                admin_name_bn=r.admin_name_bn,
                hazard_type=r.hazard_type,
                period_label=r.period_label,
                period_start=r.period_start,
                period_end=r.period_end,
                exposed_area_ha=r.exposed_area_ha,
                exposed_cropland_ha=r.exposed_cropland_ha,
                exposed_share_pct=r.exposed_share_pct,
                severity_index=r.severity_index,
                unit=r.unit,
                data_nature=r.data_nature,
                source_notes=r.source_notes,
                dataset_slug=r.dataset_slug,
                citation=r.citation,
            )
            for r in rows
        ],
        total,
    )


def list_soil_profiles(
    db: Session,
    audience: PublicationAudience,
    *,
    admin_code: str | None = None,
    boundary_version: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[SoilProfileOut], int]:
    """List ISRIC SoilGrids 2.0 topsoil profiles & rice suitability (SRDI salinity NULL)."""
    bv = geography.resolve_boundary_version(db, boundary_version, audience)

    base = (
        select(
            AdminUnit.code.label("admin_code"),
            AdminUnit.name_en.label("admin_name_en"),
            AdminUnit.name_bn.label("admin_name_bn"),
            SoilProfile.depth_interval,
            SoilProfile.ph_h2o,
            SoilProfile.soc_g_kg,
            SoilProfile.clay_pct,
            SoilProfile.sand_pct,
            SoilProfile.silt_pct,
            SoilProfile.bulk_density_kg_dm3,
            SoilProfile.salinity_ec_ds_m,
            SoilProfile.salinity_status,
            SoilProfile.suitability_boro,
            SoilProfile.suitability_aman,
            SoilProfile.suitability_aus,
            SoilProfile.suitability_notes,
            SoilProfile.data_nature,
            Dataset.slug.label("dataset_slug"),
            Dataset.citation.label("citation"),
        )
        .join(AdminUnit, AdminUnit.id == SoilProfile.admin_unit_id)
        .join(Dataset, Dataset.id == SoilProfile.dataset_id)
        .where(AdminUnit.boundary_version_id == bv.id)
    )
    count_q = (
        select(func.count(SoilProfile.id))
        .select_from(SoilProfile)
        .join(AdminUnit, AdminUnit.id == SoilProfile.admin_unit_id)
        .where(AdminUnit.boundary_version_id == bv.id)
    )

    if admin_code:
        base = base.where(AdminUnit.code == admin_code)
        count_q = count_q.where(AdminUnit.code == admin_code)

    total = int(db.scalar(count_q) or 0)
    rows = db.execute(base.order_by(AdminUnit.code).limit(limit).offset(offset)).all()

    return (
        [
            SoilProfileOut(
                admin_code=r.admin_code,
                admin_name_en=r.admin_name_en,
                admin_name_bn=r.admin_name_bn,
                depth_interval=r.depth_interval,
                ph_h2o=r.ph_h2o,
                soc_g_kg=r.soc_g_kg,
                clay_pct=r.clay_pct,
                sand_pct=r.sand_pct,
                silt_pct=r.silt_pct,
                bulk_density_kg_dm3=r.bulk_density_kg_dm3,
                salinity_ec_ds_m=r.salinity_ec_ds_m,
                salinity_status=r.salinity_status,
                suitability_boro=r.suitability_boro,
                suitability_aman=r.suitability_aman,
                suitability_aus=r.suitability_aus,
                suitability_notes=r.suitability_notes,
                data_nature=r.data_nature,
                dataset_slug=r.dataset_slug,
                citation=r.citation,
            )
            for r in rows
        ],
        total,
    )
