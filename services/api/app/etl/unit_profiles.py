"""One-shot ingestion of landscape metrics for every district and upazila.

Each unit is processed on its own, so memory holds one polygon and one raster block plus the small
result rows. Nothing is published until every unit has succeeded: all rows are then upserted, and
the runs marked succeeded, in one transaction. The terrain release is only read.
"""

from __future__ import annotations

import hashlib
import logging
import math
import resource
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from geoalchemy2.shape import to_shape
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import __version__
from app.db.models import (
    AdminUnit,
    AdminUnitMetric,
    BoundaryVersion,
    Dataset,
    IngestionRun,
    SpatialAsset,
    VectorFeatureSet,
)
from app.domain import AdminLevel, DataNature, IngestionRunStatus
from app.etl.fsutil import AcquisitionError, resolve_data_path, sha256_file
from app.etl.geoid import EGM2008_SHA256, geoid_path
from app.etl.overlays import COPERNICUS_SLUG, HYDRORIVERS_SLUG, WORLDCOVER_SLUG
from app.etl.worldcover import WORLDCOVER_CLASSES, worldcover_root
from app.etl.zonal import equal_area_km2, land_cover_shares, river_stats, terrain_stats
from app.geo.landscape import classify_landscape
from app.geo.provenance import processing_code_version

logger = logging.getLogger(__name__)

PIPELINE = "unit_profiles"
TERRAIN_RELEASE = "bandarban-2024-1-v2"
AREA_TOLERANCE_PCT = 1.0
_CODE_MODULES = (
    "etl/unit_profiles.py",
    "etl/zonal.py",
    "etl/heightmap.py",
    "geo/landscape.py",
)
_UPSERT_CHUNK = 1000

_BOUNDS, _COVER, _RIVERS, _TERRAIN = "bounds", "cover", "rivers", "terrain"
_LC_CODES = tuple(f"lc_{code}" for code in sorted(WORLDCOVER_CLASSES))
METRIC_CODES: tuple[str, ...] = (
    "area_km2",
    *_LC_CODES,
    "lc_unclassified",
    "landscape_type",
    "river_length_km",
    "drainage_density_km_km2",
    "max_stream_order",
    "elevation_min_m",
    "elevation_mean_m",
    "elevation_max_m",
)

AREA_NOTE = "Area of the stored boundary in the EPSG:6933 equal-area projection."
COVER_NOTE = (
    "Share of WorldCover 10 m cells whose centre lies in the unit, weighted by cos(latitude). "
    "Shares and the unclassified part total 100%."
)
TYPE_NOTE = "Descriptive classification from WorldCover 2021, not an official agro-ecological zone."
RIVER_NOTE = (
    "HydroRIVERS v1 reaches clipped to the unit, geodesic length. A modelled drainage network, "
    "not surveyed channels."
)
TERRAIN_NOTE = (
    "Approximate height above mean sea level (EGM2008) from Copernicus GLO-30 posts about 75 m "
    "apart. A surface model that includes vegetation and buildings; not survey-grade."
)


class UnitProfileError(AcquisitionError):
    """Unit profiles cannot be computed from these inputs."""


@dataclass(frozen=True)
class _Input:
    """One source dataset and the identity of exactly what was read from it."""

    dataset_id: int
    checksum: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class _Inputs:
    by_group: dict[str, _Input]
    rasters: list[Path]
    feature_set_id: int
    release_dir: Path
    geoid: Path


def _digest(parts: Sequence[str]) -> str:
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def _dataset_id(session: Session, slug: str) -> int:
    found = session.scalar(select(Dataset.id).where(Dataset.slug == slug))
    if found is None:
        raise UnitProfileError(f"dataset '{slug}' is not registered; ingest it first")
    return found


