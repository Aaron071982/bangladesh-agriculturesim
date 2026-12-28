"""Phase 6 ETL: FAOSTAT Bangladesh Food Balance Sheets (FOOD-01/02/03).

Ingests official FAOSTAT national food balance accounting (Production, Imports, Exports,
Stock Variation, Domestic Supply, Food Supply kg/cap/yr & kcal/cap/day) plus derived
Import Dependency Ratio (IDR) and Self-Sufficiency Ratio (SSR) for Bangladesh's key staples.
"""

from __future__ import annotations

import csv
import io
import zipfile
from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app import __version__
from app.db.models import Dataset, DatasetVariable, FoodBalanceRecord, IngestionRun, Source
from app.domain import (
    AccessClassification,
    DataNature,
    IngestionRunStatus,
    IngestionStatus,
    LicenseStatus,
    QualityStatus,
    TemporalResolution,
    UsePermission,
    VariableValueType,
)
from app.etl.fsutil import AcquisitionError, sha256_file

FAOSTAT_SOURCE_SLUG = "faostat"
FAOSTAT_FBS_DATASET_SLUG = "faostat-food-balance-bgd"

FBS_ITEMS: dict[str, tuple[str, str]] = {
    "Rice and products": ("rice_products", "Rice and products (paddy eq.)"),
    "Wheat and products": ("wheat_products", "Wheat and products"),
    "Maize and products": ("maize_products", "Maize and products"),
    "Cereals - Excluding Beer": ("cereals_total", "Cereals (total, excl. beer)"),
    "Potatoes and products": ("potatoes_products", "Potatoes and products"),
    "Pulses": ("pulses_total", "Pulses (total)"),
    "Oilcrops": ("oilcrops_total", "Oilcrops (total)"),
    "Sugar & Sweeteners": ("sugar_sweeteners", "Sugar & sweeteners"),
    "Milk - Excluding Butter": ("milk_total", "Milk (excl. butter)"),
    "Eggs": ("eggs_total", "Eggs"),
}

