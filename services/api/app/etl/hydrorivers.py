"""HydroRIVERS v1 Asia acquisition and Bangladesh-intersecting import.

The original Asia archive is immutable. Clipped display geometry is never used as a routing
network. Public redistribution of derivative tiles is not granted by this pipeline.
"""

from __future__ import annotations

import itertools
import json
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import shapefile
from pyproj import CRS, Transformer
from shapely.geometry import LineString, MultiLineString, mapping
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform as shp_transform
from shapely.prepared import prep

from app.etl.fsutil import AcquisitionError, download_file, sha256_file, write_checksums

ASIA_ZIP_URL = "https://data.hydrosheds.org/file/HydroRIVERS/HydroRIVERS_v10_as_shp.zip"
TECHDOC_URL = "https://data.hydrosheds.org/file/technical-documentation/HydroRIVERS_TechDoc_v10.pdf"
LICENSE_DOC_URL = (
    "https://data.hydrosheds.org/file/technical-documentation/HydroSHEDS_TechDoc_v1_4.pdf"
)
PRODUCT_PAGE_URL = "https://www.hydrosheds.org/products/hydrorivers"
TO_3857 = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)


class HydroRiversError(AcquisitionError):
    """HydroRIVERS acquisition or processing failed."""


@dataclass
class ArchiveMember:
    name: str
    size: int


def hydrorivers_root(data_root: Path) -> Path:
    return data_root / "raw" / "hydrorivers" / "v1" / "asia"


def derived_root(data_root: Path) -> Path:
    return data_root / "processed" / "hydrorivers" / "v1"


def acquire_hydrorivers(data_root: Path, *, timeout: float = 120.0) -> dict[str, Any]:
    raw = hydrorivers_root(data_root)
    evidence = raw / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    (evidence / "retrieved_at.txt").write_text(stamp + "\n", encoding="utf-8")
    zip_meta = download_file(ASIA_ZIP_URL, raw / "HydroRIVERS_v10_as_shp.zip", timeout=timeout)
    evidence_files = [
        download_file(TECHDOC_URL, evidence / "HydroRIVERS_TechDoc_v10.pdf", timeout=timeout),
        download_file(LICENSE_DOC_URL, evidence / "HydroSHEDS_TechDoc_v1_4.pdf", timeout=timeout),
        download_file(PRODUCT_PAGE_URL, evidence / "product-page.html", timeout=timeout),
    ]
    members = inspect_archive(Path(str(zip_meta["path"])))
    write_checksums(raw, [Path(str(zip_meta["path"]))])
    write_checksums(evidence, [Path(str(m["path"])) for m in evidence_files])
    return {
        "acquired_at": stamp,
        "archive": zip_meta,
        "members": [m.__dict__ for m in members],
        "evidence": evidence_files,
        "license": {
            "identifier": "HydroSHEDS-v1",
            "url": LICENSE_DOC_URL,
            "product_page": PRODUCT_PAGE_URL,
            "note": (
                "HydroRIVERS v1 is distributed under the HydroSHEDS v1 licence agreement, "
                "not the HydroSHEDS v2 CC BY 4.0 licence. Commercial research use is described "
                "as permitted; public redistribution of derivative tiles remains blocked until "
                "legal review of customer terms."
            ),
        },
    }


def inspect_archive(zip_path: Path) -> list[ArchiveMember]:
    if not zip_path.is_file():
        raise HydroRiversError(f"missing source archive {zip_path}")
    try:
        with zipfile.ZipFile(zip_path) as zf:
            zf.testzip()
            members = [
                ArchiveMember(name=info.filename, size=info.file_size) for info in zf.infolist()
            ]
    except zipfile.BadZipFile as exc:
        raise HydroRiversError(f"archive is not a valid ZIP: {exc}") from exc
    names = {m.name.lower() for m in members}
    if not any(n.endswith(".shp") for n in names):
        raise HydroRiversError("archive contains no .shp member")
    if not any(n.endswith(".dbf") for n in names):
        raise HydroRiversError("archive contains no .dbf member")
    return members