def _collect_inputs(
    session: Session, bv: BoundaryVersion, units: Sequence[_Unit], root: Path
) -> _Inputs:
    """Find and checksum every input before anything is recorded."""
    rasters = sorted((worldcover_root(root) / "map").glob("ESA_WorldCover_10m_2021_v200_*_Map.tif"))
    if not rasters:
        raise UnitProfileError("WorldCover map files are not present under raw/worldcover")
    raster_sums = {path.name: sha256_file(path) for path in rasters}

    rivers_id = _dataset_id(session, HYDRORIVERS_SLUG)
    feature_set = session.scalars(
        select(VectorFeatureSet)
        .where(
            VectorFeatureSet.dataset_id == rivers_id,
            VectorFeatureSet.clip_boundary_version_id == bv.id,
        )
        .order_by(VectorFeatureSet.id.desc())
    ).first()
    if feature_set is None or feature_set.output_checksum_sha256 is None:
        raise UnitProfileError(f"no checksummed HydroRIVERS feature set for '{bv.code}'")

    terrain_id = _dataset_id(session, COPERNICUS_SLUG)
    asset = session.scalars(
        select(SpatialAsset).where(
            SpatialAsset.dataset_id == terrain_id, SpatialAsset.version == TERRAIN_RELEASE
        )
    ).one_or_none()
    if asset is None:
        raise UnitProfileError(f"terrain release '{TERRAIN_RELEASE}' is not registered")
    release_dir = resolve_data_path(asset.storage_key, root)
    layer_sum = sha256_file(release_dir / "layer.json")
    if layer_sum != asset.checksum_sha256:
        raise UnitProfileError(f"{TERRAIN_RELEASE}/layer.json does not match its checksum")
    geoid = geoid_path(root)
    if not geoid.is_file() or sha256_file(geoid) != EGM2008_SHA256:
        raise UnitProfileError("the EGM2008 grid is missing or does not match its checksum")
    tiles = sorted(release_dir.rglob("*.terrain"))
    tile_sums = [f"{path.relative_to(release_dir)} {sha256_file(path)}" for path in tiles]

    return _Inputs(
        by_group={
            _BOUNDS: _Input(
                bv.dataset_id,
                _digest([f"{unit.code} {unit.geom_sha256}" for unit in units]),
                {"geometry": "stored full resolution"},
            ),
            _COVER: _Input(
                _dataset_id(session, WORLDCOVER_SLUG),
                _digest([f"{name} {value}" for name, value in raster_sums.items()]),
                {"files": raster_sums},
            ),
            _RIVERS: _Input(
                rivers_id,
                feature_set.output_checksum_sha256,
                {"feature_set": feature_set.version},
            ),
            _TERRAIN: _Input(
                terrain_id,
                _digest([layer_sum, EGM2008_SHA256, *tile_sums]),
                {"release": TERRAIN_RELEASE, "geoid_sha256": EGM2008_SHA256},
            ),
        },
        rasters=rasters,
        feature_set_id=feature_set.id,
        release_dir=release_dir,
        geoid=geoid,
    )


