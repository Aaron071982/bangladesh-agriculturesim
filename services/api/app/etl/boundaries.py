"""Administrative boundary ingestion.

Loads division/district/upazila GeoJSON layers described by a `BoundaryManifest` into a new,
immutable, *staged* boundary version. Staging never publishes: a staged version is served only
after a data steward records the required assurance milestones and publishes it
(`app.geo.governance`). The import is all-or-nothing; every attempt (successful or failed) is
recorded as an `IngestionRun` with a machine-readable run manifest.

Geometry is never repaired silently: each repair is stored in `admin_geometry_repairs` together
with the original geometry and the validity problem that triggered it.
"""

import hashlib
import json
import logging
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from geoalchemy2.shape import from_shape
from shapely import wkb
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.geometry.base import BaseGeometry
from shapely.validation import explain_validity, make_valid
from sqlalchemy import select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import __version__
from app.db.models import (
    AdminCode,
    AdminEntity,
    AdminGeometryRepair,
    AdminNameAlias,
    AdminUnit,
    BoundaryVersion,
    Dataset,
    IngestionRun,
    Source,
)
from app.db.models.catalog import DatasetVariable
from app.domain import (
    AdminLevel,
    AssuranceMilestone,
    DataNature,
    IngestionRunStatus,
    IngestionStatus,
    LicenseStatus,
    QualityStatus,
    RunStage,
    TemporalResolution,
    VariableValueType,
)
from app.etl.manifest import BoundaryManifest, LayerSpec
from app.geo import qa
from app.geo.governance import record_event
from app.geo.provenance import processing_code_version, sha256_bytes, sha256_file

logger = logging.getLogger(__name__)

PIPELINE = "boundaries"
SYSTEM_ACTOR = "bdtwin importer (automated)"

_WGS84_CRS_NAMES = {
    "urn:ogc:def:crs:OGC:1.3:CRS84",
    "urn:ogc:def:crs:EPSG::4326",
    "EPSG:4326",
}

# Simplification tolerances (metres, Web Mercator) per zoom band; 0 = full resolution.
# Roughly one 256-px tile pixel at zooms 7, 9 and 11.
SIMPLIFY_TOLERANCES_M: tuple[float, ...] = (1200.0, 300.0, 75.0, 0.0)


class BoundaryImportError(Exception):
    """Raised when input data fails validation. Nothing is written except the failed run."""


@dataclass
class ImportReport:
    boundary_version: str
    dataset_slug: str
    counts: dict[str, int]
    repaired_geometries: int
    input_checksum_sha256: str
    output_checksum_sha256: str = ""
    ingestion_run_id: int | None = None
    quality_status: str = QualityStatus.NOT_ASSESSED.value
    aliases_loaded: int = 0
    warnings: list[str] = field(default_factory=list)
    run_manifest_path: str | None = None


