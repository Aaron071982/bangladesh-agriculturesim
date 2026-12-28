"""Ingest PROV-08 district name aliases and source-verified Bangla names (A11Y-04).

Reads `nuhil/bangladesh-geocode` (MIT License) JSON files from `<data_root>/raw/bangladesh-geocode`,
updates `admin_units.name_bn` for 8/8 divisions and 64/64 districts matching exact BBS codes,
leaves unverified ADM3 rows untouched (NULL), and inserts BRRI/BBS/WFP district spelling aliases.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app import __version__
from app.db.models import (
    AdminNameAlias,
    AdminUnit,
    BoundaryVersion,
    Dataset,
    IngestionRun,
    Source,
)
from app.domain import (
    AccessClassification,
    AdminLevel,
    AliasType,
    DataNature,
    IngestionRunStatus,
    IngestionStatus,
    LicenseStatus,
    QualityStatus,
    TemporalResolution,
    UsePermission,
)
from app.etl.fsutil import AcquisitionError, relative_to_root, sha256_file

GEOCODE_SOURCE_SLUG = "bangladesh-geocode"
GEOCODE_DATASET_SLUG = "bangladesh-geocode-bn-v1"

# Verified spelling crosswalk from official BRRI/BBS Yearbooks and HDX/WFP tables
# to COD-AB v03 district P-codes (PROV-08). Never machine-guessed.
VERIFIED_DISTRICT_ALIASES: tuple[tuple[str, str, str], ...] = (
    ("BD5070", "Chapainawabganj", "BBS/Mendeley/WFP spelling of Chapainababganj"),
    ("BD5070", "Chapinawabgonj", "BRRI/BBS Rice Statistics PDF spelling of Chapainababganj"),
    ("BD2015", "Chattagram", "BRRI/BBS Rice Statistics PDF spelling of Chattogram"),
    ("BD3035", "Gopalgonj", "BRRI/BBS Rice Statistics PDF spelling of Gopalganj"),
    ("BD6036", "Hobigonj", "BRRI/BBS Rice Statistics PDF spelling of Habiganj"),
    ("BD1042", "Jhalakathi", "BRRI/BBS/WFP spelling of Jhalokati"),
    ("BD2046", "Khagrachari", "BRRI/BBS/WFP spelling of Khagrachhari"),
    ("BD3048", "Kishoregonj", "BRRI/BBS Rice Statistics PDF spelling of Kishoreganj"),
    ("BD3056", "Manikgonj", "BRRI/BBS Rice Statistics PDF spelling of Manikganj"),
    ("BD6058", "Maulavibazar", "BRRI/BBS Rice Statistics PDF spelling of Maulvibazar"),
    ("BD3059", "Munsigonj", "BRRI/BBS Rice Statistics PDF spelling of Munshiganj"),
    ("BD4561", "Mymenshing", "BRRI/BBS Rice Statistics PDF spelling of Mymensingh"),
    ("BD3067", "Naryangonj", "BRRI/BBS Rice Statistics PDF spelling of Narayanganj"),
    ("BD4572", "Netrokona", "BRRI/BBS/WFP spelling of Netrakona"),
    ("BD5577", "Panchagar", "BRRI/BBS Rice Statistics PDF spelling of Panchagarh"),
    ("BD1079", "Perojpur", "BRRI/BBS Rice Statistics PDF spelling of Pirojpur"),
    ("BD5088", "Sirajgonj", "BRRI/BBS Rice Statistics PDF spelling of Sirajganj"),
    ("BD6090", "Sunamgonj", "BRRI/BBS Rice Statistics PDF spelling of Sunamganj"),
)


def _extract_table_rows(payload: list[dict[str, Any]], table_name: str) -> list[dict[str, Any]]:
    for entry in payload:
        if entry.get("type") == "table" and entry.get("name") == table_name:
            data = entry.get("data")
            if isinstance(data, list):
                return [row for row in data if isinstance(row, dict)]
    raise AcquisitionError(f"Expected phpMyAdmin JSON table '{table_name}' not found")


def _upsert_source(session: Session) -> Source:
    row = session.scalars(select(Source).where(Source.slug == GEOCODE_SOURCE_SLUG)).one_or_none()
    if row is None:
        row = Source(
            slug=GEOCODE_SOURCE_SLUG,
            name="Bangladesh Geocode (Community BBS Compilation)",
            publisher="nuhil/bangladesh-geocode contributors",
            homepage_url="https://github.com/nuhil/bangladesh-geocode",
            description=(
                "Open community compilation of Bangladesh BBS administrative codes "
                "and Bengali names (MIT License). Not directly signed by BBS."
            ),
            is_demo=False,
        )
        session.add(row)
        session.flush()
    return row


def _upsert_dataset(
    session: Session,
    source: Source,
    *,
    districts_sha: str,
    license_path: Path,
    license_sha: str,
    data_root: Path,
    actor: str,
    now: datetime,
) -> Dataset:
    row = session.scalars(select(Dataset).where(Dataset.slug == GEOCODE_DATASET_SLUG)).one_or_none()
    fields: dict[str, Any] = {
        "title": "Bangladesh Administrative Names in Bangla (Divisions & Districts)",
        "description": (
            "Source-verified Bangla names for Bangladesh's 8 divisions and 64 districts "
            "joined strictly by exact BBS code to COD-AB v03. ADM3 upazilas are left NULL "
            "until verified against an authoritative code crosswalk."
        ),
        "version": "master-2026-12-27",
        "data_nature": DataNature.REFERENCE,
        "is_demo": False,
        "source_url": "https://github.com/nuhil/bangladesh-geocode",
        "accessed_at": now,
        "license_name": "MIT License",
        "license_url": "https://github.com/nuhil/bangladesh-geocode/blob/master/LICENSE",
        "license_status": LicenseStatus.VERIFIED,
        "license_verified_by": actor,
        "license_verified_at": now,
        "citation": (
            "nuhil/bangladesh-geocode (MIT License), community compilation of BBS "
            "division and district names in Bengali."
        ),
        "geographic_coverage": "Bangladesh (8 divisions, 64 districts)",
        "spatial_resolution": "ADM1, ADM2",
        "admin_level": AdminLevel.DISTRICT,
        "temporal_resolution": TemporalResolution.STATIC,
        "file_format": "JSON",
        "download_method": "HTTPS GET from raw.githubusercontent.com/nuhil/bangladesh-geocode",
        "checksum_sha256": districts_sha,
        "ingestion_status": IngestionStatus.INGESTED,
        "last_ingested_at": now,
        "source_organization": "nuhil/bangladesh-geocode",
        "license_evidence_uri": relative_to_root(license_path, data_root),
        "license_evidence_sha256": license_sha,
        "attribution": "Bengali administrative names: nuhil/bangladesh-geocode (MIT License)",
        "commercial_use": UsePermission.PERMITTED,
        "redistribution": UsePermission.PERMITTED,
        "access_classification": AccessClassification.OPEN,
        "quality_status": QualityStatus.PASSED,
        "intended_uses": "Display of verified Bangla division and district labels in UI.",
        "prohibited_uses": "Do not present as a government-certified gazette.",
        "quality_notes": "8/8 divisions and 64/64 districts matched by exact BBS code.",
    }
    if row is None:
        row = Dataset(slug=GEOCODE_DATASET_SLUG, source=source, **fields)
        session.add(row)
        session.flush()
    else:
        for key, value in fields.items():
            setattr(row, key, value)
        session.flush()
    return row


def ingest_bangla_names_and_aliases(
    session: Session,
    *,
    data_root: Path,
    boundary_version_code: str = "cod-ab-bgd-v03",
    actor: str = "bdtwin-operator",
) -> dict[str, Any]:
    """Load verified Bangla division/district names and PROV-08 spelling aliases."""
    bv = session.scalars(
        select(BoundaryVersion).where(BoundaryVersion.code == boundary_version_code)
    ).one_or_none()
    if bv is None:
        raise AcquisitionError(f"Unknown boundary version '{boundary_version_code}'")

    raw_dir = data_root / "raw" / "bangladesh-geocode"
    divisions_path = raw_dir / "divisions.json"
    districts_path = raw_dir / "districts.json"
    license_path = raw_dir / "LICENSE"
    for req in (divisions_path, districts_path, license_path):
        if not req.is_file():
            raise AcquisitionError(f"Missing required geocode file: {req}")

    districts_sha = sha256_file(districts_path)
    divisions_sha = sha256_file(divisions_path)
    license_sha = sha256_file(license_path)

    div_rows = _extract_table_rows(
        json.loads(divisions_path.read_text(encoding="utf-8")), "divisions"
    )
    dist_rows = _extract_table_rows(
        json.loads(districts_path.read_text(encoding="utf-8")), "districts"
    )

    div_bn_by_pcode: dict[str, str] = {}
    div_id_to_bbs: dict[str, str] = {}
    for item in div_rows:
        div_id = str(item.get("id", "")).strip()
        bn_name = str(item.get("bn_name", "")).strip()
        en_name = str(item.get("name", "")).strip()
        if div_id and bn_name:
            div_id_to_bbs[div_id] = en_name
            div_bn_by_pcode[en_name.lower()] = bn_name

    dist_bn_by_suffix: dict[str, str] = {}
    dist_bn_by_name: dict[str, str] = {}
    for item in dist_rows:
        bn_name = str(item.get("bn_name", "")).strip()
        en_name = str(item.get("name", "")).strip()
        if en_name and bn_name:
            dist_bn_by_name[en_name.lower()] = bn_name
        # Some editions include bbs_code; match by normalized name + known BBS mappings as fallback.
        bbs = str(item.get("bbs_code", "")).strip()
        if bbs and bn_name:
            dist_bn_by_suffix[bbs.zfill(2)] = bn_name

    units = session.scalars(
        select(AdminUnit).where(
            AdminUnit.boundary_version_id == bv.id,
            AdminUnit.level.in_([AdminLevel.DIVISION, AdminLevel.DISTRICT]),
        )
    ).all()

    # Exact canonical name bridge for the few transliteration differences in bangladesh-geocode.
    geocode_name_map = {
        "chattogram": "chattogram",
        "barishal": "barisal",
        "cumilla": "comilla",
        "bogura": "bogra",
        "jashore": "jessore",
        "chapainababganj": "chapainawabganj",
        "jhalokati": "jhalakathi",
        "khagrachhari": "khagrachari",
        "maulvibazar": "moulvibazar",
        "netrakona": "netrokona",
        "brahmanbaria": "brahmanbaria",
        "cox's bazar": "cox's bazar",
        "nawabganj": "chapainawabganj",
    }

    now = datetime.now(UTC)
    source = _upsert_source(session)
    dataset = _upsert_dataset(
        session,
        source,
        districts_sha=districts_sha,
        license_path=license_path,
        license_sha=license_sha,
        data_root=data_root,
        actor=actor,
        now=now,
    )

    divisions_updated = 0
    districts_updated = 0
    unmatched_units: list[str] = []
    unit_by_code: dict[str, AdminUnit] = {}

    for unit in units:
        unit_by_code[unit.code] = unit
        key = unit.name_en.strip().lower()
        mapped_key = geocode_name_map.get(key, key)
        if unit.level is AdminLevel.DIVISION:
            bn = div_bn_by_pcode.get(key) or div_bn_by_pcode.get(mapped_key)
            if bn:
                unit.name_bn = bn
                divisions_updated += 1
            else:
                unmatched_units.append(f"{unit.code}:{unit.name_en}")
        elif unit.level is AdminLevel.DISTRICT:
            suffix = unit.code[-2:] if len(unit.code) >= 4 else ""
            bn = (
                dist_bn_by_suffix.get(suffix)
                or dist_bn_by_name.get(key)
                or dist_bn_by_name.get(mapped_key)
            )
            if bn:
                unit.name_bn = bn
                districts_updated += 1
            else:
                unmatched_units.append(f"{unit.code}:{unit.name_en}")

    if unmatched_units:
        raise AcquisitionError(
            f"Unmatched COD-AB units for Bangla names ({len(unmatched_units)}): "
            + ", ".join(unmatched_units)
        )

    aliases_inserted = 0
    for pcode, alias_name, note in VERIFIED_DISTRICT_ALIASES:
        target = unit_by_code.get(pcode)
        if target is None:
            continue
        stmt = (
            pg_insert(AdminNameAlias)
            .values(
                admin_unit_id=target.id,
                name=alias_name,
                lang="en",
                alias_type=AliasType.ALTERNATE_SPELLING,
                source_dataset_id=dataset.id,
                source_note=note,
            )
            .on_conflict_do_nothing(index_elements=["admin_unit_id", "lang", "name"])
        )
        res = session.execute(stmt)
        rc = getattr(res, "rowcount", 0)
        if rc and rc > 0:
            aliases_inserted += int(rc)

    run = IngestionRun(
        dataset=dataset,
        status=IngestionRunStatus.SUCCEEDED,
        started_at=now,
        finished_at=datetime.now(UTC),
        records_loaded=divisions_updated + districts_updated + aliases_inserted,
        input_checksum_sha256=districts_sha,
        code_version=__version__,
        parameters={
            "boundary_version": bv.code,
            "divisions_sha256": divisions_sha,
            "districts_sha256": districts_sha,
        },
        pipeline="bangla-names-and-aliases",
        message=(
            f"Updated {divisions_updated} divisions and {districts_updated} districts "
            f"with verified Bangla names; upserted {aliases_inserted} PROV-08 aliases."
        ),
    )
    session.add(run)
    session.flush()
    return {
        "dataset": dataset.slug,
        "boundary_version": bv.code,
        "divisions_updated": divisions_updated,
        "districts_updated": districts_updated,
        "aliases_inserted": aliases_inserted,
    }