def _unit_rows(session: Session, unit_id: int, inputs: _Inputs) -> list[dict[str, Any]]:
    """All metric rows for one unit, without their run ids."""
    polygon = to_shape(
        session.execute(select(AdminUnit.geom).where(AdminUnit.id == unit_id)).scalar_one()
    )
    rows: list[dict[str, Any]] = []

    def add(
        group: str,
        code: str,
        unit: str,
        period: str,
        note: str,
        *,
        value: float | None = None,
        text: str | None = None,
        reason: str | None = None,
        nature: DataNature = DataNature.ESTIMATED,
    ) -> None:
        if value is not None and not math.isfinite(value):
            raise UnitProfileError(f"{code} is not finite for unit id {unit_id}")
        rows.append(
            {
                "group": group,
                "admin_unit_id": unit_id,
                "metric_code": code,
                "value": value,
                "value_text": text,
                "unit": unit,
                "period_label": period,
                "data_nature": nature,
                "null_reason": reason,
                "method_note": note,
                "is_demo": False,
            }
        )

    area = equal_area_km2(polygon)
    add(
        _BOUNDS,
        "area_km2",
        "km2",
        "static",
        AREA_NOTE,
        value=area,
        nature=DataNature.REFERENCE,
    )

    cover = land_cover_shares(polygon, inputs.rasters)
    no_cover = "WorldCover 2021 has no classified cell in this unit."
    total = cover.unclassified_pct
    for code in sorted(WORLDCOVER_CLASSES):
        share = None if cover.shares_pct is None else cover.shares_pct[code]
        total += share or 0.0
        add(
            _COVER,
            f"lc_{code}",
            "%",
            "2021",
            COVER_NOTE,
            value=share,
            reason=no_cover if share is None else None,
        )
    if abs(total - 100.0) > 0.01:
        raise UnitProfileError(f"land-cover shares total {total:.4f}% for unit id {unit_id}")
    add(_COVER, "lc_unclassified", "%", "2021", COVER_NOTE, value=cover.unclassified_pct)
    kind, reason = classify_landscape(cover)
    add(
        _COVER,
        "landscape_type",
        "category",
        "2021",
        TYPE_NOTE,
        text=None if kind is None else kind.value,
        reason=reason,
    )

    rivers = river_stats(session, unit_id, inputs.feature_set_id)
    add(_RIVERS, "river_length_km", "km", "static", RIVER_NOTE, value=rivers.length_km)
    add(
        _RIVERS,
        "drainage_density_km_km2",
        "km/km2",
        "static",
        RIVER_NOTE,
        value=rivers.length_km / area,
    )
    add(
        _RIVERS,
        "max_stream_order",
        "Strahler order",
        "static",
        RIVER_NOTE,
        value=rivers.max_stream_order,
        reason="No mapped HydroRIVERS reach crosses this unit."
        if rivers.max_stream_order is None
        else None,
    )

    terrain = terrain_stats(polygon, inputs.release_dir, inputs.geoid)
    covered = math.floor(terrain.coverage_pct * 10) / 10  # 99.97% must not read as 100%
    gap = (
        f"The verified terrain release covers {covered:.1f}% of this unit; "
        "heights are given only for fully covered units."
        if terrain.coverage_pct < 100
        else "No terrain post lies inside this unit."
    )
    for name, height in (
        ("elevation_min_m", terrain.min_m),
        ("elevation_mean_m", terrain.mean_m),
        ("elevation_max_m", terrain.max_m),
    ):
        add(
            _TERRAIN,
            name,
            "m",
            "2011-2015",
            TERRAIN_NOTE,
            value=height,
            reason=gap if height is None else None,
        )
    if tuple(row["metric_code"] for row in rows) != METRIC_CODES:
        raise UnitProfileError(f"metric set is incomplete for unit id {unit_id}")
    return rows


def _upsert(session: Session, rows: list[dict[str, Any]]) -> None:
    changed = [
        "value",
        "value_text",
        "unit",
        "period_label",
        "data_nature",
        "dataset_id",
        "ingestion_run_id",
        "null_reason",
        "method_note",
        "is_demo",
    ]
    for start in range(0, len(rows), _UPSERT_CHUNK):
        stmt = insert(AdminUnitMetric).values(rows[start : start + _UPSERT_CHUNK])
        session.execute(
            stmt.on_conflict_do_update(
                constraint="uq_admin_unit_metrics_unit_metric",
                set_={name: stmt.excluded[name] for name in changed} | {"updated_at": func.now()},
            )
        )


@dataclass(frozen=True)
class _Unit:
    id: int
    code: str
    geom_sha256: str | None
    source_area_sqkm: float | None


def _select_units(
    session: Session, bv: BoundaryVersion, codes: Sequence[str] | None
) -> list[_Unit]:
    query = (
        select(AdminUnit.id, AdminUnit.code, AdminUnit.geom_sha256, AdminUnit.source_area_sqkm)
        .where(
            AdminUnit.boundary_version_id == bv.id,
            AdminUnit.level.in_([AdminLevel.DISTRICT, AdminLevel.UPAZILA]),
        )
        .order_by(AdminUnit.code)
    )
    if codes is not None:
        query = query.where(AdminUnit.code.in_(codes))
    units = [_Unit(*row) for row in session.execute(query).all()]
    if codes is not None and (unknown := sorted(set(codes) - {u.code for u in units})):
        raise UnitProfileError(f"not a district or upazila of '{bv.code}': {', '.join(unknown)}")
    if not units:
        raise UnitProfileError(f"'{bv.code}' has no district or upazila")
    return units


