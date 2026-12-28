"""Phase 4 ETL: WFP Bangladesh market prices and FAOSTAT national producer prices.

Scientific-integrity rules enforced in this pipeline:
- WFP prices are strictly tagged `retail` or `wholesale` (`PriceStage`), never farm-gate.
- Missing districts (notably Patuakhali BD1078 in WFP) remain absent / NULL; never imputed.
- FAOSTAT national producer prices are stored at ADM0 (`admin_unit_id = NULL`) with
  `price_stage = producer_national` and explicit `BDT/t` unit.
- Idempotent PostgreSQL upserts compatible with least-privilege `bdtwin_ingest_user` (zero DELETEs).
"""

from __future__ import annotations

import calendar
import csv
import io
import zipfile
from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, defer

from app import __version__
from app.db.models import (
    AdminNameAlias,
    AdminUnit,
    BoundaryVersion,
    Dataset,
    DatasetVariable,
    IngestionRun,
    MarketPrice,
    Source,
)
from app.domain import (
    AccessClassification,
    AdminLevel,
    DataNature,
    IngestionRunStatus,
    IngestionStatus,
    LicenseStatus,
    ObservationQualityFlag,
    PriceStage,
    QualityStatus,
    TemporalResolution,
    UsePermission,
    VariableValueType,
)
from app.etl.fsutil import AcquisitionError, sha256_file

WFP_SOURCE_SLUG = "wfp-vam"
WFP_DATASET_SLUG = "wfp-food-prices-bgd"
FAOSTAT_SOURCE_SLUG = "faostat"
FAOSTAT_PRICES_DATASET_SLUG = "faostat-producer-prices-bgd"

# Selected agricultural & staple food commodities from WFP Bangladesh VAM dataset.
WFP_COMMODITY_MAP: dict[tuple[str, str], tuple[str, str, PriceStage, str]] = {
    ("Rice (coarse)", "Retail"): ("rice_coarse", "Rice (coarse)", PriceStage.RETAIL, "BDT/kg"),
    ("Rice (coarse, BR-8/ 11/, Guti Sharna)", "Wholesale"): (
        "rice_coarse",
        "Rice (coarse)",
        PriceStage.WHOLESALE,
        "BDT/kg",
    ),
    ("Rice (medium grain)", "Retail"): (
        "rice_medium",
        "Rice (medium grain)",
        PriceStage.RETAIL,
        "BDT/kg",
    ),
    ("Rice (medium grain)", "Wholesale"): (
        "rice_medium",
        "Rice (medium grain)",
        PriceStage.WHOLESALE,
        "BDT/kg",
    ),
    ("Rice (BRRI-28)", "Retail"): ("rice_brri28", "Rice (BRRI-28)", PriceStage.RETAIL, "BDT/kg"),
    ("Rice (BRRI-29)", "Retail"): ("rice_brri29", "Rice (BRRI-29)", PriceStage.RETAIL, "BDT/kg"),
    ("Wheat flour", "Retail"): ("wheat_flour", "Wheat flour", PriceStage.RETAIL, "BDT/kg"),
    ("Lentils (masur)", "Retail"): (
        "lentils_masur",
        "Lentils (masur)",
        PriceStage.RETAIL,
        "BDT/kg",
    ),
    ("Oil (palm)", "Retail"): ("oil_palm", "Palm oil", PriceStage.RETAIL, "BDT/L"),
    ("Oil (soybean, fortified)", "Retail"): (
        "oil_soybean",
        "Soybean oil (fortified)",
        PriceStage.RETAIL,
        "BDT/L",
    ),
}

# Explicit WFP admin2 spelling variants not already in canonical COD-AB English names.
WFP_DISTRICT_ALIASES: dict[str, str] = {
    "barisal": "barishal",
    "bogra": "bogura",
    "brahmanbaria": "brahmanbaria",
    "chapai nababganj": "chapai nawabganj",
    "chittagong": "chattogram",
    "comilla": "cumilla",
    "cox's bazar": "cox's bazar",
    "coxs bazar": "cox's bazar",
    "jessore": "jashore",
    "jhalokati": "jhalokathi",
    "khagrachari": "khagrachhari",
    "maulvibazar": "moulvibazar",
    "nawabganj": "chapai nawabganj",
    "netrakona": "netrokona",
    "panchagar": "panchagarh",
}

