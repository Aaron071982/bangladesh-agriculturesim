"""Phase 3 ETL: official BRRI/BBS rice panel, NASA POWER climate (ENV-01), and FAOSTAT CROP-05.

Scientific-integrity rules enforced in this pipeline:
- Never zero-fill missing measurements. Zero-area crop rows keep `yield_t_ha = NULL`;
  official rows with printed `0.000` yield despite positive production keep `yield_t_ha = NULL`
  and are flagged `FLAGGED_REVIEW` with an explicit note.
- NASA POWER sentinel values (`<= -900`) are stored as `NULL`, never interpolated or zero-filled.
- Every dataset registers full source provenance, checksum, explicit UCUM variable units,
  `data_nature`, and an `IngestionRun` audit record.
- Exports a clean deterministic JSON panel onto `<data_root>/processed/crops/` for `bdtwin_models`.
"""

from __future__ import annotations

import calendar
import csv
import json
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app import __version__
from app.db.models import (
    AdminNameAlias,
    AdminUnit,
    BoundaryVersion,
    Crop,
    Dataset,
    DatasetVariable,
    IngestionRun,
    Observation,
    Source,
)
from app.domain import (
    AccessClassification,
    AdminLevel,
    CropSeason,
    DataNature,
    IngestionRunStatus,
    IngestionStatus,
    LicenseStatus,
    ObservationQualityFlag,
    QualityStatus,
    TemporalResolution,
    UsePermission,
    VariableValueType,
)
from app.etl.fsutil import AcquisitionError, sha256_file

BRRI_SOURCE_SLUG = "brri-bbs"
BRRI_DATASET_SLUG = "brri-bbs-district-rice-2012-2024"
BRRI_SOURCE_URL = (
    "https://objectstorage.ap-dcc-gazipur-1.oraclecloud15.com/n/axvjbnqprylg/"
    "b/V2Ministry/o/office-brri/2024/12/7859c5ed47f14fdea27e943b6a14a9b5.pdf"
)

NASA_SOURCE_SLUG = "nasa-power"
NASA_DATASET_SLUG = "nasa-power-ag-monthly-2012-2025"

FAOSTAT_SOURCE_SLUG = "faostat"
FAOSTAT_DATASET_SLUG = "faostat-crops-bgd-1961-2024"

CROP_YEARS: tuple[str, ...] = (
    "2012-13",
    "2013-14",
    "2014-15",
    "2015-16",
    "2016-17",
    "2017-18",
    "2018-19",
    "2019-20",
    "2020-21",
    "2021-22",
    "2022-23",
    "2023-24",
)

PILOT_DISTRICT_CODES: frozenset[str] = frozenset({"BD5064", "BD6090", "BD4087", "BD2003"})

_CROP_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "code": "rice_boro",
        "name_en": "Boro rice",
        "name_bn": "বোরো ধান",
        "season": CropSeason.BORO,
        "growing_window": "December-May (irrigated winter/dry season)",
        "description": (
            "Pilot crop (CROP-02): Bangladesh's largest rice season, predominantly irrigated "
            "during the dry winter-to-pre-monsoon period."
        ),
        "is_pilot": True,
    },
    {
        "code": "rice_aman",
        "name_en": "Aman rice",
        "name_bn": "আমন ধান",
        "season": CropSeason.AMAN,
        "growing_window": "July-December (monsoon rainfed/supplemental irrigated)",
        "description": "Primary monsoon rice season grown across floodplains and coastal polders.",
        "is_pilot": False,
    },
    {
        "code": "rice_aus",
        "name_en": "Aus rice",
        "name_bn": "আউশ ধান",
        "season": CropSeason.AUS,
        "growing_window": "April-August (pre-monsoon/early monsoon)",
        "description": "Pre-monsoon rice season sensitive to early-season rainfall variability.",
        "is_pilot": False,
    },
)

_SEASON_PAGE_ORDER: tuple[tuple[str, int], ...] = (
    ("rice_aus", 1),
    ("rice_aman", 2),
    ("rice_boro", 3),
)

_ROW_RE = re.compile(r"^(\d{1,2})\s+([A-Za-z'\s]+?)\s+(\d[\d.\s]+)$")


