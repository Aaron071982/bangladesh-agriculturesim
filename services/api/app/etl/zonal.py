"""Zonal statistics for one administrative polygon at a time.

Cells count when their centre lies inside the polygon. WorldCover cells are in degrees, so each
row is weighted by cos(latitude). Parts of a unit without a classified cell are reported as
unclassified, never as zero cover.
"""

from __future__ import annotations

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