FAOSTAT_PRODUCER_ITEMS: dict[str, tuple[str, str]] = {
    "Rice": ("rice_paddy_producer", "Rice (paddy, national producer)"),
    "Wheat": ("wheat_producer", "Wheat (national producer)"),
    "Lentils, dry": ("lentils_producer", "Lentils, dry (national producer)"),
    "Potatoes": ("potatoes_producer", "Potatoes (national producer)"),
    "Maize (corn)": ("maize_producer", "Maize (national producer)"),
    "Onions and shallots, dry (excluding dehydrated)": (
        "onions_producer",
        "Onions and shallots (national producer)",
    ),
    "Jute, raw or retted": ("jute_producer", "Jute, raw or retted (national producer)"),
}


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


def _district_lookup(session: Session, bv: BoundaryVersion) -> dict[str, int]:
    """Map lowercased district names and aliases to COD-AB AdminUnit.id (no geom load)."""
    districts = session.scalars(
        select(AdminUnit)
        .options(defer(AdminUnit.geom), defer(AdminUnit.label_point))
        .where(
            AdminUnit.boundary_version_id == bv.id,
            AdminUnit.level == AdminLevel.DISTRICT,
        )
    ).all()
    by_name: dict[str, int] = {}
    unit_ids: list[int] = []
    for d in districts:
        by_name[d.name_en.strip().lower()] = d.id
        unit_ids.append(d.id)
    aliases = session.scalars(
        select(AdminNameAlias).where(AdminNameAlias.admin_unit_id.in_(unit_ids))
    ).all()
    for alias in aliases:
        by_name[alias.name.strip().lower()] = alias.admin_unit_id
    for variant, canonical in WFP_DISTRICT_ALIASES.items():
        if canonical in by_name:
            by_name[variant] = by_name[canonical]
    return by_name


def _bulk_upsert_prices(session: Session, rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0
    chunk_size = 1000
    for i in range(0, len(rows), chunk_size):
        chunk = rows[i : i + chunk_size]
        stmt = pg_insert(MarketPrice).values(chunk)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_market_prices_key",
            set_={
                "commodity_name": stmt.excluded.commodity_name,
                "unit": stmt.excluded.unit,
                "currency": stmt.excluded.currency,
                "period_start": stmt.excluded.period_start,
                "period_end": stmt.excluded.period_end,
                "value": stmt.excluded.value,
                "market_count": stmt.excluded.market_count,
                "data_nature": stmt.excluded.data_nature,
                "quality_flag": stmt.excluded.quality_flag,
            },
        )
        session.execute(stmt)
    return len(rows)


def _parse_wfp_price_row(
    row: dict[str, str],
) -> tuple[str, str, PriceStage, str, int, int, float] | None:
    spec = WFP_COMMODITY_MAP.get(
        ((row.get("commodity") or "").strip(), (row.get("pricetype") or "").strip())
    )
    raw_price = row.get("price")
    raw_date = row.get("date", "")
    if (
        spec is None
        or (row.get("currency") or "").strip() != "BDT"
        or not raw_price
        or len(raw_date) < 7
    ):
        return None
    try:
        price_val = float(raw_price)
        yr = int(raw_date[:4])
        mo = int(raw_date[5:7])
    except ValueError:
        return None
    if price_val <= 0 or not (1 <= mo <= 12):
        return None

    unit_raw = (row.get("unit") or "").strip().upper()
    code, cname, stage, target_unit = spec
    if target_unit == "BDT/kg":
        if unit_raw == "100 KG":
            price_val /= 100.0
        elif unit_raw != "KG":
            return None
    elif target_unit == "BDT/L" and unit_raw != "L":
        return None
    return code, cname, stage, target_unit, yr, mo, price_val