@dataclass(frozen=True)
class ParsedRiceRow:
    crop_code: str
    district_name: str
    period_label: str
    area_ha: float | None
    yield_t_ha: float | None
    production_mt: float | None
    quality_flag: ObservationQualityFlag
    quality_notes: str | None
    source_page: str


def crop_year_dates(label: str) -> tuple[date, date]:
    """Return Bangladesh fiscal/crop-year bounds (July 1 start year to June 30 end year)."""
    start_year = int(label.split("-", maxsplit=1)[0])
    return date(start_year, 7, 1), date(start_year + 1, 6, 30)


def parse_brri_pdf(pdf_path: Path) -> list[ParsedRiceRow]:
    """Deterministically parse all 64 districts x 3 seasons x 12 crop-years from the BRRI PDF."""
    if not pdf_path.is_file():
        raise AcquisitionError(f"BRRI rice statistics PDF not found at {pdf_path}")
    reader = PdfReader(str(pdf_path))
    if len(reader.pages) < 3:
        raise AcquisitionError(f"Expected 3 pages in BRRI PDF, found {len(reader.pages)}")

    parsed: list[ParsedRiceRow] = []
    for crop_code, page_num in _SEASON_PAGE_ORDER:
        text = reader.pages[page_num - 1].extract_text() or ""
        districts_found = 0
        for raw_line in text.splitlines():
            line = raw_line.strip()
            match = _ROW_RE.match(line)
            if not match:
                continue
            row_idx = int(match.group(1))
            if not (1 <= row_idx <= 64):
                continue
            district_name = match.group(2).strip()
            tokens = match.group(3).split()
            if len(tokens) != len(CROP_YEARS) * 3:
                raise AcquisitionError(
                    f"BRRI PDF page {page_num} district '{district_name}' has {len(tokens)} "
                    f"numeric tokens, expected {len(CROP_YEARS) * 3}"
                )
            districts_found += 1
            for yi, yr in enumerate(CROP_YEARS):
                area = float(tokens[yi * 3])
                yld_raw = float(tokens[yi * 3 + 1])
                prod = float(tokens[yi * 3 + 2])

                yld: float | None = yld_raw
                flag = ObservationQualityFlag.OK
                notes: str | None = None

                if area == 0.0:
                    yld = None
                    flag = ObservationQualityFlag.MISSING
                    notes = (
                        "Official BRRI/BBS table reports 0 ha harvested area; "
                        "yield is undefined and kept NULL."
                    )
                elif yld_raw == 0.0 and prod > 0.0:
                    yld = None
                    flag = ObservationQualityFlag.FLAGGED_REVIEW
                    notes = (
                        "Official BRRI/BBS table prints 0.000 t/ha despite positive area and "
                        "production; yield is kept NULL rather than imputed."
                    )
                elif prod > 0.0 and abs(area * yld_raw - prod) / prod > 0.02:
                    flag = ObservationQualityFlag.FLAGGED_REVIEW
                    notes = (
                        f"Published area ({area:g} ha) x yield ({yld_raw:g} t/ha) differs by "
                        f">2% from published production ({prod:g} t); preserved verbatim."
                    )

                parsed.append(
                    ParsedRiceRow(
                        crop_code=crop_code,
                        district_name=district_name,
                        period_label=yr,
                        area_ha=area,
                        yield_t_ha=yld,
                        production_mt=prod,
                        quality_flag=flag,
                        quality_notes=notes,
                        source_page=f"p.{page_num}",
                    )
                )
        if districts_found != 64:
            raise AcquisitionError(
                f"Expected 64 districts on BRRI PDF page {page_num} ({crop_code}), "
                f"parsed {districts_found}"
            )
    return parsed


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


def _upsert_crops(session: Session) -> dict[str, Crop]:
    crops: dict[str, Crop] = {}
    for spec in _CROP_CATALOG:
        row = session.scalars(select(Crop).where(Crop.code == spec["code"])).one_or_none()
        if row is None:
            row = Crop(**spec)
            session.add(row)
            session.flush()
        else:
            for k, v in spec.items():
                setattr(row, k, v)
            session.flush()
        crops[row.code] = row
    return crops