def sha256_files(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for p in paths:
        digest.update(p.read_bytes())
    return digest.hexdigest()


@dataclass
class _Repair:
    reason: str
    original: BaseGeometry
    area_ratio: float | None


def _as_multipolygon(geom: BaseGeometry, ctx: str) -> tuple[MultiPolygon, _Repair | None]:
    if geom.is_empty:
        raise BoundaryImportError(f"{ctx}: empty geometry")
    repair: _Repair | None = None
    if not geom.is_valid:
        original = geom
        reason = explain_validity(geom)
        geom = make_valid(geom)
        if geom.geom_type == "GeometryCollection":
            polys = [g for g in geom.geoms if isinstance(g, (Polygon, MultiPolygon))]
            geom = MultiPolygon(
                [p for g in polys for p in (g.geoms if isinstance(g, MultiPolygon) else [g])]
            )
        ratio = (geom.area / original.area) if original.area else None
        repair = _Repair(reason=reason, original=original, area_ratio=ratio)
    if isinstance(geom, Polygon):
        return MultiPolygon([geom]), repair
    if isinstance(geom, MultiPolygon):
        if geom.is_empty:
            raise BoundaryImportError(f"{ctx}: geometry is empty after repair")
        return geom, repair
    raise BoundaryImportError(f"{ctx}: expected Polygon/MultiPolygon, got {geom.geom_type}")


def _read_collection(m: BoundaryManifest, path: Path, label: str) -> list[dict[str, Any]]:
    if m.archive is None and not path.is_file():
        raise BoundaryImportError(f"{label} layer file not found: {path}")
    try:
        raw = m.read_member(path)
    except KeyError as exc:
        raise BoundaryImportError(f"{label} layer '{path}' not found in archive") from exc
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise BoundaryImportError(f"{path.name}: invalid JSON ({exc})") from exc
    if not isinstance(doc, dict) or doc.get("type") != "FeatureCollection":
        raise BoundaryImportError(f"{path.name}: expected a GeoJSON FeatureCollection")
    crs = (doc.get("crs") or {}).get("properties", {}).get("name")
    if crs is not None and crs not in _WGS84_CRS_NAMES:
        raise BoundaryImportError(
            f"{path.name}: CRS {crs!r} is not WGS 84; reproject to EPSG:4326 first"
        )
    features = doc.get("features") or []
    if not features:
        raise BoundaryImportError(f"{path.name}: contains no features")
    return list(features)


def _read_features(m: BoundaryManifest, layer: LayerSpec) -> list[dict[str, Any]]:
    return _read_collection(m, layer.path, layer.level.value)


def _optional(props: dict[str, Any], key: str) -> str | None:
    value = props.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return str(value).strip()


def _required(props: dict[str, Any], key: str, ctx: str) -> str:
    value = _optional(props, key)
    if value is None:
        raise BoundaryImportError(f"{ctx}: missing required property '{key}'")
    return value


def _optional_float(props: dict[str, Any], key: str | None) -> float | None:
    if not key or props.get(key) is None:
        return None
    try:
        return float(props[key])
    except (TypeError, ValueError):
        return None


def _optional_date(props: dict[str, Any], key: str | None) -> date | None:
    value = _optional(props, key) if key else None
    if value is None:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _check_archive(m: BoundaryManifest) -> dict[str, str]:
    """Verify the archive opens and every member's CRC is intact; return member checksums."""
    if m.archive is None:
        return {}
    if not m.archive.is_file():
        raise BoundaryImportError(f"archive not found: {m.archive}")
    try:
        with zipfile.ZipFile(m.archive) as zf:
            bad = zf.testzip()
            if bad is not None:
                raise BoundaryImportError(f"corrupt archive: CRC mismatch in member '{bad}'")
            return {
                info.filename: sha256_bytes(zf.read(info.filename))
                for info in zf.infolist()
                if not info.is_dir()
            }
    except zipfile.BadZipFile as exc:
        raise BoundaryImportError(f"corrupt archive {m.archive.name}: {exc}") from exc


def _upsert_source_and_dataset(session: Session, m: BoundaryManifest) -> Dataset:  # noqa: PLR0915
    s = m.source
    source = session.scalars(select(Source).where(Source.slug == s.slug)).one_or_none()
    if source is None:
        source = Source(slug=s.slug)
        session.add(source)
    source.name = s.name
    source.publisher = s.publisher
    source.homepage_url = str(s.homepage_url) if s.homepage_url else None
    source.description = s.description
    source.is_demo = m.is_demo

    d = m.dataset
    dataset = session.scalars(select(Dataset).where(Dataset.slug == d.slug)).one_or_none()
    if dataset is None:
        dataset = Dataset(slug=d.slug, ingestion_status=IngestionStatus.REGISTERED)
        session.add(dataset)
    dataset.source = source
    dataset.title = d.title
    dataset.description = d.description
    dataset.version = d.version
    dataset.data_nature = DataNature.REFERENCE
    dataset.is_demo = m.is_demo
    dataset.source_url = str(d.source_url) if d.source_url else None
    dataset.accessed_at = d.accessed_at
    dataset.license_name = d.license_name
    dataset.license_url = str(d.license_url) if d.license_url else None
    dataset.license_status = d.license_status
    dataset.license_verified_by = d.license_verified_by
    dataset.license_verified_at = d.license_verified_at
    dataset.citation = d.citation
    dataset.geographic_coverage = d.geographic_coverage
    dataset.temporal_coverage_start = d.temporal_coverage_start
    dataset.temporal_coverage_end = d.temporal_coverage_end
    dataset.temporal_resolution = TemporalResolution.STATIC
    dataset.spatial_resolution = "administrative units: " + ", ".join(
        layer.level.value for layer in m.layers
    )
    dataset.admin_level = m.layers[-1].level
    dataset.file_format = "GeoJSON (zip archive)" if m.archive else "GeoJSON"
    dataset.download_method = "manual download; loaded with `bdtwin import-boundaries`"
    dataset.quality_notes = d.quality_notes

    g = m.governance
    dataset.source_organization = g.source_organization
    dataset.publication_date = g.publication_date
    dataset.attribution = g.attribution
    dataset.commercial_use = g.commercial_use
    dataset.redistribution = g.redistribution
    dataset.access_classification = g.access_classification
    dataset.crs = g.crs or "EPSG:4326"
    dataset.processing_version = processing_code_version()
    dataset.intended_uses = g.intended_uses
    dataset.prohibited_uses = g.prohibited_uses
    if g.license_evidence is not None:
        if not g.license_evidence.is_file():
            raise BoundaryImportError(f"licence evidence not found: {g.license_evidence}")
        dataset.license_evidence_uri = str(g.license_evidence)
        dataset.license_evidence_sha256 = sha256_file(g.license_evidence)

    if not dataset.variables:
        dataset.variables = [
            DatasetVariable(
                code="boundary",
                name="Administrative boundary polygon",
                unit="n/a",
                value_type=VariableValueType.GEOMETRY,
                description="MultiPolygon in EPSG:4326 (WGS 84 longitude/latitude, degrees)",
            )
        ]
    session.flush()
    return dataset


def _match_entity(
    session: Session, m: BoundaryManifest, level: AdminLevel, code: str
) -> AdminEntity:
    """Reuse the entity of a unit with the same code (same system and level) in an earlier
    release of the same demo/non-demo kind; otherwise create a new entity."""
    existing = session.scalars(
        select(AdminEntity)
        .join(AdminUnit, AdminUnit.entity_id == AdminEntity.id)
        .join(AdminCode, AdminCode.admin_unit_id == AdminUnit.id)
        .where(
            AdminCode.code_system == m.code_system,
            AdminCode.code == code,
            AdminEntity.level == level,
            AdminEntity.is_demo == m.is_demo,
        )
        .limit(1)
    ).one_or_none()
    if existing is not None:
        return existing
    entity = AdminEntity(level=level, is_demo=m.is_demo)
    session.add(entity)
    return entity


@dataclass
class _LoadResult:
    counts: dict[str, int]
    repairs: list[tuple[AdminUnit, _Repair]]
    units_by_code: dict[str, AdminUnit]


def _load_units(
    session: Session, bv: BoundaryVersion, m: BoundaryManifest, dataset: Dataset
) -> _LoadResult:
    parents: dict[str, AdminUnit] = {}
    counts: dict[str, int] = {}
    repairs: list[tuple[AdminUnit, _Repair]] = []
    all_units: dict[str, AdminUnit] = {}
    for layer in m.layers:
        current: dict[str, AdminUnit] = {}
        for i, feat in enumerate(_read_features(m, layer)):
            props = feat.get("properties") or {}
            ctx = f"{layer.path.name} feature #{i}"
            code = _required(props, layer.code_field, ctx)
            if code in current or code in all_units:
                raise BoundaryImportError(f"{ctx}: duplicate code '{code}'")
            name_en = _required(props, layer.name_en_field, ctx)
            name_bn = _optional(props, layer.name_bn_field) if layer.name_bn_field else None
            parent: AdminUnit | None = None
            if layer.parent_code_field:
                parent_code = _required(props, layer.parent_code_field, ctx)
                parent = parents.get(parent_code)
                if parent is None:
                    parent_level = layer.level.parent_level
                    raise BoundaryImportError(
                        f"{ctx}: parent code '{parent_code}' not found in "
                        f"{parent_level.value if parent_level else 'parent'} layer"
                    )
            geom_wkb = None
            repair: _Repair | None = None
            if feat.get("geometry"):
                try:
                    geom = shape(feat["geometry"])
                except Exception as exc:
                    raise BoundaryImportError(f"{ctx}: unreadable geometry ({exc})") from exc
                mp, repair = _as_multipolygon(geom, f"{ctx} ({code})")
                geom_wkb = from_shape(mp, srid=4326)
            elif not m.is_demo:
                raise BoundaryImportError(f"{ctx} ({code}): missing geometry")
            unit = AdminUnit(
                boundary_version=bv,
                level=layer.level,
                code=code,
                name_en=name_en,
                name_bn=name_bn,
                parent=parent,
                geom=geom_wkb,
                is_demo=m.is_demo,
                entity=_match_entity(session, m, layer.level, code),
                source_area_sqkm=_optional_float(props, layer.area_field),
                valid_on=_optional_date(props, layer.valid_on_field),
            )
            session.add(unit)
            session.add(
                AdminCode(
                    unit=unit,
                    boundary_version=bv,
                    code_system=m.code_system,
                    code=code,
                    is_primary=True,
                    source_dataset_id=dataset.id,
                )
            )
            if repair is not None:
                repairs.append((unit, repair))
            current[code] = unit
        if layer.expected_count is not None and len(current) != layer.expected_count:
            raise BoundaryImportError(
                f"{layer.level.value} layer has {len(current)} features but the source states "
                f"{layer.expected_count}"
            )
        session.flush()
        counts[layer.level.value] = len(current)
        all_units.update(current)
        parents = current
    return _LoadResult(counts=counts, repairs=repairs, units_by_code=all_units)


def _load_aliases(
    session: Session, m: BoundaryManifest, units: dict[str, AdminUnit], dataset: Dataset
) -> int:
    level_by_number = {1: AdminLevel.DIVISION, 2: AdminLevel.DISTRICT, 3: AdminLevel.UPAZILA}
    loaded = 0
    seen: set[tuple[int, str, str]] = set()
    for spec in m.aliases:
        for feat in _read_collection(m, spec.path, "alias"):
            props = feat.get("properties") or {}
            try:
                level = level_by_number.get(int(props.get(spec.level_field) or 0))
            except (TypeError, ValueError):
                level = None
            if level is None or level not in spec.code_fields:
                continue
            code = _optional(props, spec.code_fields[level])
            name = _optional(props, spec.name_field)
            unit = units.get(code) if code else None
            if unit is None or name is None or unit.level is not level:
                continue
            if name.casefold() in {unit.name_en.casefold(), (unit.name_bn or "").casefold()}:
                continue
            key = (unit.id, spec.lang, name)
            if key in seen:
                continue
            seen.add(key)
            session.add(
                AdminNameAlias(
                    admin_unit_id=unit.id,
                    name=name,
                    lang=spec.lang,
                    alias_type=spec.alias_type,
                    source_dataset_id=dataset.id,
                    source_note=spec.source_note,
                    valid_on=_optional_date(props, spec.valid_on_field),
                )
            )
            loaded += 1
    session.flush()
    return loaded


def _derive_geometry(session: Session, bv: BoundaryVersion) -> None:
    """Label points, geometry hashes and per-zoom simplified geometries (Web Mercator)."""
    session.execute(
        text(
            "UPDATE admin_units SET label_point = ST_PointOnSurface(geom), "
            "geom_sha256 = encode(sha256(ST_AsBinary(geom)), 'hex') "
            "WHERE boundary_version_id = :bv AND geom IS NOT NULL"
        ),
        {"bv": bv.id},
    )
    insert_full = text(
        "INSERT INTO admin_unit_simplified (admin_unit_id, tolerance_m, geom_3857) "
        "SELECT u.id, :tol, ST_Multi(ST_CollectionExtract("
        "ST_MakeValid(ST_Transform(u.geom, 3857)), 3)) "
        "FROM admin_units u WHERE u.boundary_version_id = :bv AND u.geom IS NOT NULL"
    )
    insert_simplified = text(
        "INSERT INTO admin_unit_simplified (admin_unit_id, tolerance_m, geom_3857) "
        "SELECT u.id, :tol, ST_Multi(ST_CollectionExtract("
        "ST_MakeValid(ST_SimplifyPreserveTopology(ST_Transform(u.geom, 3857), :tol)), 3)) "
        "FROM admin_units u WHERE u.boundary_version_id = :bv AND u.geom IS NOT NULL"
    )
    for tol in SIMPLIFY_TOLERANCES_M:
        session.execute(insert_full if tol == 0 else insert_simplified, {"bv": bv.id, "tol": tol})


def _record_repairs(
    session: Session, repairs: list[tuple[AdminUnit, _Repair]], run: IngestionRun
) -> None:
    for unit, r in repairs:
        session.add(
            AdminGeometryRepair(
                admin_unit_id=unit.id,
                ingestion_run_id=run.id,
                reason=r.reason[:2000],
                method="shapely.make_valid (polygonal parts kept)",
                original_geom=from_shape(r.original, srid=4326),
                original_wkb_sha256=sha256_bytes(wkb.dumps(r.original)),
                area_change_ratio=r.area_ratio,
            )
        )
    session.flush()


def output_checksum(session: Session, bv: BoundaryVersion) -> str:
    """Content hash of a boundary version, independent of database ids and import time."""
    rows = session.execute(
        text(
            "SELECT u.level, u.code, u.name_en, coalesce(u.name_bn, ''), "
            "coalesce(p.code, ''), coalesce(u.geom_sha256, '') "
            "FROM admin_units u LEFT JOIN admin_units p ON p.id = u.parent_id "
            "WHERE u.boundary_version_id = :bv ORDER BY u.level, u.code"
        ),
        {"bv": bv.id},
    ).all()
    digest = hashlib.sha256()
    for row in rows:
        digest.update(("\x1f".join(str(c) for c in row) + "\n").encode())
    return digest.hexdigest()


def _record_failure(
    session: Session, m: BoundaryManifest, checksum: str | None, err: str, started: datetime
) -> None:
    session.rollback()
    with session.begin():
        dataset = _upsert_source_and_dataset(session, m)
        dataset.ingestion_status = IngestionStatus.FAILED
        dataset.ingestion_status_message = err[:2000]
        manifest_doc = {
            "pipeline": PIPELINE,
            "dataset": m.dataset.slug,
            "boundary_version": m.boundary_version.code,
            "input_checksum_sha256": checksum,
            "processing_code_version": processing_code_version(),
            "publication_status": "not_published",
            "errors": [err],
            "warnings": [],
        }
        session.add(
            IngestionRun(
                dataset=dataset,
                status=IngestionRunStatus.FAILED,
                started_at=started,
                finished_at=datetime.now(UTC),
                input_checksum_sha256=checksum,
                code_version=__version__,
                parameters={"boundary_version": m.boundary_version.code},
                message=err[:2000],
                pipeline=PIPELINE,
                stage=RunStage.FAILED,
                source_version=m.dataset.version,
                run_manifest=manifest_doc,
            )
        )


def _write_manifest_file(directory: Path | None, doc: dict[str, Any]) -> str | None:
    if directory is None:
        return None
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{doc['dataset']}__{doc['boundary_version']}__run-{doc['run_id']}.json"
    path.write_text(json.dumps(doc, indent=2, sort_keys=True, default=str) + "\n")
    return str(path)


def import_boundaries(  # noqa: PLR0915
    session: Session,
    manifest: BoundaryManifest,
    *,
    allow_unverified_default: bool = False,
    run_manifest_dir: Path | None = None,
) -> ImportReport:
    """Stage a boundary release. Caller owns the session; this function commits."""
    warnings: list[str] = []
    licensed = manifest.dataset.license_status is LicenseStatus.VERIFIED
    if manifest.boundary_version.set_default and not manifest.is_demo and not licensed:
        if not allow_unverified_default:
            raise BoundaryImportError(
                "Refusing to make a non-demo boundary version the default while its licence is "
                "not verified. Verify the licence or pass --allow-unverified-default."
            )
        warnings.append("Default boundary version set with an UNVERIFIED licence.")
    if not manifest.is_demo and not licensed:
        warnings.append("Dataset licence is not verified; it cannot be published.")

    started = datetime.now(UTC)
    checksum: str | None = None
    try:
        member_checksums = _check_archive(manifest)
        missing = [str(p) for p in manifest.input_files() if not p.is_file()]
        if missing:
            raise BoundaryImportError(f"layer file(s) not found: {', '.join(missing)}")
        checksum = sha256_files(manifest.input_files())

        existing = session.scalars(
            select(BoundaryVersion).where(BoundaryVersion.code == manifest.boundary_version.code)
        ).one_or_none()
        if existing is not None:
            raise BoundaryImportError(
                f"Boundary version '{existing.code}' already exists. Boundary versions are "
                "immutable; import under a new code."
            )

        dataset = _upsert_source_and_dataset(session, manifest)
        dataset.ingestion_status = IngestionStatus.INGESTING
        run = IngestionRun(
            dataset=dataset,
            status=IngestionRunStatus.RUNNING,
            started_at=started,
            input_checksum_sha256=checksum,
            code_version=__version__,
            pipeline=PIPELINE,
            stage=RunStage.STAGED,
            source_version=manifest.dataset.version,
        )
        session.add(run)
        spec = manifest.boundary_version
        if spec.set_default:
            session.execute(update(BoundaryVersion).values(is_default=False))
        bv = BoundaryVersion(
            code=spec.code,
            name=spec.name,
            description=spec.description,
            dataset=dataset,
            valid_from=spec.valid_from,
            valid_to=spec.valid_to,
            is_default=spec.set_default,
            is_demo=manifest.is_demo,
        )
        session.add(bv)
        session.flush()

        loaded = _load_units(session, bv, manifest, dataset)
        _record_repairs(session, loaded.repairs, run)
        if loaded.repairs:
            warnings.append(
                f"{len(loaded.repairs)} invalid geometries were repaired; originals preserved "
                "in admin_geometry_repairs."
            )
        aliases = _load_aliases(session, manifest, loaded.units_by_code, dataset)
        _derive_geometry(session, bv)
        session.flush()

        results = qa.run_boundary_checks(session, bv, manifest, run, len(loaded.repairs))
        quality = qa.summarise(results)
        dataset.quality_status = quality
        out_checksum = output_checksum(session, bv)

        finished = datetime.now(UTC)
        dataset.ingestion_status = IngestionStatus.INGESTED
        dataset.ingestion_status_message = "; ".join(warnings) or None
        dataset.last_ingested_at = finished
        dataset.checksum_sha256 = checksum
        run.status = IngestionRunStatus.SUCCEEDED
        run.finished_at = finished
        run.records_loaded = sum(loaded.counts.values())
        run.output_checksum_sha256 = out_checksum
        run.parameters = {
            "boundary_version": spec.code,
            "counts": loaded.counts,
            "code_system": manifest.code_system.value,
            "qa_tolerances": manifest.qa.model_dump(),
            "simplify_tolerances_m": list(SIMPLIFY_TOLERANCES_M),
        }
        run.message = "; ".join(warnings) or None
        doc: dict[str, Any] = {
            "run_id": run.id,
            "pipeline": PIPELINE,
            "dataset": dataset.slug,
            "source_version": manifest.dataset.version,
            "boundary_version": spec.code,
            "is_demo": manifest.is_demo,
            "started_at": started.isoformat(),
            "finished_at": finished.isoformat(),
            "input_checksum_sha256": checksum,
            "input_members_sha256": member_checksums,
            "license_evidence_sha256": dataset.license_evidence_sha256,
            "processing_code_version": processing_code_version(),
            "app_version": __version__,
            "parameters": run.parameters,
            "counts": loaded.counts,
            "repairs": [
                {"code": u.code, "reason": r.reason, "area_change_ratio": r.area_ratio}
                for u, r in loaded.repairs
            ],
            "aliases_loaded": aliases,
            "validation": [asdict(r) for r in results],
            "quality_status": quality.value,
            "output_checksum_sha256": out_checksum,
            "publication_status": "not_published",
            "errors": [],
            "warnings": warnings,
        }
        run.run_manifest = doc
        for milestone in (AssuranceMilestone.ACQUIRED, AssuranceMilestone.METADATA_INSPECTED):
            record_event(
                session,
                dataset,
                milestone,
                actor=SYSTEM_ACTOR,
                evidence=f"ingestion run {run.id}; input sha256 {checksum}",
            )
        session.commit()
        manifest_path = _write_manifest_file(run_manifest_dir, doc)
    except BoundaryImportError as exc:
        logger.error("boundary_import_failed", extra={"error": str(exc)})
        _record_failure(session, manifest, checksum, str(exc), started)
        raise
    except SQLAlchemyError as exc:
        msg = f"database rejected the import: {getattr(exc, 'orig', exc)}"
        logger.error("boundary_import_failed", extra={"error": msg})
        _record_failure(session, manifest, checksum, msg, started)
        raise BoundaryImportError(msg) from exc

    logger.info(
        "boundary_import_succeeded",
        extra={"boundary_version": manifest.boundary_version.code, "counts": loaded.counts},
    )
    return ImportReport(
        boundary_version=manifest.boundary_version.code,
        dataset_slug=manifest.dataset.slug,
        counts=loaded.counts,
        repaired_geometries=len(loaded.repairs),
        input_checksum_sha256=checksum,
        output_checksum_sha256=out_checksum,
        ingestion_run_id=run.id,
        quality_status=quality.value,
        aliases_loaded=aliases,
        warnings=warnings,
        run_manifest_path=manifest_path,
    )
