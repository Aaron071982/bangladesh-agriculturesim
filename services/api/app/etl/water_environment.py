"""Phase 5 ETL: FAO-56 water/drought, FAO EVE flood exposure, and ISRIC SoilGrids 2.0 topsoil.

Scientific-integrity rules enforced in this pipeline:
- FAO-56 water balance & 30-yr SPI-3/SPEI-3 are tagged `DataNature.ESTIMATED` with documented
  irrigation efficiency (`0.60`) and NASA POWER 1996-2025 baseline provenance.
- FAO EVE flood exposure is tagged `DataNature.OBSERVED` and explicitly documented as satellite
  flood extent/exposure (NOT hydraulic flood depth or BWDB river gauge stage).
- ISRIC SoilGrids 2.0 topsoil (0-30 cm) keeps `salinity_ec_ds_m = NULL` and
  `salinity_status = "blocked_srdi_agreement"` pending custodian SRDI data; agro-climatic rice
  suitability notes explicitly flag that coastal salinity is excluded.
- Idempotent PostgreSQL upserts compatible with `bdtwin_ingest_user` (zero DELETEs).
"""

from __future__ import annotations

import csv
import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, defer

from app import __version__
from app.db.models import (
    AdminUnit,
    BoundaryVersion,
    Crop,
    Dataset,
    DatasetVariable,
    HazardExposureRecord,
    IngestionRun,
    SoilProfile,
    Source,
    WaterBalanceRecord,
)
from app.domain import (
    AccessClassification,
    AdminLevel,
    DataNature,
    HazardType,
    IngestionRunStatus,
    IngestionStatus,
    LicenseStatus,
    QualityStatus,
    SuitabilityClass,
    TemporalResolution,
    UsePermission,
    VariableValueType,
)
from app.etl.fsutil import AcquisitionError, sha256_file

WATER_DATASET_SLUG = "fao56-nasa-water-balance-1996-2025"
FAO_FLOOD_SOURCE_SLUG = "fao-eve"
FAO_FLOOD_DATASET_SLUG = "fao-eve-flood-exposure-bgd"
ISRIC_SOURCE_SLUG = "isric-soilgrids"
ISRIC_DATASET_SLUG = "isric-soilgrids-v2-bgd"

COASTAL_SALINITY_DISTRICTS: frozenset[str] = frozenset(
    {
        "BD4087",  # Satkhira
        "BD4047",  # Khulna
        "BD4001",  # Bagerhat
        "BD1004",  # Barguna
        "BD1009",  # Bhola
        "BD1078",  # Patuakhali
        "BD1079",  # Pirojpur
        "BD2022",  # Cox's Bazar
        "BD2015",  # Chattogram
        "BD2030",  # Feni
        "BD2051",  # Lakshmipur
        "BD2075",  # Noakhali
    }
)


def _upsert_source(session: Session, slug: str, **kwargs: Any) -> Source:
    row = session.scalars(select(Source).where(Source.slug == slug)).one_or_none()
    if row is None:
        row = Source(slug=slug, **kwargs)
        session.add(row)
        session.flush()
    else:
        for k, v in kwargs.items():
            setattr(row, k, v)
        session.flush()
    return row


def _upsert_dataset(session: Session, slug: str, source: Source, **kwargs: Any) -> Dataset:
    row = session.scalars(select(Dataset).where(Dataset.slug == slug)).one_or_none()
    if row is None:
        row = Dataset(slug=slug, source=source, **kwargs)
        session.add(row)
        session.flush()
    else:
        for k, v in kwargs.items():
            setattr(row, k, v)
        session.flush()
    return row


def _upsert_variable(
    session: Session, dataset: Dataset, code: str, **kwargs: Any
) -> DatasetVariable:
    row = session.scalars(
        select(DatasetVariable).where(
            DatasetVariable.dataset_id == dataset.id, DatasetVariable.code == code
        )
    ).one_or_none()
    if row is None:
        row = DatasetVariable(dataset=dataset, code=code, **kwargs)
        session.add(row)
        session.flush()
    else:
        for k, v in kwargs.items():
            setattr(row, k, v)
        session.flush()
    return row