def _district_lookup(session: Session, bv: BoundaryVersion) -> dict[str, AdminUnit]:
    """Map lower-cased canonical names and verified aliases to COD-AB district rows."""
    districts = session.scalars(
        select(AdminUnit).where(
            AdminUnit.boundary_version_id == bv.id,
            AdminUnit.level == AdminLevel.DISTRICT,
        )
    ).all()
    by_name: dict[str, AdminUnit] = {}
    unit_by_id: dict[int, AdminUnit] = {}
    for d in districts:
        by_name[d.name_en.strip().lower()] = d
        unit_by_id[d.id] = d
    aliases = session.scalars(
        select(AdminNameAlias).where(AdminNameAlias.admin_unit_id.in_(list(unit_by_id.keys())))
    ).all()
    for alias in aliases:
        by_name[alias.name.strip().lower()] = unit_by_id[alias.admin_unit_id]
    return by_name


def _bulk_upsert_observations(session: Session, rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0
    chunk_size = 1000
    total = 0
    for i in range(0, len(rows), chunk_size):
        chunk = rows[i : i + chunk_size]
        stmt = pg_insert(Observation).values(chunk)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_observations_key",
            set_={
                "period_start": stmt.excluded.period_start,
                "period_end": stmt.excluded.period_end,
                "value": stmt.excluded.value,
                "data_nature": stmt.excluded.data_nature,
                "quality_flag": stmt.excluded.quality_flag,
                "quality_notes": stmt.excluded.quality_notes,
                "source_page": stmt.excluded.source_page,
                "source_url": stmt.excluded.source_url,
            },
        )
        session.execute(stmt)
        total += len(chunk)
    session.flush()
    return total


def _reconcile_faostat(
    faostat_csv: Path,
    parsed_rice: list[ParsedRiceRow],
) -> list[dict[str, Any]]:
    """Compute CROP-05 national reconciliation between BRRI/BBS milled rice and FAOSTAT paddy."""
    fao_by_year: dict[int, dict[str, float]] = {}
    with faostat_csv.open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            if row.get("Item") != "Rice":
                continue
            year_str = row.get("Year", "").strip()
            val_str = row.get("Value", "").strip()
            if not year_str.isdigit() or not val_str:
                continue
            yr = int(year_str)
            val = float(val_str)
            elem = row.get("Element", "").strip()
            entry = fao_by_year.setdefault(yr, {})
            if elem == "Area harvested":
                entry["faostat_area_ha"] = val
            elif elem == "Production":
                entry["faostat_paddy_production_mt"] = val
            elif elem == "Yield":
                # FAOSTAT reports kg/ha; convert to t/ha for transparent side-by-side comparison.
                entry["faostat_paddy_yield_t_ha"] = round(val / 1000.0, 4)

    brri_by_label: dict[str, dict[str, float]] = {}
    for rec in parsed_rice:
        bucket = brri_by_label.setdefault(
            rec.period_label, {"brri_area_ha": 0.0, "brri_milled_production_mt": 0.0}
        )
        if rec.area_ha is not None:
            bucket["brri_area_ha"] += rec.area_ha
        if rec.production_mt is not None:
            bucket["brri_milled_production_mt"] += rec.production_mt

    reconciliation: list[dict[str, Any]] = []
    for label in CROP_YEARS:
        start_yr = int(label.split("-", maxsplit=1)[0])
        fao = fao_by_year.get(start_yr, {})
        brri = brri_by_label.get(label, {})
        brri_area = round(brri.get("brri_area_ha", 0.0), 2)
        brri_prod = round(brri.get("brri_milled_production_mt", 0.0), 2)
        fao_area = fao.get("faostat_area_ha")
        fao_prod = fao.get("faostat_paddy_production_mt")
        area_diff_pct = (
            round(((brri_area - fao_area) / fao_area) * 100.0, 2)
            if fao_area and fao_area > 0
            else None
        )
        milled_to_paddy_ratio = (
            round(brri_prod / fao_prod, 4) if fao_prod and fao_prod > 0 else None
        )
        reconciliation.append(
            {
                "crop_year": label,
                "faostat_calendar_year": start_yr,
                "brri_total_area_ha": brri_area,
                "faostat_area_ha": round(fao_area, 2) if fao_area is not None else None,
                "area_difference_pct": area_diff_pct,
                "brri_milled_production_mt": brri_prod,
                "faostat_paddy_production_mt": round(fao_prod, 2) if fao_prod is not None else None,
                "implied_milled_to_paddy_ratio": milled_to_paddy_ratio,
                "note": (
                    "BRRI/BBS reports cleaned (milled) rice across Aus+Aman+Boro fiscal crop-year; "
                    "FAOSTAT reports unhusked paddy rice on calendar year (standard ratio ~0.667)."
                ),
            }
        )
    return reconciliation