def extract_shapefile(zip_path: Path, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(dest_dir)
    shapes = list(dest_dir.rglob("*.shp"))
    if not shapes:
        raise HydroRiversError("extraction produced no .shp")
    return shapes[0]


def read_source_schema(shp_path: Path) -> dict[str, Any]:
    with shapefile.Reader(str(shp_path)) as reader:
        fields = [(f[0], f[1], f[2], f[3]) for f in reader.fields if f[0] != "DeletionFlag"]
        names = [f[0] for f in fields]
        geom_types = {reader.shape(i).shapeType for i in range(min(reader.numRecords, 25))}
        prj = shp_path.with_suffix(".prj")
        crs_wkt = prj.read_text(encoding="utf-8") if prj.exists() else None
        crs = None
        if crs_wkt:
            crs = CRS.from_wkt(crs_wkt)
            if crs.to_epsg() not in {4326, None} and "WGS 84" not in crs.to_string():
                ellipsoid = crs.ellipsoid
                wgs84 = (
                    crs.is_geographic
                    and ellipsoid is not None
                    and abs(ellipsoid.semi_major_metre - 6378137) < 1
                )
                if not wgs84:
                    raise HydroRiversError(f"unsupported source CRS {crs.to_string()}")
        return {
            "path": str(shp_path),
            "feature_count": reader.numRecords,
            "fields": names,
            "field_defs": fields,
            "sample_shape_types": sorted(geom_types),
            "crs_wkt": crs_wkt,
            "crs_epsg": crs.to_epsg() if crs is not None else None,
        }


def _as_line(shp: shapefile.Shape) -> LineString | MultiLineString:
    if shp.shapeType not in {shapefile.POLYLINE, shapefile.POLYLINEM, shapefile.POLYLINEZ}:
        raise HydroRiversError(f"refusing non-line geometry type {shp.shapeType}")
    parts = [*list(shp.parts), len(shp.points)]
    lines: list[LineString] = []
    for start, end in itertools.pairwise(parts):
        pts = [(p[0], p[1]) for p in shp.points[start:end]]
        if len(pts) >= 2:
            lines.append(LineString(pts))
    if not lines:
        raise HydroRiversError("line geometry has no parts with ≥2 vertices")
    if len(lines) == 1:
        return lines[0]
    return MultiLineString(lines)


def _to_3857(geom: BaseGeometry) -> BaseGeometry:
    return shp_transform(lambda x, y, z=None: TO_3857.transform(x, y), geom)


def _int_prop(props: dict[str, Any], key: str) -> int | None:
    value = props.get(key)
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _min_zoom(props: dict[str, Any]) -> int:
    """Lowest map zoom at which a reach is drawn.

    HydroRIVERS v1: ORD_STRA is Strahler (higher = larger). ORD_CLAS is a classic
    order in which 1 is the main stem. ORD_FLOW is a log discharge class (1 = largest).
    """
    stra = _int_prop(props, "ORD_STRA")
    if stra is not None:
        bands = ((6, 4), (4, 6), (3, 8))
        return next((zoom for limit, zoom in bands if stra >= limit), 10)
    clas = _int_prop(props, "ORD_CLAS")
    if clas is not None:
        bands = ((2, 4), (4, 6), (6, 8))
        return next((zoom for limit, zoom in bands if clas <= limit), 10)
    flow = _int_prop(props, "ORD_FLOW")
    if flow is not None:
        bands = ((3, 4), (5, 6), (6, 8))
        return next((zoom for limit, zoom in bands if flow <= limit), 10)
    return 8


def _record_properties(names: list[str], record: Any) -> dict[str, Any]:
    props: dict[str, Any] = {}
    for name, value in zip(names, list(record), strict=False):
        if hasattr(value, "isoformat"):
            props[name] = value.isoformat()
        else:
            props[name] = value
    return props


def filter_bangladesh_reaches(
    shp_path: Path,
    clip: BaseGeometry,
    *,
    simplify_m: float = 150.0,
) -> dict[str, Any]:
    schema = read_source_schema(shp_path)
    names: list[str] = list(schema["fields"])
    if "HYRIV_ID" not in names:
        raise HydroRiversError(
            f"source schema {names} has no HYRIV_ID; refusing to invent reach identifiers"
        )
    prepared = prep(clip)
    features: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    skipped_invalid = 0
    skipped_nonline = 0
    inspected = 0
    with shapefile.Reader(str(shp_path)) as reader:
        for sr in reader.iterShapeRecords():
            inspected += 1
            try:
                geom = _as_line(sr.shape)
            except HydroRiversError:
                skipped_nonline += 1
                continue
            if not geom.is_valid:
                skipped_invalid += 1
                continue
            if not prepared.intersects(geom):
                continue
            props = _record_properties(names, sr.record)
            reach_id = str(props["HYRIV_ID"])
            source_3857 = _to_3857(geom)
            clipped = geom.intersection(clip)
            if clipped.is_empty:
                continue
            if clipped.geom_type == "GeometryCollection":
                lines = [
                    g for g in clipped.geoms if g.geom_type in {"LineString", "MultiLineString"}
                ]
                if not lines:
                    continue
                clipped = (
                    lines[0]
                    if len(lines) == 1
                    else MultiLineString(
                        [
                            g
                            for line in lines
                            for g in (line.geoms if line.geom_type == "MultiLineString" else [line])
                        ]
                    )
                )
            if clipped.geom_type not in {"LineString", "MultiLineString"}:
                skipped_nonline += 1
                continue
            display_3857 = _to_3857(clipped)
            rendered = display_3857.simplify(simplify_m, preserve_topology=True)
            if rendered.is_empty:
                rendered = display_3857
            if reach_id in seen_ids:
                raise HydroRiversError(f"duplicate HYRIV_ID {reach_id} in source")
            seen_ids.add(reach_id)
            features.append(
                {
                    "source_feature_id": reach_id,
                    "properties": {
                        **props,
                        "discharge_is_source_estimate": True,
                        "geometry_role": "clipped_display_is_not_routing_ready",
                    },
                    "min_zoom": _min_zoom(props),
                    "geom_source_wkb": source_3857.wkb,
                    "geom_display_wkb": display_3857.wkb,
                    "geom_render_wkb": rendered.wkb,
                }
            )
    return {
        "schema": schema,
        "inspected": inspected,
        "imported": len(features),
        "skipped_invalid": skipped_invalid,
        "skipped_nonline": skipped_nonline,
        "features": features,
        "clip_geojson": mapping(clip),
        "simplify_m": simplify_m,
        "note": (
            "Imported reaches keep original HYRIV_ID and attributes. geom_source is the "
            "unclipped intersecting geometry; geom_display is clipped to the processing "
            "boundary and is not validated for hydrological routing."
        ),
    }


def write_reach_id_index(features: list[dict[str, Any]], dest: Path) -> dict[str, Any]:
    """Reach identifiers only. Not a source-equivalent downloadable network."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "type": "FeatureCollection",
        "name": "hydrorivers-v1-bangladesh-reach-ids",
        "features": [
            {
                "type": "Feature",
                "id": f["source_feature_id"],
                "properties": {"HYRIV_ID": f["source_feature_id"]},
            }
            for f in features
        ],
    }
    dest.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return {"path": str(dest), "sha256": sha256_file(dest), "count": len(features)}