def _depth_weighted_topsoil(payload: dict[str, Any]) -> dict[str, float | None]:
    """Extract 0-30 cm depth-weighted SoilGrids 2.0 topsoil properties in SI/agronomic units."""
    weights = {"0-5cm": 5.0, "5-15cm": 10.0, "15-30cm": 15.0}
    divisors = {
        "phh2o": 10.0,
        "soc": 10.0,
        "clay": 10.0,
        "sand": 10.0,
        "silt": 10.0,
        "bdod": 100.0,
    }
    out: dict[str, float | None] = {k: None for k in divisors}
    for layer in payload.get("properties", {}).get("layers", []):
        name = layer.get("name")
        if name not in divisors:
            continue
        num = 0.0
        den = 0.0
        for d in layer.get("depths", []):
            label = d.get("label")
            val = d.get("values", {}).get("mean")
            if label in weights and val is not None:
                w = weights[label]
                num += float(val) * w
                den += w
        if den > 0:
            out[name] = round((num / den) / divisors[name], 3)
    return out


def _classify_rice_suitability(
    *,
    admin_code: str,
    ph: float | None,
    soc: float | None,
    clay: float | None,
    bdod: float | None,
) -> tuple[SuitabilityClass, SuitabilityClass, SuitabilityClass, str]:
    """Transparent FAO EcoCrop-inspired topsoil suitability for Boro, Aman, and Aus rice."""
    if ph is None or clay is None:
        return (
            SuitabilityClass.INCOMPLETE_DATA,
            SuitabilityClass.INCOMPLETE_DATA,
            SuitabilityClass.INCOMPLETE_DATA,
            "SoilGrids 2.0 returned no valid topsoil land pixel near district centroid; "
            "salinity excluded pending SRDI agreement.",
        )

    score = 0
    if 5.5 <= ph <= 7.5:
        score += 2
    elif 4.8 <= ph <= 8.2:
        score += 1
    if clay >= 22.0:
        score += 2
    elif clay >= 12.0:
        score += 1
    if soc is not None and soc >= 10.0:
        score += 1
    if bdod is not None and bdod <= 1.55:
        score += 1

    if score >= 5:
        base = SuitabilityClass.HIGH
    elif score >= 3:
        base = SuitabilityClass.MODERATE
    else:
        base = SuitabilityClass.MARGINAL

    is_cht = admin_code in {"BD2003", "BD2046", "BD2084"}
    boro = SuitabilityClass.MARGINAL if is_cht else base
    aman = base
    aus = base if not is_cht else SuitabilityClass.MODERATE

    caveats = [
        "Derived from ISRIC SoilGrids 2.0 0-30 cm topsoil pH, clay, SOC, and bulk density.",
        "SRDI coastal soil salinity (ECe) is NULL/blocked and excluded from this rating.",
    ]
    if admin_code in COASTAL_SALINITY_DISTRICTS:
        caveats.append(
            "Coastal district: dry-season Boro suitability is likely overstated until SRDI "
            "salinity data is integrated."
        )
    if is_cht:
        caveats.append("Chattogram Hill Tracts terrain slope restricts irrigated Boro suitability.")
    return boro, aman, aus, " ".join(caveats)