def _ingest_wfp_prices(
    session: Session,
    *,
    wfp_csv: Path,
    district_by_name: dict[str, int],
    actor: str,
    now: datetime,
) -> tuple[int, int, list[str]]:
    wfp_sha = sha256_file(wfp_csv)
    wfp_source = _upsert_source(
        session,
        WFP_SOURCE_SLUG,
        name="World Food Programme (WFP) VAM / HDX",
        publisher="World Food Programme (WFP)",
        homepage_url="https://data.humdata.org/dataset/wfp-food-prices-for-bangladesh",
        description="Global Food Prices Database (VAM / DAM Bangladesh markets).",
    )
    wfp_ds = _upsert_dataset(
        session,
        WFP_DATASET_SLUG,
        wfp_source,
        title="WFP Bangladesh Market Food Prices (Retail & Wholesale)",
        description=(
            "Monthly retail and wholesale market prices across 63 of 64 Bangladesh districts "
            "(sourced from WFP VAM / Department of Agricultural Marketing). Patuakhali (BD1078) "
            "has no WFP observations and remains NULL. Strictly tagged retail/wholesale, never "
            "farm-gate."
        ),
        data_nature=DataNature.OBSERVED,
        access_classification=AccessClassification.OPEN,
        license_name="CC BY-IGO 3.0",
        license_url="https://data.humdata.org/dataset/wfp-food-prices-for-bangladesh",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by=actor,
        license_verified_at=now,
        commercial_use=UsePermission.PERMITTED,
        redistribution=UsePermission.PERMITTED,
        citation="World Food Programme (WFP) VAM via HDX (CC BY-IGO 3.0)",
        attribution="World Food Programme (WFP) VAM via HDX (CC BY-IGO 3.0)",
        temporal_resolution=TemporalResolution.MONTHLY,
        spatial_resolution="ADM2 district markets (63/64 districts) + national mean",
        temporal_coverage_start=date(1998, 7, 1),
        temporal_coverage_end=date(2026, 2, 28),
        source_url="https://data.humdata.org/dataset/wfp-food-prices-for-bangladesh",
        checksum_sha256=wfp_sha,
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=now,
        quality_status=QualityStatus.PASSED,
    )
    _upsert_variable(
        session,
        wfp_ds,
        "market_price_bdt",
        name="Observed market commodity price",
        unit="BDT/kg",
        value_type=VariableValueType.NUMERIC,
        description="Retail or wholesale market price in BDT/kg (BDT/L for edible oils).",
    )
    wfp_run = IngestionRun(
        dataset_id=wfp_ds.id,
        status=IngestionRunStatus.RUNNING,
        started_at=now,
        code_version=__version__,
        input_checksum_sha256=wfp_sha,
        message=f"actor={actor}; file={wfp_csv.name}",
    )
    session.add(wfp_run)
    session.flush()

    dist_buckets: dict[tuple[int, str, str, PriceStage, str, int, int], list[float]] = defaultdict(
        list
    )
    dist_markets: dict[tuple[int, str, str, PriceStage, str, int, int], set[str]] = defaultdict(set)
    nat_buckets: dict[tuple[str, str, PriceStage, str, int, int], list[float]] = defaultdict(list)
    nat_markets: dict[tuple[str, str, PriceStage, str, int, int], set[str]] = defaultdict(set)
    unmatched_admin2: set[str] = set()
    matched_district_ids: set[int] = set()

    with wfp_csv.open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            parsed = _parse_wfp_price_row(row)
            if parsed is None:
                continue
            code, cname, stage, target_unit, yr, mo, price_val = parsed
            market_name = (row.get("market") or "").strip()
            nat_key = (code, cname, stage, target_unit, yr, mo)
            nat_buckets[nat_key].append(price_val)
            nat_markets[nat_key].add(market_name)

            a2 = (row.get("admin2") or "").strip()
            if a2:
                unit_id = district_by_name.get(a2.lower())
                if unit_id is None:
                    unmatched_admin2.add(a2)
                else:
                    matched_district_ids.add(unit_id)
                    dkey = (unit_id, code, cname, stage, target_unit, yr, mo)
                    dist_buckets[dkey].append(price_val)
                    dist_markets[dkey].add(market_name)

    wfp_rows: list[dict[str, Any]] = []
    for (unit_id, code, cname, stage, unit, yr, mo), vals in dist_buckets.items():
        last_day = calendar.monthrange(yr, mo)[1]
        wfp_rows.append(
            {
                "dataset_id": wfp_ds.id,
                "admin_unit_id": unit_id,
                "commodity_code": code,
                "commodity_name": cname,
                "price_stage": stage,
                "unit": unit,
                "currency": "BDT",
                "period_start": date(yr, mo, 1),
                "period_end": date(yr, mo, last_day),
                "period_label": f"{yr:04d}-{mo:02d}",
                "value": round(sum(vals) / len(vals), 2),
                "market_count": len(dist_markets[(unit_id, code, cname, stage, unit, yr, mo)]),
                "data_nature": DataNature.OBSERVED,
                "quality_flag": ObservationQualityFlag.OK,
                "is_demo": False,
            }
        )
    for (code, cname, stage, unit, yr, mo), vals in nat_buckets.items():
        last_day = calendar.monthrange(yr, mo)[1]
        wfp_rows.append(
            {
                "dataset_id": wfp_ds.id,
                "admin_unit_id": None,
                "commodity_code": code,
                "commodity_name": cname,
                "price_stage": stage,
                "unit": unit,
                "currency": "BDT",
                "period_start": date(yr, mo, 1),
                "period_end": date(yr, mo, last_day),
                "period_label": f"{yr:04d}-{mo:02d}",
                "value": round(sum(vals) / len(vals), 2),
                "market_count": len(nat_markets[(code, cname, stage, unit, yr, mo)]),
                "data_nature": DataNature.OBSERVED,
                "quality_flag": ObservationQualityFlag.OK,
                "is_demo": False,
            }
        )

    loaded = _bulk_upsert_prices(session, wfp_rows)
    wfp_run.status = IngestionRunStatus.SUCCEEDED
    wfp_run.finished_at = datetime.now(UTC)
    wfp_run.records_loaded = loaded
    return loaded, len(matched_district_ids), sorted(unmatched_admin2)