FBS_ELEMENT_MAP: dict[str, str] = {
    "Production": "production_kt",
    "Import quantity": "import_kt",
    "Export quantity": "export_kt",
    "Stock Variation": "stock_variation_kt",
    "Domestic supply quantity": "domestic_supply_kt",
    "Food": "food_kt",
    "Food supply quantity (kg/capita/yr)": "food_supply_kg_capita_yr",
    "Food supply (kcal/capita/day)": "food_supply_kcal_capita_day",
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


def ingest_food_balance(
    session: Session,
    *,
    data_root: Path,
    actor: str = "etl-food-balance",
) -> dict[str, Any]:
    """Ingest FAOSTAT Bangladesh Food Balance Sheets (2010-2023) into food_balance_records."""
    fbs_zip = data_root / "raw" / "faostat" / "FoodBalanceSheets_E_Asia.zip"
    if not fbs_zip.is_file():
        raise AcquisitionError(f"FAOSTAT Food Balance archive not found at {fbs_zip}")

    sha = sha256_file(fbs_zip)
    now = datetime.now(UTC)
    src = _upsert_source(
        session,
        FAOSTAT_SOURCE_SLUG,
        name="Food and Agriculture Organization (FAOSTAT)",
        publisher="Food and Agriculture Organization of the United Nations (FAO)",
        homepage_url="https://www.fao.org/faostat/en/#data/FBS",
        description="FAOSTAT agricultural production, prices, and national Food Balance Sheets.",
    )
    ds = _upsert_dataset(
        session,
        FAOSTAT_FBS_DATASET_SLUG,
        src,
        title="FAOSTAT Bangladesh National Food Balance Sheets (2010-2023)",
        description=(
            "Annual national food supply accounting for Bangladesh's major staple commodities "
            "(production, imports, exports, stock variation, domestic supply, per-capita food "
            "availability, kcal/capita/day, self-sufficiency ratio, and import dependency ratio)."
        ),
        data_nature=DataNature.OBSERVED,
        access_classification=AccessClassification.OPEN,
        license_name="CC BY-IGO 3.0",
        license_url="https://www.fao.org/faostat/en/#data/FBS",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by=actor,
        license_verified_at=now,
        commercial_use=UsePermission.PERMITTED,
        redistribution=UsePermission.PERMITTED,
        citation="FAOSTAT Food Balance Sheets (CC BY-IGO 3.0)",
        attribution="FAOSTAT Food Balance Sheets (CC BY-IGO 3.0)",
        temporal_resolution=TemporalResolution.ANNUAL,
        spatial_resolution="ADM0 national (Bangladesh)",
        temporal_coverage_start=date(2010, 1, 1),
        temporal_coverage_end=date(2023, 12, 31),
        source_url="https://bulks-faostat.fao.org/production/FoodBalanceSheets_E_Asia.zip",
        checksum_sha256=sha,
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=now,
        quality_status=QualityStatus.PASSED,
    )
    for vcode, vname, vunit in [
        ("production_kt", "Domestic production", "1000 t"),
        ("import_kt", "Import quantity", "1000 t"),
        ("domestic_supply_kt", "Domestic supply quantity", "1000 t"),
        ("food_supply_kg_capita_yr", "Per-capita food supply", "kg/cap/yr"),
        ("food_supply_kcal_capita_day", "Caloric food supply", "kcal/cap/d"),
        ("self_sufficiency_pct", "Self-sufficiency ratio (SSR)", "%"),
        ("import_dependency_pct", "Import dependency ratio (IDR)", "%"),
    ]:
        _upsert_variable(
            session, ds, vcode, name=vname, unit=vunit, value_type=VariableValueType.NUMERIC
        )

    run = IngestionRun(
        dataset_id=ds.id,
        status=IngestionRunStatus.RUNNING,
        started_at=now,
        code_version=__version__,
        input_checksum_sha256=sha,
        message=f"actor={actor}; file={fbs_zip.name}",
    )
    session.add(run)
    session.flush()

    buckets: dict[tuple[str, str, int], dict[str, float | None]] = defaultdict(dict)
    with zipfile.ZipFile(fbs_zip) as zf, zf.open("FoodBalanceSheets_E_Asia.csv") as raw_fh:
        reader = csv.DictReader(io.TextIOWrapper(raw_fh, encoding="latin-1"))
        year_cols = [c for c in (reader.fieldnames or []) if c.startswith("Y") and c[1:].isdigit()]
        for row in reader:
            if row.get("Area") != "Bangladesh":
                continue
            item_spec = FBS_ITEMS.get((row.get("Item") or "").strip())
            field = FBS_ELEMENT_MAP.get((row.get("Element") or "").strip())
            if item_spec is None or field is None:
                continue
            item_code, item_name = item_spec
            for ycol in year_cols:
                raw_val = (row.get(ycol) or "").strip()
                if not raw_val:
                    continue
                try:
                    val = float(raw_val)
                except ValueError:
                    continue
                buckets[(item_code, item_name, int(ycol[1:]))][field] = round(val, 2)

    records: list[dict[str, Any]] = []
    for (item_code, item_name, yr), vals in sorted(buckets.items()):
        prod = vals.get("production_kt")
        imp = vals.get("import_kt")
        exp = vals.get("export_kt") or 0.0
        ssr: float | None = None
        idr: float | None = None
        if prod is not None and imp is not None:
            denom = prod + imp - exp
            if denom > 0:
                ssr = round((prod / denom) * 100.0, 2)
                idr = round((imp / denom) * 100.0, 2)
        records.append(
            {
                "dataset_id": ds.id,
                "item_code": item_code,
                "item_name": item_name,
                "year": yr,
                "production_kt": prod,
                "import_kt": imp,
                "export_kt": vals.get("export_kt"),
                "stock_variation_kt": vals.get("stock_variation_kt"),
                "domestic_supply_kt": vals.get("domestic_supply_kt"),
                "food_kt": vals.get("food_kt"),
                "food_supply_kg_capita_yr": vals.get("food_supply_kg_capita_yr"),
                "food_supply_kcal_capita_day": vals.get("food_supply_kcal_capita_day"),
                "import_dependency_pct": idr,
                "self_sufficiency_pct": ssr,
                "data_nature": DataNature.OBSERVED,
                "is_demo": False,
            }
        )

    if records:
        stmt = pg_insert(FoodBalanceRecord).values(records)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_food_balance_key",
            set_={
                "item_name": stmt.excluded.item_name,
                "production_kt": stmt.excluded.production_kt,
                "import_kt": stmt.excluded.import_kt,
                "export_kt": stmt.excluded.export_kt,
                "stock_variation_kt": stmt.excluded.stock_variation_kt,
                "domestic_supply_kt": stmt.excluded.domestic_supply_kt,
                "food_kt": stmt.excluded.food_kt,
                "food_supply_kg_capita_yr": stmt.excluded.food_supply_kg_capita_yr,
                "food_supply_kcal_capita_day": stmt.excluded.food_supply_kcal_capita_day,
                "import_dependency_pct": stmt.excluded.import_dependency_pct,
                "self_sufficiency_pct": stmt.excluded.self_sufficiency_pct,
            },
        )
        session.execute(stmt)

    run.status = IngestionRunStatus.SUCCEEDED
    run.finished_at = datetime.now(UTC)
    run.records_loaded = len(records)
    return {"food_balance_rows_loaded": len(records), "items": len(FBS_ITEMS)}