def _opt_float(v: str | None) -> float | None:
    if v is None or v.strip() == "":
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _ingest_water_balance(
    session: Session,
    *,
    water_json: Path,
    unit_by_code: dict[str, int],
    crops_by_code: dict[str, int],
    actor: str,
    now: datetime,
) -> int:
    water_sha = sha256_file(water_json)
    nasa_source = _upsert_source(
        session,
        "nasa-power",
        name="NASA POWER Agroclimatology",
        publisher="NASA Langley Research Center",
        homepage_url="https://power.larc.nasa.gov/",
        description="NASA Prediction Of Worldwide Energy Resources (POWER) agroclimatology.",
    )
    water_ds = _upsert_dataset(
        session,
        WATER_DATASET_SLUG,
        nasa_source,
        title="FAO-56 Crop Water Demand & 30-Year Drought Indices (1996-2025 Baseline)",
        description=(
            "District FAO-56 Penman-Monteith ET0, rice crop water requirement (ETc), USDA SCS "
            "effective rainfall, seasonal net/gross irrigation demand (eta=0.60, BRRI/BBS area), "
            "30-yr calendar-month-conditioned SPI-3 & SPEI-3, and T_max > 35 C heat-stress counts."
        ),
        data_nature=DataNature.ESTIMATED,
        access_classification=AccessClassification.OPEN,
        license_name="NASA Open Data (Public Domain)",
        license_url="https://power.larc.nasa.gov/docs/methodology/",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by=actor,
        license_verified_at=now,
        commercial_use=UsePermission.PERMITTED,
        redistribution=UsePermission.PERMITTED,
        citation="Derived from NASA POWER (1996-2025) & BRRI/BBS rice area via FAO-56.",
        attribution="Derived from NASA POWER (1996-2025) & BRRI/BBS rice area via FAO-56.",
        temporal_resolution=TemporalResolution.MONTHLY,
        spatial_resolution="ADM2 district centroids (64 districts)",
        temporal_coverage_start=date(1996, 1, 1),
        temporal_coverage_end=date(2025, 12, 31),
        source_url="https://power.larc.nasa.gov/api/temporal/monthly/point",
        checksum_sha256=water_sha,
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=now,
        quality_status=QualityStatus.PASSED,
    )
    for vcode, vname, vunit in [
        ("et0_mm", "Reference evapotranspiration (FAO-56 ET0)", "mm"),
        ("etc_mm", "Crop water requirement (ETc)", "mm"),
        ("gross_irrigation_mm", "Gross seasonal irrigation requirement (eta=0.60)", "mm"),
        ("irrigation_volume_mcm", "Gross seasonal irrigation volume", "10^6 m3"),
        ("spi_3", "3-month Standardized Precipitation Index (30-yr baseline)", "1"),
        ("spei_3", "3-month Standardized Precipitation-ET Index (30-yr baseline)", "1"),
    ]:
        _upsert_variable(
            session,
            water_ds,
            vcode,
            name=vname,
            unit=vunit,
            value_type=VariableValueType.NUMERIC,
        )

    water_run = IngestionRun(
        dataset_id=water_ds.id,
        status=IngestionRunStatus.RUNNING,
        started_at=now,
        code_version=__version__,
        input_checksum_sha256=water_sha,
        message=f"actor={actor}; file={water_json.name}",
    )
    session.add(water_run)
    session.flush()

    water_payload = json.loads(water_json.read_text(encoding="utf-8"))
    wb_rows: list[dict[str, Any]] = []
    for rec in water_payload.get("monthly_drought_records", []) + water_payload.get(
        "seasonal_irrigation_records", []
    ):
        uid = unit_by_code.get(rec["admin_code"])
        if uid is None:
            continue
        cid = crops_by_code.get(rec["crop_code"]) if rec.get("crop_code") else None
        wb_rows.append(
            {
                "dataset_id": water_ds.id,
                "admin_unit_id": uid,
                "crop_id": cid,
                "record_kind": rec["record_kind"],
                "period_start": date.fromisoformat(rec["period_start"]),
                "period_end": date.fromisoformat(rec["period_end"]),
                "period_label": rec["period_label"],
                "et0_mm": rec.get("et0_mm"),
                "etc_mm": rec.get("etc_mm"),
                "precip_mm": rec.get("precip_mm"),
                "effective_precip_mm": rec.get("effective_precip_mm"),
                "net_irrigation_mm": rec.get("net_irrigation_mm"),
                "gross_irrigation_mm": rec.get("gross_irrigation_mm"),
                "irrigation_volume_mcm": rec.get("irrigation_volume_mcm"),
                "irrigation_efficiency": rec.get("irrigation_efficiency"),
                "spi_3": rec.get("spi_3"),
                "spei_3": rec.get("spei_3"),
                "heat_stress_months": rec.get("heat_stress_months"),
                "max_temp_c": rec.get("max_temp_c"),
                "data_nature": DataNature.ESTIMATED,
                "method_note": rec.get("method_note"),
                "is_demo": False,
            }
        )

    for i in range(0, len(wb_rows), 1000):
        chunk = wb_rows[i : i + 1000]
        stmt = pg_insert(WaterBalanceRecord).values(chunk)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_water_balance_key",
            set_={
                "et0_mm": stmt.excluded.et0_mm,
                "etc_mm": stmt.excluded.etc_mm,
                "precip_mm": stmt.excluded.precip_mm,
                "effective_precip_mm": stmt.excluded.effective_precip_mm,
                "net_irrigation_mm": stmt.excluded.net_irrigation_mm,
                "gross_irrigation_mm": stmt.excluded.gross_irrigation_mm,
                "irrigation_volume_mcm": stmt.excluded.irrigation_volume_mcm,
                "irrigation_efficiency": stmt.excluded.irrigation_efficiency,
                "spi_3": stmt.excluded.spi_3,
                "spei_3": stmt.excluded.spei_3,
                "heat_stress_months": stmt.excluded.heat_stress_months,
                "max_temp_c": stmt.excluded.max_temp_c,
                "method_note": stmt.excluded.method_note,
            },
        )
        session.execute(stmt)
    water_run.status = IngestionRunStatus.SUCCEEDED
    water_run.finished_at = datetime.now(UTC)
    water_run.records_loaded = len(wb_rows)
    return len(wb_rows)