def _ingest_faostat_producer_prices(
    session: Session,
    *,
    faostat_zip: Path,
    actor: str,
    now: datetime,
) -> int:
    fao_sha = sha256_file(faostat_zip)
    fao_source = _upsert_source(
        session,
        FAOSTAT_SOURCE_SLUG,
        name="Food and Agriculture Organization (FAOSTAT)",
        publisher="Food and Agriculture Organization of the United Nations (FAO)",
        homepage_url="https://www.fao.org/faostat/en/#data/PP",
        description="FAOSTAT agricultural production and annual producer price statistics.",
    )
    fao_ds = _upsert_dataset(
        session,
        FAOSTAT_PRICES_DATASET_SLUG,
        fao_source,
        title="FAOSTAT Bangladesh Annual Producer Prices (LCU/tonne)",
        description=(
            "National annual agricultural producer prices in local currency (BDT/tonne) for "
            "Bangladesh from FAOSTAT Prices_E_Asia. Stored at ADM0 (national) level."
        ),
        data_nature=DataNature.OBSERVED,
        access_classification=AccessClassification.OPEN,
        license_name="CC BY-IGO 3.0",
        license_url="https://www.fao.org/faostat/en/#data/PP",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by=actor,
        license_verified_at=now,
        commercial_use=UsePermission.PERMITTED,
        redistribution=UsePermission.PERMITTED,
        citation="FAOSTAT Producer Prices (CC BY-IGO 3.0)",
        attribution="FAOSTAT Producer Prices (CC BY-IGO 3.0)",
        temporal_resolution=TemporalResolution.ANNUAL,
        spatial_resolution="ADM0 national (Bangladesh)",
        temporal_coverage_start=date(1991, 1, 1),
        temporal_coverage_end=date(2024, 12, 31),
        source_url="https://bulks-faostat.fao.org/production/Prices_E_Asia.zip",
        checksum_sha256=fao_sha,
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=now,
        quality_status=QualityStatus.PASSED,
    )
    _upsert_variable(
        session,
        fao_ds,
        "producer_price_bdt_t",
        name="National annual producer price",
        unit="BDT/t",
        value_type=VariableValueType.NUMERIC,
        description="Annual national producer price in BDT per metric tonne.",
    )
    fao_run = IngestionRun(
        dataset_id=fao_ds.id,
        status=IngestionRunStatus.RUNNING,
        started_at=now,
        code_version=__version__,
        input_checksum_sha256=fao_sha,
        message=f"actor={actor}; file={faostat_zip.name}",
    )
    session.add(fao_run)
    session.flush()

    fao_rows: list[dict[str, Any]] = []
    with zipfile.ZipFile(faostat_zip) as zf, zf.open("Prices_E_Asia.csv") as raw_fh:
        reader = csv.DictReader(io.TextIOWrapper(raw_fh, encoding="latin-1"))
        year_cols = [c for c in (reader.fieldnames or []) if c.startswith("Y") and c[1:].isdigit()]
        for row in reader:
            if (
                row.get("Area") != "Bangladesh"
                or row.get("Months") != "Annual value"
                or row.get("Element") != "Producer Price (LCU/tonne)"
            ):
                continue
            mapped = FAOSTAT_PRODUCER_ITEMS.get((row.get("Item") or "").strip())
            if mapped is None:
                continue
            code, cname = mapped
            for ycol in year_cols:
                raw_val = (row.get(ycol) or "").strip()
                yr = int(ycol[1:])
                if not raw_val or yr < 2000:
                    continue
                try:
                    val = float(raw_val)
                except ValueError:
                    continue
                if val <= 0:
                    continue
                fao_rows.append(
                    {
                        "dataset_id": fao_ds.id,
                        "admin_unit_id": None,
                        "commodity_code": code,
                        "commodity_name": cname,
                        "price_stage": PriceStage.PRODUCER_NATIONAL,
                        "unit": "BDT/t",
                        "currency": "BDT",
                        "period_start": date(yr, 1, 1),
                        "period_end": date(yr, 12, 31),
                        "period_label": str(yr),
                        "value": round(val, 2),
                        "market_count": 1,
                        "data_nature": DataNature.OBSERVED,
                        "quality_flag": ObservationQualityFlag.OK,
                        "is_demo": False,
                    }
                )

    loaded = _bulk_upsert_prices(session, fao_rows)
    fao_run.status = IngestionRunStatus.SUCCEEDED
    fao_run.finished_at = datetime.now(UTC)
    fao_run.records_loaded = loaded
    return loaded