def _start_runs(
    session: Session, inputs: _Inputs, bv: BoundaryVersion, parameters: dict[str, Any]
) -> dict[str, int]:
    """Record one committed `running` run per source dataset; return run ids by group."""
    code_version = f"{__version__}+{processing_code_version(_CODE_MODULES)}"
    runs = {
        group: IngestionRun(
            dataset_id=item.dataset_id,
            status=IngestionRunStatus.RUNNING,
            started_at=datetime.now(UTC),
            input_checksum_sha256=item.checksum,
            code_version=code_version,
            pipeline=PIPELINE,
            source_version=bv.code,
            parameters={**item.parameters, **parameters, "boundary_version": bv.code},
        )
        for group, item in inputs.by_group.items()
    }
    session.add_all(runs.values())
    session.commit()
    return {group: run.id for group, run in runs.items()}


def _finish_runs(
    session: Session, run_ids: Sequence[int], status: IngestionRunStatus, message: str
) -> None:
    session.execute(
        update(IngestionRun)
        .where(IngestionRun.id.in_(run_ids))
        .values(status=status, finished_at=datetime.now(UTC), message=message[:2000])
    )


def _publish(session: Session, rows: list[dict[str, Any]], run_ids: list[int], units: int) -> None:
    """Every row and the runs' success become visible together."""
    _upsert(session, rows)
    _finish_runs(session, run_ids, IngestionRunStatus.SUCCEEDED, f"{units} units")
    loaded = Counter(row["ingestion_run_id"] for row in rows)
    for run_id, count in loaded.items():
        session.execute(
            update(IngestionRun).where(IngestionRun.id == run_id).values(records_loaded=count)
        )
    session.commit()


def _area_exceptions(units: Sequence[_Unit], areas: dict[int, float]) -> list[dict[str, Any]]:
    """Units whose computed area is more than 1% away from the area the source reports."""
    found = []
    for unit in units:
        if not unit.source_area_sqkm:
            continue
        off = (areas[unit.id] / unit.source_area_sqkm - 1.0) * 100.0
        if abs(off) > AREA_TOLERANCE_PCT:
            found.append({"code": unit.code, "difference_pct": round(off, 3)})
    return found


def ingest_unit_profiles(
    session: Session,
    *,
    data_root: Path,
    boundary_version_code: str,
    actor: str,
    codes: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Compute and publish every metric. Commits its own transactions."""
    started = time.monotonic()
    bv = session.scalars(
        select(BoundaryVersion).where(BoundaryVersion.code == boundary_version_code)
    ).one_or_none()
    if bv is None:
        raise UnitProfileError(f"boundary version '{boundary_version_code}' does not exist")
    if bv.is_demo:
        raise UnitProfileError("unit profiles are not computed for demo boundaries")
    units = _select_units(session, bv, codes)
    inputs = _collect_inputs(session, bv, units, data_root)
    run_ids = _start_runs(
        session,
        inputs,
        bv,
        {"actor": actor, "codes": "all" if codes is None else sorted(codes)},
    )

    rows: list[dict[str, Any]] = []
    try:
        for index, unit in enumerate(units, start=1):
            for row in _unit_rows(session, unit.id, inputs):
                group = row.pop("group")
                row["dataset_id"] = inputs.by_group[group].dataset_id
                row["ingestion_run_id"] = run_ids[group]
                rows.append(row)
            if index % 50 == 0:
                logger.info("unit_profiles_progress %d/%d", index, len(units))
        _publish(session, rows, list(run_ids.values()), len(units))
    except BaseException as exc:
        session.rollback()
        _finish_runs(
            session,
            list(run_ids.values()),
            IngestionRunStatus.FAILED,
            f"{type(exc).__name__}: {exc}",
        )
        session.commit()
        raise

    areas = {r["admin_unit_id"]: r["value"] for r in rows if r["metric_code"] == "area_km2"}
    types = Counter(r["value_text"] or "none" for r in rows if r["metric_code"] == "landscape_type")
    return {
        "boundary_version": bv.code,
        "units": len(units),
        "rows": len(rows),
        "run_ids": run_ids,
        "landscape_types": dict(sorted(types.items())),
        "area_exceptions": _area_exceptions(units, areas),
        "wall_s": round(time.monotonic() - started, 1),
        "max_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
    }