def _ingest_flood_exposure(
    session: Session,
    *,
    flood_csv: Path,
    unit_by_code: dict[str, int],
    actor: str,
    now: datetime,
) -> int:
    flood_sha = sha256_file(flood_csv)
    flood_source = _upsert_source(
        session,
        FAO_FLOOD_SOURCE_SLUG,
        name="FAO Extreme Weather Events / Flood Exposure (HDX)",
        publisher="Food and Agriculture Organization of the United Nations (FAO)",
        homepage_url="https://data.humdata.org/dataset/fao-flood-exposure",
        description="Satellite-derived dekadal flood extent and cropland exposure via HDX.",
    )
    flood_ds = _upsert_dataset(
        session,
        FAO_FLOOD_DATASET_SLUG,
        flood_source,
        title="FAO Satellite-Observed Flood Exposure (Bangladesh ADM2 Dekadal)",
        description=(
            "Satellite-derived dekadal total and cropland flood exposure across all 64 Bangladesh "
            "districts (matched on exact COD-AB admin2_pcode). Measures satellite flood extent "
            "exposure, NOT hydraulic flood depth or BWDB river gauge stages (WATER-04 blocked)."
        ),
        data_nature=DataNature.OBSERVED,
        access_classification=AccessClassification.OPEN,
        license_name="CC BY 4.0",
        license_url="https://data.humdata.org/dataset/fao-flood-exposure",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by=actor,
        license_verified_at=now,
        commercial_use=UsePermission.PERMITTED,
        redistribution=UsePermission.PERMITTED,
        citation="FAO Satellite-Observed Flood Exposure via HDX (CC BY 4.0)",
        attribution="FAO Satellite-Observed Flood Exposure via HDX (CC BY 4.0)",
        temporal_resolution=TemporalResolution.IRREGULAR,
        spatial_resolution="ADM2 districts (64/64 COD-AB districts)",
        temporal_coverage_start=date(2025, 8, 21),
        temporal_coverage_end=date(2026, 12, 10),
        source_url="https://data.humdata.org/dataset/fao-flood-exposure",
        checksum_sha256=flood_sha,
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=now,
        quality_status=QualityStatus.PASSED,
    )
    _upsert_variable(
        session,
        flood_ds,
        "exposed_cropland_ha",
        name="Satellite-observed flooded cropland area",
        unit="ha",
        value_type=VariableValueType.NUMERIC,
    )
    flood_run = IngestionRun(
        dataset_id=flood_ds.id,
        status=IngestionRunStatus.RUNNING,
        started_at=now,
        code_version=__version__,
        input_checksum_sha256=flood_sha,
        message=f"actor={actor}; file={flood_csv.name}",
    )
    session.add(flood_run)
    session.flush()

    flood_rows: list[dict[str, Any]] = []
    with flood_csv.open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            if row.get("iso3_code") != "BGD":
                continue
            uid = unit_by_code.get((row.get("admin2_pcode") or "").strip())
            if uid is None:
                continue
            area_sqkm = _opt_float(row.get("flooded_area_sqkm_total"))
            crop_sqkm = _opt_float(row.get("flooded_cropland_sqkm_total"))
            crop_pct = _opt_float(row.get("flooded_cropland_perc_total"))
            exc_pct = _opt_float(row.get("flooded_area_perc_exceptional"))
            flood_rows.append(
                {
                    "dataset_id": flood_ds.id,
                    "admin_unit_id": uid,
                    "hazard_type": HazardType.FLOOD_EXPOSURE,
                    "period_start": date.fromisoformat(row["dekad_start"]),
                    "period_end": date.fromisoformat(row["dekad_end"]),
                    "period_label": (
                        f"{row['dekad_year']}-{int(row['dekad_month']):02d}-D{row['dekad_number']}"
                    ),
                    "exposed_area_ha": round(area_sqkm * 100.0, 2)
                    if area_sqkm is not None
                    else None,
                    "exposed_cropland_ha": round(crop_sqkm * 100.0, 2)
                    if crop_sqkm is not None
                    else None,
                    "exposed_share_pct": round(crop_pct, 2) if crop_pct is not None else None,
                    "severity_index": round(exc_pct, 2) if exc_pct is not None else None,
                    "unit": "ha",
                    "data_nature": DataNature.OBSERVED,
                    "source_notes": (
                        "Satellite-observed flood extent exposure (FAO EVE); not hydraulic flood "
                        "depth or BWDB river gauge stage."
                    ),
                    "is_demo": False,
                }
            )

    for i in range(0, len(flood_rows), 1000):
        chunk = flood_rows[i : i + 1000]
        stmt = pg_insert(HazardExposureRecord).values(chunk)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_hazard_exposure_key",
            set_={
                "exposed_area_ha": stmt.excluded.exposed_area_ha,
                "exposed_cropland_ha": stmt.excluded.exposed_cropland_ha,
                "exposed_share_pct": stmt.excluded.exposed_share_pct,
                "severity_index": stmt.excluded.severity_index,
                "source_notes": stmt.excluded.source_notes,
            },
        )
        session.execute(stmt)
    flood_run.status = IngestionRunStatus.SUCCEEDED
    flood_run.finished_at = datetime.now(UTC)
    flood_run.records_loaded = len(flood_rows)
    return len(flood_rows)