def ingest_economics(
    session: Session,
    *,
    data_root: Path,
    boundary_version_code: str = "cod-ab-bgd-v03",
    actor: str = "etl-economics",
) -> dict[str, Any]:
    """Ingest WFP Bangladesh retail/wholesale prices and FAOSTAT national producer prices."""
    bv = session.scalars(
        select(BoundaryVersion).where(BoundaryVersion.code == boundary_version_code)
    ).one_or_none()
    if bv is None:
        raise AcquisitionError(f"Boundary version '{boundary_version_code}' not found")

    wfp_csv = data_root / "raw" / "wfp" / "wfp_food_prices_bgd.csv"
    faostat_zip = data_root / "raw" / "faostat" / "Prices_E_Asia.zip"
    if not wfp_csv.is_file():
        raise AcquisitionError(f"WFP prices CSV not found at {wfp_csv}")
    if not faostat_zip.is_file():
        raise AcquisitionError(f"FAOSTAT prices archive not found at {faostat_zip}")

    now = datetime.now(UTC)
    district_by_name = _district_lookup(session, bv)
    wfp_loaded, matched, unmatched = _ingest_wfp_prices(
        session, wfp_csv=wfp_csv, district_by_name=district_by_name, actor=actor, now=now
    )
    fao_loaded = _ingest_faostat_producer_prices(
        session, faostat_zip=faostat_zip, actor=actor, now=now
    )
    return {
        "wfp_rows_loaded": wfp_loaded,
        "wfp_districts_matched": matched,
        "wfp_unmatched_admin2": unmatched,
        "faostat_producer_rows_loaded": fao_loaded,
    }