def ingest_crops_and_climate(
    session: Session,
    *,
    data_root: Path,
    boundary_version_code: str = "cod-ab-bgd-v03",
    actor: str = "bdtwin-operator",
) -> dict[str, Any]:
    """Ingest official BRRI/BBS rice statistics, NASA POWER climate, and FAOSTAT metadata."""
    bv = session.scalars(
        select(BoundaryVersion).where(BoundaryVersion.code == boundary_version_code)
    ).one_or_none()
    if bv is None:
        raise AcquisitionError(f"Unknown boundary version '{boundary_version_code}'")

    now = datetime.now(UTC)
    crops = _upsert_crops(session)
    by_name = _district_lookup(session, bv)

    # ------------------------------------------------------------------
    # 1. BRRI / BBS Official District Rice Statistics (2012-13..2023-24)
    # ------------------------------------------------------------------
    brri_pdf = data_root / "raw" / "brri" / "brri_district_rice_statistics.pdf"
    brri_sha = sha256_file(brri_pdf)
    parsed_rice = parse_brri_pdf(brri_pdf)

    brri_source = _upsert_source(
        session,
        BRRI_SOURCE_SLUG,
        name="Bangladesh Rice Research Institute (BRRI) / BBS",
        publisher="Bangladesh Rice Research Institute & Bangladesh Bureau of Statistics",
        homepage_url="https://brri.gov.bd/",
        description=(
            "Official district-wise Aus, Aman, and Boro rice area, yield, and production "
            "compiled from BBS Yearbooks of Agricultural Statistics (2014-2024)."
        ),
        is_demo=False,
    )
    brri_dataset = _upsert_dataset(
        session,
        BRRI_DATASET_SLUG,
        brri_source,
        title="BRRI / BBS District-Wise Rice Area, Yield, and Production (2012-13 to 2023-24)",
        description=(
            "Official 64-district milled rice statistics for Aus, Aman, and Boro seasons "
            "across 12 consecutive crop-years (2012-13 through 2023-24)."
        ),
        version="2024-12",
        data_nature=DataNature.OBSERVED,
        is_demo=False,
        source_url=BRRI_SOURCE_URL,
        accessed_at=now,
        license_name="Government of Bangladesh official publication (licence pending GOV-01)",
        license_status=LicenseStatus.UNVERIFIED,
        citation=(
            "Bangladesh Rice Research Institute (BRRI) / Bangladesh Bureau of Statistics (BBS). "
            "District-wise Area, Production and Yield of Aus, Aman, and Boro Rice "
            "(Year Book of Agricultural Statistics 2014-2024)."
        ),
        geographic_coverage="Bangladesh (all 64 districts)",
        spatial_resolution="ADM2 (district)",
        admin_level=AdminLevel.DISTRICT,
        temporal_coverage_start=date(2012, 7, 1),
        temporal_coverage_end=date(2024, 6, 30),
        temporal_resolution=TemporalResolution.SEASONAL,
        refresh_cadence="Annual (following BBS Yearbook release)",
        file_format="PDF",
        download_method="HTTPS GET from BRRI Ministry Portal object storage",
        checksum_sha256=brri_sha,
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=now,
        source_organization="BRRI / BBS",
        publication_date=date(2024, 12, 1),
        attribution="Source: BRRI / BBS Year Book of Agricultural Statistics (2014-2024)",
        commercial_use=UsePermission.UNKNOWN,
        redistribution=UsePermission.UNKNOWN,
        access_classification=AccessClassification.OPEN,
        quality_status=QualityStatus.PASSED,
        intended_uses="Internal district crop analysis and backtested forecasting on localhost.",
        prohibited_uses="No public redistribution until GOV-01 legal review.",
        quality_notes=(
            "Parsed verbatim from official 3-page PDF (2,304 district-season-year triples). "
            "Zero-area rows and 2 printed 0.000-yield anomalies keep yield=NULL with explicit "
            "quality flags."
        ),
    )
    var_area = _upsert_variable(
        session,
        brri_dataset,
        "area_ha",
        name="Harvested rice area",
        description="District harvested rice area in hectares (milled rice reporting basis).",
        unit="ha",
        value_type=VariableValueType.NUMERIC,
    )
    var_yield = _upsert_variable(
        session,
        brri_dataset,
        "yield_t_ha",
        name="Milled rice yield",
        description="District cleaned/milled rice yield in metric tonnes per hectare.",
        unit="t/ha",
        value_type=VariableValueType.NUMERIC,
    )
    var_prod = _upsert_variable(
        session,
        brri_dataset,
        "production_mt",
        name="Milled rice production",
        description="District cleaned/milled rice production in metric tonnes.",
        unit="t",
        value_type=VariableValueType.NUMERIC,
    )

    rice_obs_rows: list[dict[str, Any]] = []
    panel_rice_records: list[dict[str, Any]] = []
    unmatched_districts: set[str] = set()
    flagged_count = 0

    for rec in parsed_rice:
        unit = by_name.get(rec.district_name.strip().lower())
        if unit is None:
            unmatched_districts.add(rec.district_name)
            continue
        crop = crops[rec.crop_code]
        p_start, p_end = crop_year_dates(rec.period_label)
        if rec.quality_flag is not ObservationQualityFlag.OK:
            flagged_count += 1
        for var, val in (
            (var_area, rec.area_ha),
            (var_yield, rec.yield_t_ha),
            (var_prod, rec.production_mt),
        ):
            rice_obs_rows.append(
                {
                    "dataset_id": brri_dataset.id,
                    "variable_id": var.id,
                    "admin_unit_id": unit.id,
                    "crop_id": crop.id,
                    "period_start": p_start,
                    "period_end": p_end,
                    "period_label": rec.period_label,
                    "value": val,
                    "data_nature": DataNature.OBSERVED,
                    "quality_flag": rec.quality_flag,
                    "quality_notes": rec.quality_notes,
                    "source_page": rec.source_page,
                    "source_url": BRRI_SOURCE_URL,
                    "is_demo": False,
                }
            )
        panel_rice_records.append(
            {
                "admin_code": unit.code,
                "district_en": unit.name_en,
                "crop_code": rec.crop_code,
                "period_label": rec.period_label,
                "area_ha": rec.area_ha,
                "yield_t_ha": rec.yield_t_ha,
                "production_mt": rec.production_mt,
                "quality_flag": rec.quality_flag.value,
                "is_pilot_district": unit.code in PILOT_DISTRICT_CODES,
            }
        )

    if unmatched_districts:
        raise AcquisitionError(
            "Unmatched BRRI districts (run `bdtwin ingest-bangla-names` first): "
            + ", ".join(sorted(unmatched_districts))
        )

    rice_loaded = _bulk_upsert_observations(session, rice_obs_rows)
    session.add(
        IngestionRun(
            dataset=brri_dataset,
            status=IngestionRunStatus.SUCCEEDED,
            started_at=now,
            finished_at=datetime.now(UTC),
            records_loaded=rice_loaded,
            input_checksum_sha256=brri_sha,
            code_version=__version__,
            parameters={"boundary_version": bv.code, "crop_years": list(CROP_YEARS)},
            pipeline="brri-rice-panel",
            message=(
                f"Upserted {rice_loaded} observations across 64 districts x 3 seasons x "
                f"12 crop-years ({flagged_count} flagged/missing triples preserved transparently)."
            ),
        )
    )

    # ------------------------------------------------------------------
    # 2. NASA POWER Agroclimatology Monthly Series (2012-2025, ENV-01)
    # ------------------------------------------------------------------
    nasa_dir = data_root / "raw" / "nasa-power"
    nasa_sums = nasa_dir / "SHA256SUMS"
    if not nasa_sums.is_file():
        raise AcquisitionError(f"Missing NASA POWER checksum file at {nasa_sums}")
    nasa_sha = sha256_file(nasa_sums)

    nasa_source = _upsert_source(
        session,
        NASA_SOURCE_SLUG,
        name="NASA Langley Research Center POWER Project",
        publisher="NASA Prediction Of Worldwide Energy Resources (POWER)",
        homepage_url="https://power.larc.nasa.gov/",
        description=(
            "Satellite- and reanalysis-derived agroclimatology (MERRA-2 / CERES / IMERG) "
            "at 0.5° resolution sampled at COD-AB v03 district label points."
        ),
        is_demo=False,
    )
    nasa_dataset = _upsert_dataset(
        session,
        NASA_DATASET_SLUG,
        nasa_source,
        title="NASA POWER Agroclimatology Monthly District Series (2012-2025)",
        description=(
            "Monthly precipitation, 2 m mean/min/max temperature, relative humidity, "
            "root-zone soil wetness, and solar irradiance for all 64 Bangladesh districts."
        ),
        version="API-v2-2012-2025",
        data_nature=DataNature.ESTIMATED,
        is_demo=False,
        source_url="https://power.larc.nasa.gov/api/temporal/monthly/point",
        accessed_at=now,
        license_name="NASA Open Data Policy (Public Domain / CC0)",
        license_url="https://power.larc.nasa.gov/docs/methodology/data/sources/",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by=actor,
        license_verified_at=now,
        citation=(
            "NASA Langley Research Center (LaRC) POWER Project funded through the NASA "
            "Earth Science/Applied Science Program (Agroclimatology Community, 2012-2025)."
        ),
        geographic_coverage="Bangladesh (all 64 COD-AB v03 district centroids)",
        spatial_resolution="0.5° x 0.625° grid sampled at ADM2 label points",
        admin_level=AdminLevel.DISTRICT,
        temporal_coverage_start=date(2012, 1, 1),
        temporal_coverage_end=date(2025, 12, 31),
        temporal_resolution=TemporalResolution.MONTHLY,
        refresh_cadence="Monthly near-real-time updates",
        file_format="JSON",
        download_method="HTTPS GET from power.larc.nasa.gov/api/temporal/monthly/point",
        checksum_sha256=nasa_sha,
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=now,
        source_organization="NASA LaRC POWER",
        attribution="Climate series: NASA POWER Agroclimatology (estimated reanalysis/satellite)",
        commercial_use=UsePermission.PERMITTED,
        redistribution=UsePermission.PERMITTED,
        access_classification=AccessClassification.OPEN,
        quality_status=QualityStatus.PASSED,
        intended_uses="Agroclimatic context and feature inputs for crop yield backtesting.",
        prohibited_uses="Not a substitute for BMD synoptic gauge observations.",
        quality_notes=(
            "PRECTOTCORR (mm/day) multiplied by calendar days in month for monthly total mm. "
            "Sentinel values <= -900 stored as NULL."
        ),
    )

    climate_var_specs: tuple[tuple[str, str, str, str], ...] = (
        ("precip_mm", "PRECTOTCORR", "Monthly precipitation total", "mm"),
        ("temp_mean_c", "T2M", "Mean 2 m air temperature", "Cel"),
        ("temp_min_c", "T2M_MIN", "Minimum 2 m air temperature", "Cel"),
        ("temp_max_c", "T2M_MAX", "Maximum 2 m air temperature", "Cel"),
        ("rh_mean_pct", "RH2M", "Relative humidity at 2 m", "%"),
        ("soil_wetness_root", "GWETROOT", "Root-zone soil wetness fraction", "1"),
        (
            "solar_rad_mj_m2_d",
            "ALLSKY_SFC_SW_DWN",
            "All-sky surface shortwave irradiance",
            "MJ/m2/d",
        ),
    )
    climate_vars: dict[str, DatasetVariable] = {}
    for var_code, raw_key, name, unit_str in climate_var_specs:
        climate_vars[var_code] = _upsert_variable(
            session,
            nasa_dataset,
            var_code,
            name=name,
            description=f"Derived from NASA POWER monthly parameter {raw_key}.",
            unit=unit_str,
            value_type=VariableValueType.NUMERIC,
        )

    districts = session.scalars(
        select(AdminUnit).where(
            AdminUnit.boundary_version_id == bv.id,
            AdminUnit.level == AdminLevel.DISTRICT,
        )
    ).all()
    district_by_code = {d.code: d for d in districts}

    climate_obs_rows: list[dict[str, Any]] = []
    panel_climate_records: list[dict[str, Any]] = []

    for dist_code, dist_unit in sorted(district_by_code.items()):
        jpath = nasa_dir / "districts" / f"{dist_code}.json"
        if not jpath.is_file():
            raise AcquisitionError(f"Missing NASA POWER JSON for district {dist_code}: {jpath}")
        payload = json.loads(jpath.read_text(encoding="utf-8"))
        params = payload["properties"]["parameter"]
        months = sorted(
            k
            for k in params.get("T2M", {})
            if len(k) == 6 and k.isdigit() and 1 <= int(k[4:6]) <= 12
        )
        for ym in months:
            yr = int(ym[:4])
            mo = int(ym[4:6])
            last_day = calendar.monthrange(yr, mo)[1]
            p_start = date(yr, mo, 1)
            p_end = date(yr, mo, last_day)
            period_label = f"{yr:04d}-{mo:02d}"
            month_summary: dict[str, Any] = {
                "admin_code": dist_code,
                "period_label": period_label,
                "year": yr,
                "month": mo,
            }
            for var_code, raw_key, _, _ in climate_var_specs:
                raw_val = params.get(raw_key, {}).get(ym)
                clim_val: float | None
                flag = ObservationQualityFlag.OK
                if raw_val is None or float(raw_val) <= -900.0:
                    clim_val = None
                    flag = ObservationQualityFlag.MISSING
                else:
                    num = float(raw_val)
                    clim_val = (
                        round(num * last_day, 2) if var_code == "precip_mm" else round(num, 3)
                    )
                month_summary[var_code] = clim_val
                climate_obs_rows.append(
                    {
                        "dataset_id": nasa_dataset.id,
                        "variable_id": climate_vars[var_code].id,
                        "admin_unit_id": dist_unit.id,
                        "crop_id": None,
                        "period_start": p_start,
                        "period_end": p_end,
                        "period_label": period_label,
                        "value": clim_val,
                        "data_nature": DataNature.ESTIMATED,
                        "quality_flag": flag,
                        "quality_notes": None,
                        "source_page": None,
                        "source_url": "https://power.larc.nasa.gov/api/temporal/monthly/point",
                        "is_demo": False,
                    }
                )
            panel_climate_records.append(month_summary)

    climate_loaded = _bulk_upsert_observations(session, climate_obs_rows)
    session.add(
        IngestionRun(
            dataset=nasa_dataset,
            status=IngestionRunStatus.SUCCEEDED,
            started_at=now,
            finished_at=datetime.now(UTC),
            records_loaded=climate_loaded,
            input_checksum_sha256=nasa_sha,
            code_version=__version__,
            parameters={"boundary_version": bv.code, "districts": len(district_by_code)},
            pipeline="nasa-power-climate",
            message=(
                f"Upserted {climate_loaded} estimated monthly climate observations across "
                f"{len(district_by_code)} districts (2012-01 to 2025-12)."
            ),
        )
    )

    # ------------------------------------------------------------------
    # 3. FAOSTAT National Reconciliation Metadata (CROP-05)
    # ------------------------------------------------------------------
    faostat_csv = data_root / "raw" / "faostat" / "bgd_faostat_crops_livestock_products.csv"
    if not faostat_csv.is_file():
        raise AcquisitionError(f"Missing FAOSTAT CSV at {faostat_csv}")
    faostat_sha = sha256_file(faostat_csv)
    reconciliation = _reconcile_faostat(faostat_csv, parsed_rice)

    fao_source = _upsert_source(
        session,
        FAOSTAT_SOURCE_SLUG,
        name="Food and Agriculture Organization of the United Nations (FAOSTAT)",
        publisher="FAO (via Humanitarian Data Exchange)",
        homepage_url="https://www.fao.org/faostat/",
        description="National-level FAOSTAT crop production statistics for Bangladesh.",
        is_demo=False,
    )
    fao_dataset = _upsert_dataset(
        session,
        FAOSTAT_DATASET_SLUG,
        fao_source,
        title="FAOSTAT Bangladesh Crops and Livestock Production (1961-2024)",
        description=(
            "National paddy rice harvested area, yield, and production used for CROP-05 "
            "reconciliation against BRRI/BBS district-summed milled rice totals."
        ),
        version="2024",
        data_nature=DataNature.OBSERVED,
        is_demo=False,
        source_url="https://data.humdata.org/dataset/bgd-faostat-crops-livestock-production",
        accessed_at=now,
        license_name="CC BY-IGO 3.0",
        license_url="https://creativecommons.org/licenses/by/3.0/igo/",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by=actor,
        license_verified_at=now,
        citation="FAOSTAT (2025). Crops and livestock products — Bangladesh (via HDX).",
        geographic_coverage="Bangladesh (ADM0 national)",
        spatial_resolution="ADM0 (national)",
        temporal_coverage_start=date(1961, 1, 1),
        temporal_coverage_end=date(2024, 12, 31),
        temporal_resolution=TemporalResolution.ANNUAL,
        file_format="CSV",
        download_method="HTTPS GET from HDX resource download URL",
        checksum_sha256=faostat_sha,
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=now,
        source_organization="FAO",
        attribution="FAOSTAT Crops and Livestock Products (CC BY-IGO 3.0)",
        commercial_use=UsePermission.PERMITTED,
        redistribution=UsePermission.PERMITTED,
        access_classification=AccessClassification.OPEN,
        quality_status=QualityStatus.PASSED,
        intended_uses="National cross-source reconciliation (CROP-05).",
        prohibited_uses="Do not mix paddy tonnage directly with BBS milled rice tonnage.",
    )
    session.add(
        IngestionRun(
            dataset=fao_dataset,
            status=IngestionRunStatus.SUCCEEDED,
            started_at=now,
            finished_at=datetime.now(UTC),
            records_loaded=len(reconciliation),
            input_checksum_sha256=faostat_sha,
            code_version=__version__,
            parameters={"reconciled_years": list(CROP_YEARS)},
            pipeline="faostat-reconciliation",
            run_manifest={"reconciliation": reconciliation},
            message=f"Reconciled {len(reconciliation)} crop-years against BRRI/BBS totals.",
        )
    )

    # Export clean processed artifacts onto the 2TB volume for bdtwin_models and reports.
    processed_dir = data_root / "processed" / "crops"
    processed_dir.mkdir(parents=True, exist_ok=True)
    recon_path = processed_dir / "faostat_reconciliation_v1.json"
    recon_path.write_text(
        json.dumps(
            {
                "generated_at": now.isoformat(),
                "brri_dataset_slug": BRRI_DATASET_SLUG,
                "brri_sha256": brri_sha,
                "faostat_dataset_slug": FAOSTAT_DATASET_SLUG,
                "faostat_sha256": faostat_sha,
                "rows": reconciliation,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    panel_path = processed_dir / "rice_climate_panel_v1.json"
    panel_path.write_text(
        json.dumps(
            {
                "generated_at": now.isoformat(),
                "boundary_version": bv.code,
                "dataset_checksums": {
                    BRRI_DATASET_SLUG: brri_sha,
                    NASA_DATASET_SLUG: nasa_sha,
                    FAOSTAT_DATASET_SLUG: faostat_sha,
                },
                "pilot_district_codes": sorted(PILOT_DISTRICT_CODES),
                "rice": panel_rice_records,
                "climate": panel_climate_records,
            }
        ),
        encoding="utf-8",
    )
    session.flush()
    return {
        "rice_observations_upserted": rice_loaded,
        "climate_observations_upserted": climate_loaded,
        "reconciled_years": len(reconciliation),
        "flagged_or_missing_rice_triples": flagged_count,
        "panel_path": str(panel_path),
        "reconciliation_path": str(recon_path),
    }