def _ingest_soil_profiles(
    session: Session,
    *,
    soil_dir: Path,
    unit_by_code: dict[str, int],
    actor: str,
    now: datetime,
) -> tuple[int, int]:
    sums_path = soil_dir.parent / "SHA256SUMS"
    soil_sha = sha256_file(sums_path) if sums_path.is_file() else "0" * 64
    isric_source = _upsert_source(
        session,
        ISRIC_SOURCE_SLUG,
        name="ISRIC - World Soil Information (SoilGrids 2.0)",
        publisher="ISRIC - World Soil Information",
        homepage_url="https://soilgrids.org/",
        description="Global 250 m predicted soil properties (pH, SOC, texture, bulk density).",
    )
    soil_ds = _upsert_dataset(
        session,
        ISRIC_DATASET_SLUG,
        isric_source,
        title="ISRIC SoilGrids 2.0 Topsoil Properties (0-30 cm) & Preliminary Rice Suitability",
        description=(
            "Depth-weighted 0-30 cm topsoil pH, organic carbon (SOC), clay/sand/silt fractions, "
            "and bulk density sampled at COD-AB district centroids. Coastal soil salinity (ECe) "
            "remains NULL/blocked pending custodian SRDI data agreement."
        ),
        data_nature=DataNature.ESTIMATED,
        access_classification=AccessClassification.OPEN,
        license_name="CC BY 4.0",
        license_url="https://www.isric.org/explore/soilgrids/faq-soilgrids",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by=actor,
        license_verified_at=now,
        commercial_use=UsePermission.PERMITTED,
        redistribution=UsePermission.PERMITTED,
        citation="ISRIC SoilGrids 2.0 (CC BY 4.0); SRDI coastal salinity pending.",
        attribution="ISRIC SoilGrids 2.0 (CC BY 4.0); SRDI coastal salinity pending.",
        temporal_resolution=TemporalResolution.STATIC,
        spatial_resolution="250 m SoilGrids sampled at ADM2 district centroids",
        source_url="https://rest.isric.org/soilgrids/v2.0/properties/query",
        checksum_sha256=soil_sha,
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=now,
        quality_status=QualityStatus.PASSED,
    )
    for vcode, vname, vunit in [
        ("ph_h2o", "Soil pH in H2O (0-30 cm)", "pH"),
        ("soc_g_kg", "Soil organic carbon (0-30 cm)", "g/kg"),
        ("clay_pct", "Clay fraction (0-30 cm)", "%"),
        ("bulk_density_kg_dm3", "Bulk density (0-30 cm)", "kg/dm3"),
    ]:
        _upsert_variable(
            session,
            soil_ds,
            vcode,
            name=vname,
            unit=vunit,
            value_type=VariableValueType.NUMERIC,
        )
    soil_run = IngestionRun(
        dataset_id=soil_ds.id,
        status=IngestionRunStatus.RUNNING,
        started_at=now,
        code_version=__version__,
        input_checksum_sha256=soil_sha,
        message=f"actor={actor}; dir={soil_dir}",
    )
    session.add(soil_run)
    session.flush()

    soil_rows: list[dict[str, Any]] = []
    valid_soil = 0
    for code, uid in sorted(unit_by_code.items()):
        p = soil_dir / f"{code}.json"
        if p.is_file():
            props = _depth_weighted_topsoil(json.loads(p.read_text(encoding="utf-8")))
        else:
            props = {k: None for k in ("phh2o", "soc", "clay", "sand", "silt", "bdod")}
        if props["phh2o"] is not None:
            valid_soil += 1
        s_boro, s_aman, s_aus, notes = _classify_rice_suitability(
            admin_code=code,
            ph=props["phh2o"],
            soc=props["soc"],
            clay=props["clay"],
            bdod=props["bdod"],
        )
        soil_rows.append(
            {
                "dataset_id": soil_ds.id,
                "admin_unit_id": uid,
                "depth_interval": "0-30cm",
                "ph_h2o": props["phh2o"],
                "soc_g_kg": props["soc"],
                "clay_pct": props["clay"],
                "sand_pct": props["sand"],
                "silt_pct": props["silt"],
                "bulk_density_kg_dm3": props["bdod"],
                "salinity_ec_ds_m": None,
                "salinity_status": "blocked_srdi_agreement",
                "suitability_boro": s_boro,
                "suitability_aman": s_aman,
                "suitability_aus": s_aus,
                "suitability_notes": notes,
                "data_nature": DataNature.ESTIMATED,
                "is_demo": False,
            }
        )

    stmt = pg_insert(SoilProfile).values(soil_rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_soil_profiles_key",
        set_={
            "ph_h2o": stmt.excluded.ph_h2o,
            "soc_g_kg": stmt.excluded.soc_g_kg,
            "clay_pct": stmt.excluded.clay_pct,
            "sand_pct": stmt.excluded.sand_pct,
            "silt_pct": stmt.excluded.silt_pct,
            "bulk_density_kg_dm3": stmt.excluded.bulk_density_kg_dm3,
            "salinity_ec_ds_m": stmt.excluded.salinity_ec_ds_m,
            "salinity_status": stmt.excluded.salinity_status,
            "suitability_boro": stmt.excluded.suitability_boro,
            "suitability_aman": stmt.excluded.suitability_aman,
            "suitability_aus": stmt.excluded.suitability_aus,
            "suitability_notes": stmt.excluded.suitability_notes,
        },
    )
    session.execute(stmt)
    soil_run.status = IngestionRunStatus.SUCCEEDED
    soil_run.finished_at = datetime.now(UTC)
    soil_run.records_loaded = len(soil_rows)
    return len(soil_rows), valid_soil


