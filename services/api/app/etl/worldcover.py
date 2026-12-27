"""ESA WorldCover 2021 v200 acquisition and categorical processing.

Source COGs are never modified. Derived Bangladesh mosaics are written with nearest-neighbour
resampling only. Class 40 remains 'Cropland' — it is not a rice map.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.transform import array_bounds, from_origin
from rasterio.windows import Window, from_bounds
from rasterio.windows import transform as window_transform
from shapely.geometry import box, mapping, shape
from shapely.geometry.base import BaseGeometry

from app.etl.fsutil import (
    RESERVE_BYTES,
    AcquisitionError,
    assert_space,
    download_file,
    relative_to_root,
    sha256_file,
    write_checksums,
)
from app.geo.registry import WORLDCOVER_LEGEND

GRID_URL = (
    "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/esa_worldcover_grid.geojson"
)
MAP_URL = (
    "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
    "ESA_WorldCover_10m_2021_v200_{tile}_Map.tif"
)
CC_BY_URL = "https://creativecommons.org/licenses/by/4.0/legalcode.txt"
PUM_URL = (
    "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PUM_V2.0.pdf"
)
QML_URL = "https://esa-worldcover.s3.amazonaws.com/v100/2020/docs/ESAWorldCover_ColorLegend.qml"
DATA_ACCESS_URL = "https://esa-worldcover.org/en/data-access"

WORLDCOVER_CLASSES = {10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100}
WORLDCOVER_NODATA = 0
EXPECTED_CRS = "EPSG:4326"
WINDOW = 2048
OVERVIEWS = [2, 4, 8, 16, 32]


class WorldCoverError(AcquisitionError):
    """WorldCover discovery, validation or processing failed."""


@dataclass
class TileRef:
    ll_tile: str
    url: str
    bounds: tuple[float, float, float, float]


@dataclass
class CogInspection:
    path: Path
    crs: str
    width: int
    height: int
    band_count: int
    dtype: str
    nodata: float | None
    bounds: tuple[float, float, float, float]
    resolution: tuple[float, float]
    is_tiled: bool
    overviews: list[int]
    classes: list[int]


def worldcover_root(data_root: Path) -> Path:
    return data_root / "raw" / "worldcover" / "v200" / "2021"


def derived_root(data_root: Path) -> Path:
    return data_root / "processed" / "worldcover" / "v200" / "2021"


def _bbox_intersects(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> bool:
    return not (a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3])


def load_product_grid(path: Path) -> dict[str, Any]:
    data = cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))
    if data.get("type") != "FeatureCollection" or not data.get("features"):
        raise WorldCoverError(f"{path} is not a FeatureCollection with features")
    sample = data["features"][0].get("properties") or {}
    if "ll_tile" not in sample:
        raise WorldCoverError(
            f"product grid schema unexpected; properties={sorted(sample)}. "
            "Refusing to invent tile names."
        )
    return data


def tiles_intersecting(grid: dict[str, Any], clip: BaseGeometry) -> list[TileRef]:
    clip_bounds = clip.bounds
    selected: list[TileRef] = []
    for feat in grid["features"]:
        geom = shape(feat["geometry"])
        bounds = geom.bounds
        if not _bbox_intersects(bounds, clip_bounds):
            continue
        if not geom.intersects(clip):
            continue
        tile = str(feat["properties"]["ll_tile"])
        selected.append(TileRef(ll_tile=tile, url=MAP_URL.format(tile=tile), bounds=bounds))
    if not selected:
        raise WorldCoverError("no WorldCover tiles intersect the clip geometry")
    return selected


def acquire_worldcover(
    data_root: Path,
    clip: BaseGeometry,
    *,
    timeout: float = 120.0,
) -> dict[str, Any]:
    raw = worldcover_root(data_root)
    evidence = raw / "evidence"
    maps = raw / "map"
    evidence.mkdir(parents=True, exist_ok=True)
    maps.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    (evidence / "retrieved_at.txt").write_text(stamp + "\n", encoding="utf-8")

    grid_meta = download_file(GRID_URL, raw / "esa_worldcover_grid.geojson", timeout=timeout)
    grid = load_product_grid(Path(str(grid_meta["path"])))
    tiles = tiles_intersecting(grid, clip)

    evidence_files = [
        download_file(CC_BY_URL, evidence / "cc-by-4.0-legalcode.txt", timeout=timeout),
        download_file(PUM_URL, evidence / "WorldCover_PUM_V2.0.pdf", timeout=timeout),
        download_file(QML_URL, evidence / "ESAWorldCover_ColorLegend.qml", timeout=timeout),
        download_file(DATA_ACCESS_URL, evidence / "data-access.html", timeout=timeout),
    ]
    tile_metas = []
    for tile in tiles:
        dest = maps / f"ESA_WorldCover_10m_2021_v200_{tile.ll_tile}_Map.tif"
        tile_metas.append(download_file(tile.url, dest, timeout=timeout))
    write_checksums(raw, [Path(str(m["path"])) for m in tile_metas])
    write_checksums(evidence, [Path(str(m["path"])) for m in evidence_files])
    return {
        "acquired_at": stamp,
        "grid": grid_meta,
        "grid_feature_count": len(grid["features"]),
        "tiles": [
            {"ll_tile": t.ll_tile, "url": t.url, **m}
            for t, m in zip(tiles, tile_metas, strict=True)
        ],
        "evidence": evidence_files,
        "license": {
            "identifier": "CC-BY-4.0",
            "url": "https://creativecommons.org/licenses/by/4.0/",
            "evidence": str(evidence / "cc-by-4.0-legalcode.txt"),
        },
    }


def inspect_cog(path: Path) -> CogInspection:
    if not path.is_file():
        raise WorldCoverError(f"missing source file {path}")
    with rasterio.open(path) as src:
        if src.count != 1:
            raise WorldCoverError(f"{path.name} has {src.count} bands; expected 1")
        crs = src.crs.to_string() if src.crs else ""
        if "4326" not in crs and crs not in {EXPECTED_CRS, "OGC:CRS84"}:
            raise WorldCoverError(f"{path.name} CRS is {crs!r}, expected {EXPECTED_CRS}")
        nodata = src.nodata
        sample = src.read(1, window=Window(0, 0, min(256, src.width), min(256, src.height)))
        classes = sorted(
            {int(v) for v in set(sample.flatten().tolist()) if int(v) != WORLDCOVER_NODATA}
        )
        unexpected = [c for c in classes if c not in WORLDCOVER_CLASSES]
        if unexpected:
            raise WorldCoverError(
                f"{path.name} sample contains unexpected class codes {unexpected}"
            )
        return CogInspection(
            path=path,
            crs=crs or EXPECTED_CRS,
            width=src.width,
            height=src.height,
            band_count=src.count,
            dtype=str(src.dtypes[0]),
            nodata=float(nodata) if nodata is not None else None,
            bounds=(src.bounds.left, src.bounds.bottom, src.bounds.right, src.bounds.top),
            resolution=(abs(src.res[0]), abs(src.res[1])),
            is_tiled=bool(src.profile.get("tiled") or src.block_shapes),
            overviews=list(src.overviews(1)),
            classes=classes,
        )


def _open_sources(paths: list[Path]) -> list[rasterio.DatasetReader]:
    return [rasterio.open(p) for p in paths]


def process_worldcover(
    source_tifs: list[Path],
    clip: BaseGeometry,
    dest: Path,
    *,
    resampling: Resampling = Resampling.nearest,
) -> dict[str, Any]:
    if resampling is not Resampling.nearest:
        raise WorldCoverError("categorical WorldCover must use nearest-neighbour resampling")
    if not source_tifs:
        raise WorldCoverError("no source COGs to process")
    for path in source_tifs:
        inspect_cog(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    sources = _open_sources(source_tifs)
    try:
        res_x = min(abs(s.res[0]) for s in sources)
        res_y = min(abs(s.res[1]) for s in sources)
        west, south, east, north = clip.bounds
        width = max(1, round((east - west) / res_x))
        height = max(1, round((north - south) / res_y))
        transform = from_origin(west, north, res_x, res_y)
        pixel_count = width * height
        # Large mosaics keep the 2 GiB operating reserve. Tiny fixtures only need a
        # small working cushion so tests can run on a nearly full volume.
        reserve = RESERVE_BYTES if pixel_count > 50_000_000 else 64 * 1024**2
        estimated = pixel_count + 16 * 1024**2
        assert_space(dest.parent, estimated, reserve=reserve)
        profile = {
            "driver": "GTiff",
            "width": width,
            "height": height,
            "count": 1,
            "dtype": "uint8",
            "crs": "EPSG:4326",
            "transform": transform,
            "nodata": WORLDCOVER_NODATA,
            "tiled": True,
            "blockxsize": 256,
            "blockysize": 256,
            "compress": "deflate",
            "predictor": 1,
            "bigtiff": "IF_SAFER",
            "SPARSE_OK": True,
        }
        histogram: dict[int, int] = {c: 0 for c in sorted(WORLDCOVER_CLASSES)}
        histogram[WORLDCOVER_NODATA] = 0
        with rasterio.open(dest, "w", **profile) as out:
            for row in range(0, height, WINDOW):
                win_h = min(WINDOW, height - row)
                for col in range(0, width, WINDOW):
                    win_w = min(WINDOW, width - col)
                    window = Window(col, row, win_w, win_h)
                    w, s, e, n = array_bounds(win_h, win_w, window_transform(window, transform))
                    tile_box = box(w, s, e, n)
                    if not tile_box.intersects(clip):
                        continue
                    mosaic = np.zeros((win_h, win_w), dtype="uint8")
                    for src in sources:
                        src_win = from_bounds(w, s, e, n, transform=src.transform)
                        data = src.read(
                            1,
                            window=src_win,
                            out_shape=(win_h, win_w),
                            resampling=Resampling.nearest,
                            boundless=True,
                            fill_value=WORLDCOVER_NODATA,
                        )
                        mosaic = np.where(data != WORLDCOVER_NODATA, data, mosaic)
                    mask = geometry_mask(
                        [mapping(clip)],
                        out_shape=(win_h, win_w),
                        transform=window_transform(window, transform),
                        invert=True,
                    )
                    mosaic = np.where(mask, mosaic, WORLDCOVER_NODATA)
                    unexpected = (
                        set(int(v) for v in np.unique(mosaic))
                        - WORLDCOVER_CLASSES
                        - {WORLDCOVER_NODATA}
                    )
                    if unexpected:
                        raise WorldCoverError(
                            f"processing introduced unexpected class codes {sorted(unexpected)}"
                        )
                    values, counts = np.unique(mosaic, return_counts=True)
                    for value, count in zip(values.tolist(), counts.tolist(), strict=True):
                        histogram[int(value)] = histogram.get(int(value), 0) + int(count)
                    if not np.any(mosaic != WORLDCOVER_NODATA):
                        continue
                    out.write(mosaic, 1, window=window)
            out.build_overviews(OVERVIEWS, Resampling.nearest)
            out.update_tags(ns="rio_overview", resampling="nearest")
    finally:
        for src in sources:
            src.close()

    with rasterio.open(dest, "r+") as src:
        src.build_overviews(OVERVIEWS, Resampling.nearest)

    classes_present = sorted(
        int(k) for k, v in histogram.items() if k != WORLDCOVER_NODATA and v > 0
    )
    unexpected_hist = [c for c in classes_present if c not in WORLDCOVER_CLASSES]
    if unexpected_hist:
        raise WorldCoverError(f"histogram contains unexpected class codes {unexpected_hist}")
    return {
        "path": str(dest),
        "sha256": sha256_file(dest),
        "width": width,
        "height": height,
        "res_x": res_x,
        "res_y": res_y,
        "crs": "EPSG:4326",
        "nodata": WORLDCOVER_NODATA,
        "resampling": "nearest",
        "overviews": OVERVIEWS,
        "class_histogram": {str(k): v for k, v in sorted(histogram.items())},
        "classes_present": classes_present,
        "legend": WORLDCOVER_LEGEND,
        "software": {
            "rasterio": rasterio.__version__,
            "gdal": rasterio.__gdal_version__,
        },
        "processed_at": datetime.now(UTC).isoformat(),
        "input_checksums": {p.name: sha256_file(p) for p in source_tifs},
        "source_paths": [str(p) for p in source_tifs],
        "materialized": True,
    }


def write_source_mosaic_descriptor(
    source_tifs: list[Path],
    clip: BaseGeometry,
    dest: Path,
    *,
    data_root: Path | None = None,
) -> dict[str, Any]:
    """Register source COGs for on-demand tiles when a derived mosaic cannot be stored."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    histogram: dict[int, int] = {c: 0 for c in sorted(WORLDCOVER_CLASSES)}
    histogram[WORLDCOVER_NODATA] = 0
    classes: set[int] = set()
    west, south, east, north = clip.bounds
    for path in source_tifs:
        inspection = inspect_cog(path)
        classes.update(inspection.classes)
        with rasterio.open(path) as src:
            if src.overviews(1):
                sample = src.read(1, out_shape=(min(512, src.height), min(512, src.width)))
            else:
                sample = src.read(1, window=Window(0, 0, min(256, src.width), min(256, src.height)))
        values, counts = np.unique(sample, return_counts=True)
        for value, count in zip(values.tolist(), counts.tolist(), strict=True):
            histogram[int(value)] = histogram.get(int(value), 0) + int(count)
    unexpected = sorted(c for c in classes if c not in WORLDCOVER_CLASSES)
    if unexpected:
        raise WorldCoverError(f"source mosaic contains unexpected class codes {unexpected}")
    source_keys = [
        relative_to_root(p, data_root) if data_root is not None else str(p) for p in source_tifs
    ]
    payload = {
        "type": "worldcover-source-mosaic",
        "sources": source_keys,
        "crs": "EPSG:4326",
        "nodata": WORLDCOVER_NODATA,
        "resampling": "nearest",
        "clip_bounds": [west, south, east, north],
        "note": (
            "Derived 10 m COG was not materialised. Tiles are read from immutable source COGs "
            "with nearest-neighbour resampling."
        ),
    }
    dest.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    classes_present = sorted(c for c in classes if c != WORLDCOVER_NODATA)
    return {
        "path": str(dest),
        "sha256": sha256_file(dest),
        "width": None,
        "height": None,
        "res_x": 10 / 111_320,
        "res_y": 10 / 111_320,
        "crs": "EPSG:4326",
        "nodata": WORLDCOVER_NODATA,
        "resampling": "nearest",
        "overviews": [],
        "class_histogram": {str(k): v for k, v in sorted(histogram.items())},
        "classes_present": classes_present,
        "legend": WORLDCOVER_LEGEND,
        "software": {
            "rasterio": rasterio.__version__,
            "gdal": rasterio.__gdal_version__,
        },
        "processed_at": datetime.now(UTC).isoformat(),
        "input_checksums": {p.name: sha256_file(p) for p in source_tifs},
        "source_paths": source_keys,
        "materialized": False,
    }


@dataclass
class WorldCoverPaths:
    tiles: list[Path] = field(default_factory=list)
    grid: Path | None = None
    evidence_license: Path | None = None
