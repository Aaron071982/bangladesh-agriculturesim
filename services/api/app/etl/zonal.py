"""Zonal statistics for one administrative polygon at a time.

Cells count when their centre lies inside the polygon. WorldCover cells are in degrees, so each
row is weighted by cos(latitude). Parts of a unit without a classified cell are reported as
unclassified, never as zero cover.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.windows import Window
from shapely.geometry import box, mapping
from shapely.geometry.base import BaseGeometry
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.etl.heightmap import (
    TILE_WIDTH,
    _sample_bilinear,
    scheme_tile_rect,
    tiles_intersecting,
    unpack_heightmap,
)
from app.etl.worldcover import WORLDCOVER_CLASSES, WORLDCOVER_NODATA

_TO_EQUAL_AREA = Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True)
_ALIGN_TOLERANCE = 0.01  # fraction of a cell


class ZonalError(RuntimeError):
    """An input cannot give a trustworthy statistic."""


@dataclass(frozen=True)
class LandCoverResult:
    shares_pct: dict[int, float] | None  # None when no cell is classified
    unclassified_pct: float
    pixel_count: int  # cells whose centre lies inside the unit, classified or not

    @property
    def classified_pct(self) -> float:
        return 100.0 - self.unclassified_pct


def equal_area_km2(polygon: BaseGeometry) -> float:
    projected = shapely.transform(polygon, _TO_EQUAL_AREA.transform, interleaved=False)
    return float(projected.area) / 1e6


@dataclass(frozen=True)
class _Placed:
    """A raster positioned on the common grid, in whole cells."""

    source: rasterio.DatasetReader
    row: int
    col: int

    def read_into(self, out: np.ndarray, row: int, col: int) -> None:
        top, left = max(row, self.row), max(col, self.col)
        bottom = min(row + out.shape[0], self.row + self.source.height)
        right = min(col + out.shape[1], self.col + self.source.width)
        if top >= bottom or left >= right:
            return
        window = Window(left - self.col, top - self.row, right - left, bottom - top)
        out[top - row : bottom - row, left - col : right - col] = self.source.read(1, window=window)


def _place(sources: list[rasterio.DatasetReader]) -> list[_Placed]:
    first = sources[0]
    res_x, res_y = first.res
    placed: list[_Placed] = []
    for src in sources:
        if not (
            math.isclose(src.res[0], res_x, rel_tol=1e-9)
            and math.isclose(src.res[1], res_y, rel_tol=1e-9)
        ):
            raise ZonalError(f"{src.name} does not share the grid resolution of {first.name}")
        col = (src.bounds.left - first.bounds.left) / res_x
        row = (first.bounds.top - src.bounds.top) / res_y
        if max(abs(col - round(col)), abs(row - round(row))) > _ALIGN_TOLERANCE:
            raise ZonalError(f"{src.name} is not aligned to the grid of {first.name}")
        item = _Placed(src, round(row), round(col))
        for other in placed:
            if (
                item.row < other.row + other.source.height
                and other.row < item.row + src.height
                and item.col < other.col + other.source.width
                and other.col < item.col + src.width
            ):
                raise ZonalError(f"{src.name} and {other.source.name} overlap")
        placed.append(item)
    return placed


def land_cover_shares(
    polygon: BaseGeometry, rasters: Sequence[Path], *, block: int = 1024
) -> LandCoverResult:
    if not rasters:
        raise ZonalError("no land-cover raster was given")
    sources: list[rasterio.DatasetReader] = []
    try:
        for path in rasters:
            sources.append(rasterio.open(path))
        placed = _place(sources)
        res_x, res_y = sources[0].res
        origin_x, origin_y = sources[0].bounds.left, sources[0].bounds.top
        west, south, east, north = polygon.bounds
        row0 = math.floor((origin_y - north) / res_y)
        row1 = math.ceil((origin_y - south) / res_y)
        col0 = math.floor((west - origin_x) / res_x)
        col1 = math.ceil((east - origin_x) / res_x)

        weighted = np.zeros(256)
        cells = 0
        for row in range(row0, row1, block):
            height = min(block, row1 - row)
            top = origin_y - row * res_y
            # A narrow strip first: each block then handles only the outline that crosses it.
            strip = polygon.intersection(
                box(west - res_x, top - (height + 1) * res_y, east + res_x, top + res_y)
            )
            if strip.is_empty:
                continue
            centres = origin_y - (row + np.arange(height) + 0.5) * res_y
            weights = np.cos(np.radians(centres))
            for col in range(col0, col1, block):
                width = min(block, col1 - col)
                left = origin_x + col * res_x
                part = strip.intersection(
                    box(
                        left - res_x,
                        top - (height + 1) * res_y,
                        left + (width + 1) * res_x,
                        top + res_y,
                    )
                )
                if part.is_empty or part.area == 0:
                    continue
                inside = geometry_mask(
                    [mapping(part)],
                    out_shape=(height, width),
                    transform=from_origin(left, top, res_x, res_y),
                    invert=True,
                )
                if not inside.any():
                    continue
                codes = np.full((height, width), WORLDCOVER_NODATA, dtype="uint8")
                for raster in placed:
                    raster.read_into(codes, row, col)
                keys = codes.astype(np.int32) + 256 * np.arange(height, dtype=np.int32)[:, None]
                counts = np.bincount(keys[inside], minlength=256 * height).reshape(height, 256)
                cells += int(counts.sum())
                weighted += weights @ counts
    finally:
        for src in sources:
            src.close()

    illegal = [
        int(code)
        for code in np.flatnonzero(weighted)
        if int(code) not in WORLDCOVER_CLASSES and int(code) != WORLDCOVER_NODATA
    ]
    if illegal:
        raise ZonalError(f"land-cover raster holds codes outside the legend: {illegal}")
    classes = sorted(WORLDCOVER_CLASSES)
    classified = float(weighted[classes].sum())
    if classified <= 0:
        return LandCoverResult(shares_pct=None, unclassified_pct=100.0, pixel_count=cells)
    total = classified + float(weighted[WORLDCOVER_NODATA])
    return LandCoverResult(
        shares_pct={code: float(weighted[code]) / total * 100.0 for code in classes},
        unclassified_pct=float(weighted[WORLDCOVER_NODATA]) / total * 100.0,
        pixel_count=cells,
    )


@dataclass(frozen=True)
class RiverStats:
    length_km: float  # 0.0 is a measured zero: no mapped reach crosses the unit
    max_stream_order: int | None  # Strahler
    reach_count: int


# The unclipped source geometry is used: the display geometry is simplified.
_RIVER_STATS_SQL = text(
    """
    WITH unit AS (
        SELECT geom, ST_Transform(ST_Envelope(geom), 3857) AS env
        FROM admin_units WHERE id = :unit_id
    ),
    reaches AS (
        SELECT
            (vf.properties->>'ORD_STRA')::int AS stream_order,
            ST_Length(
                ST_CollectionExtract(
                    ST_Intersection(ST_Transform(vf.geom_source_3857, 4326), unit.geom), 2
                )::geography
            ) AS length_m
        FROM vector_features vf CROSS JOIN unit
        WHERE vf.feature_set_id = :fs_id AND vf.geom_source_3857 && unit.env
    )
    SELECT COALESCE(SUM(length_m), 0), MAX(stream_order), COUNT(*)
    FROM reaches WHERE length_m > 0
    """
)


def river_stats(session: Session, admin_unit_id: int, feature_set_id: int) -> RiverStats:
    """Length, highest Strahler order and number of HydroRIVERS reaches inside one unit."""
    length_m, order, count = session.execute(
        _RIVER_STATS_SQL, {"unit_id": admin_unit_id, "fs_id": feature_set_id}
    ).one()
    return RiverStats(
        length_km=float(length_m) / 1000.0, max_stream_order=order, reach_count=int(count)
    )


@dataclass(frozen=True)
class TerrainStats:
    """Approximate heights above mean sea level (EGM2008), only for fully covered units."""

    min_m: float | None
    mean_m: float | None
    max_m: float | None
    post_count: int
    coverage_pct: float


# Posts within one source pixel of the release edge were written as 0 m when they fell outside
# the raster's outermost pixel centres, so that margin does not count as covered.
_EDGE_MARGIN_DEG = 1 / 3600


def _undulation(geoid_path: Path, lons: np.ndarray, lats: np.ndarray) -> np.ndarray:
    with rasterio.open(geoid_path) as src:
        res_x, res_y = src.res
        window = (
            src.window(
                float(lons.min()) - 2 * res_x,
                float(lats.min()) - 2 * res_y,
                float(lons.max()) + 2 * res_x,
                float(lats.max()) + 2 * res_y,
            )
            .round_offsets(op="floor")
            .round_lengths(op="ceil")
            .intersection(Window(0, 0, src.width, src.height))
        )
        grid = src.read(1, window=window).astype(np.float64)
        sampled = _sample_bilinear(grid, src.window_transform(window), lons, lats)
    if not np.isfinite(sampled).all():
        raise ZonalError(f"{geoid_path.name} does not cover every terrain post")
    return sampled


def terrain_stats(polygon: BaseGeometry, release_dir: Path, geoid_path: Path) -> TerrainStats:
    """Read the release's finest posts inside the unit; the release itself is never written."""
    layer = json.loads((release_dir / "layer.json").read_text(encoding="utf-8"))
    west, south, east, north = layer["bounds"]
    covered = box(
        west + _EDGE_MARGIN_DEG,
        south + _EDGE_MARGIN_DEG,
        east - _EDGE_MARGIN_DEG,
        north - _EDGE_MARGIN_DEG,
    )
    if not covered.covers(polygon):
        # Never round a partly covered unit up to 100%.
        share = polygon.intersection(covered).area / polygon.area * 100.0
        return TerrainStats(None, None, None, 0, min(share, 99.9999))

    level = int(layer["maxzoom"])
    tiles = tiles_intersecting(polygon.bounds, level)
    x0, y0 = min(t[0] for t in tiles), min(t[2] for t in tiles)
    step = TILE_WIDTH - 1  # neighbouring tiles share their edge posts
    shape = (
        (max(t[2] for t in tiles) - y0 + 1) * step + 1,
        (max(t[0] for t in tiles) - x0 + 1) * step + 1,
    )
    heights = np.zeros(shape)
    for x, tms_y, scheme_y in tiles:
        path = release_dir / str(level) / str(x) / f"{tms_y}.terrain"
        if not path.is_file():
            raise ZonalError(f"terrain tile {level}/{x}/{tms_y} is missing from {release_dir.name}")
        row, col = (scheme_y - y0) * step, (x - x0) * step
        tile, _child = unpack_heightmap(path.read_bytes())
        heights[row : row + TILE_WIDTH, col : col + TILE_WIDTH] = tile

    left, _s, right, top = scheme_tile_rect(level, x0, y0)
    spacing = (right - left) / step
    inside = geometry_mask(
        [mapping(polygon)],
        out_shape=shape,
        transform=from_origin(left - spacing / 2, top + spacing / 2, spacing, spacing),
        invert=True,
    )
    rows, cols = np.nonzero(inside)
    if rows.size == 0:
        return TerrainStats(None, None, None, 0, 100.0)
    lats = top - rows * spacing
    above_sea = heights[rows, cols] - _undulation(geoid_path, left + cols * spacing, lats)
    return TerrainStats(
        min_m=float(above_sea.min()),
        mean_m=float(np.average(above_sea, weights=np.cos(np.radians(lats)))),
        max_m=float(above_sea.max()),
        post_count=int(rows.size),
        coverage_pct=100.0,
    )