def ingest_water_and_environment(
    session: Session,
    *,
    data_root: Path,
    boundary_version_code: str = "cod-ab-bgd-v03",
    actor: str = "etl-water-env",
) -> dict[str, Any]:
    """Ingest FAO-56 water/drought JSON, FAO EVE flood exposure CSV, and SoilGrids 2.0 JSONs."""
    bv = session.scalars(
        select(BoundaryVersion).where(BoundaryVersion.code == boundary_version_code)
    ).one_or_none()
    if bv is None:
        raise AcquisitionError(f"Boundary version '{boundary_version_code}' not found")

    water_json = data_root / "processed" / "water" / "phase5_water_drought_v1.json"
    flood_csv = data_root / "raw" / "fao-flood" / "global_fao_eve_flood_exposure_adm2.csv"
    soil_dir = data_root / "raw" / "soilgrids" / "districts"
    if not water_json.is_file():
        raise AcquisitionError(f"Phase 5 water JSON not found at {water_json}")
    if not flood_csv.is_file():
        raise AcquisitionError(f"FAO EVE flood CSV not found at {flood_csv}")
    if not soil_dir.is_dir():
        raise AcquisitionError(f"SoilGrids directory not found at {soil_dir}")

    districts = session.scalars(
        select(AdminUnit)
        .options(defer(AdminUnit.geom), defer(AdminUnit.label_point))
        .where(
            AdminUnit.boundary_version_id == bv.id,
            AdminUnit.level == AdminLevel.DISTRICT,
        )
    ).all()
    unit_by_code = {d.code: d.id for d in districts}
    crops_by_code = {c.code: c.id for c in session.scalars(select(Crop)).all()}
    now = datetime.now(UTC)

    wb_loaded = _ingest_water_balance(
        session,
        water_json=water_json,
        unit_by_code=unit_by_code,
        crops_by_code=crops_by_code,
        actor=actor,
        now=now,
    )
    flood_loaded = _ingest_flood_exposure(
        session, flood_csv=flood_csv, unit_by_code=unit_by_code, actor=actor, now=now
    )
    soil_loaded, valid_soil = _ingest_soil_profiles(
        session, soil_dir=soil_dir, unit_by_code=unit_by_code, actor=actor, now=now
    )
    return {
        "water_balance_rows_loaded": wb_loaded,
        "flood_exposure_rows_loaded": flood_loaded,
        "soil_profiles_loaded": soil_loaded,
        "soil_profiles_with_valid_topsoil": valid_soil,
    }
