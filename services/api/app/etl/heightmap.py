"""Cesium heightmap-1.0 encoder used for the Bandarban pilot.

Validated against CesiumJS 1.146.0 ``CesiumTerrainProvider`` when
``layer.json`` format is ``heightmap-1.0``:

* 65x65 little-endian Uint16 posts, row 0 = north, column 0 = west; edge posts lie on
  the tile boundary so neighbouring tiles share identical edge values
* ``height = encoded * (1/5) + (-1000)``  ⇒  ``encoded = (h + 1000) * 5``; representable
  range -1000 m .. 12107 m in 0.2 m steps. Out-of-range heights are an error, not clipped.
* child-tile mask (SW=1, SE=2, NW=4, NE=8)
* 1-byte water mask (0 = land)
* TMS y in file paths and in ``available`` (Cesium always treats ``available`` as TMS)
* Geographic tiling: 2x1 tiles at level 0, y=0 is north in the tiling scheme. Both
  level-0 tiles are written so Cesium can resolve every root tile.

Posts outside the processed raster extent are written as 0 m (the WGS84 ellipsoid), the
same surface as the ellipsoid fallback. No elevation is extrapolated beyond the clip.

Quantized-mesh remains the intended production format. Cesium Terrain Builder was
not installed (AGPL, unpinned). Cesium ion is rejected.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from app.etl.fsutil import AcquisitionError, sha256_file

TILE_WIDTH = 65
HEIGHT_SCALE = 1.0 / 5.0
HEIGHT_OFFSET = -1000.0
CHILD_SW = 1
CHILD_SE = 2
CHILD_NW = 4
CHILD_NE = 8
GENERATOR = {
    "name": "bdtwin-heightmap",
    "version": "1.0.0",
    "format": "heightmap-1.0",
    "license": "Same repository license; consumes CesiumJS 1.146.0 (Apache-2.0)",
    "cesiumjs": "1.146.0",
    "why": (
        "Pinned in-process heightmap-1.0 encoder whose decode matches CesiumJS 1.146 "
        "HeightmapTessellator (heightScale=1/5, heightOffset=-1000). Cesium Terrain "
        "Builder / quantized-mesh is the intended production path but is not installed "
        "(AGPL, no pinned digest). Cesium ion is rejected."
    ),
}


MIN_HEIGHT_M = HEIGHT_OFFSET
MAX_HEIGHT_M = 65535 * HEIGHT_SCALE + HEIGHT_OFFSET
OUTSIDE_HEIGHT_M = 0.0


def encode_height(height_m: float) -> int:
    encoded = int(round((float(height_m) - HEIGHT_OFFSET) / HEIGHT_SCALE))
    if not 0 <= encoded <= 65535:
        raise AcquisitionError(
            f"height {height_m} m is outside the heightmap-1.0 range "
            f"{MIN_HEIGHT_M}..{MAX_HEIGHT_M} m"
        )
    return encoded


def encode_heights(heights: np.ndarray) -> np.ndarray:
    if not np.isfinite(heights).all():
        raise AcquisitionError("heightmap posts contain non-finite heights")
    encoded = np.rint((heights.astype(np.float64) - HEIGHT_OFFSET) / HEIGHT_SCALE)
    if encoded.min() < 0 or encoded.max() > 65535:
        raise AcquisitionError(
            f"heights {float(heights.min()):.2f}..{float(heights.max()):.2f} m exceed the "
            f"heightmap-1.0 range {MIN_HEIGHT_M}..{MAX_HEIGHT_M} m"
        )
    return encoded.astype("<u2")


def decode_height(encoded: int) -> float:
    return float(encoded) * HEIGHT_SCALE + HEIGHT_OFFSET


def x_tiles(level: int) -> int:
    return 2 << level


def y_tiles(level: int) -> int:
    return 1 << level


def scheme_tile_rect(level: int, x: int, scheme_y: int) -> tuple[float, float, float, float]:
    """Return (west, south, east, north) for GeographicTilingScheme y=0 north."""
    dx = 360.0 / x_tiles(level)
    dy = 180.0 / y_tiles(level)
    west = -180.0 + x * dx
    east = -180.0 + (x + 1) * dx
    north = 90.0 - scheme_y * dy
    south = 90.0 - (scheme_y + 1) * dy
    return west, south, east, north


def scheme_to_tms_y(level: int, scheme_y: int) -> int:
    return y_tiles(level) - scheme_y - 1


def tms_to_scheme_y(level: int, tms_y: int) -> int:
    return y_tiles(level) - tms_y - 1


def tiles_intersecting(
    bounds: tuple[float, float, float, float], level: int
) -> list[tuple[int, int, int]]:
    west, south, east, north = bounds
    dx = 360.0 / x_tiles(level)
    dy = 180.0 / y_tiles(level)
    x0 = max(0, int(math.floor((west + 180.0) / dx)))
    x1 = min(x_tiles(level) - 1, int(math.floor((east - 1e-12 + 180.0) / dx)))
    scheme_y0 = max(0, int(math.floor((90.0 - north) / dy)))
    scheme_y1 = min(y_tiles(level) - 1, int(math.floor((90.0 - south - 1e-12) / dy)))
    out: list[tuple[int, int, int]] = []
    for x in range(x0, x1 + 1):
        for scheme_y in range(scheme_y0, scheme_y1 + 1):
            out.append((x, scheme_to_tms_y(level, scheme_y), scheme_y))
    return out


def pack_heightmap(heights: np.ndarray, child_mask: int) -> bytes:
    if heights.shape != (TILE_WIDTH, TILE_WIDTH):
        raise AcquisitionError(f"heightmap must be {TILE_WIDTH}x{TILE_WIDTH}, got {heights.shape}")
    body = encode_heights(heights).tobytes()
    return body + bytes((child_mask & 0xFF, 0))


def unpack_heightmap(payload: bytes) -> tuple[np.ndarray, int]:
    expected = TILE_WIDTH * TILE_WIDTH * 2
    if len(payload) < expected + 1:
        raise AcquisitionError(f"terrain tile is {len(payload)} bytes; expected ≥ {expected + 1}")
    encoded = np.frombuffer(payload[:expected], dtype="<u2").reshape(TILE_WIDTH, TILE_WIDTH)
    heights = encoded.astype(np.float64) * HEIGHT_SCALE + HEIGHT_OFFSET
    child = payload[expected]
    return heights, child


def _sample_bilinear(
    array: np.ndarray,
    transform: Any,
    xs: np.ndarray,
    ys: np.ndarray,
) -> np.ndarray:
    """Bilinear sample between pixel centres; NaN outside the centre-to-centre hull.

    ``transform`` is the corner-based affine rasterio exposes (PixelIsPoint sources are
    shifted by half a pixel on read), so pixel (r, c) is centred at (r + 0.5, c + 0.5).
    """
    inv = ~transform
    cols = inv.a * xs + inv.b * ys + inv.c - 0.5
    rows = inv.d * xs + inv.e * ys + inv.f - 0.5
    height, width = array.shape
    eps = 1e-9
    inside = (
        (rows >= -eps) & (rows <= height - 1 + eps) & (cols >= -eps) & (cols <= width - 1 + eps)
    )
    rows = np.clip(rows, 0, height - 1)
    cols = np.clip(cols, 0, width - 1)
    r0 = np.minimum(np.floor(rows).astype(int), height - 2)
    c0 = np.minimum(np.floor(cols).astype(int), width - 2)
    r1 = r0 + 1
    c1 = c0 + 1
    dr = rows - r0
    dc = cols - c0
    v00 = array[r0, c0]
    v10 = array[r1, c0]
    v01 = array[r0, c1]
    v11 = array[r1, c1]
    out = v00 * (1 - dr) * (1 - dc) + v01 * (1 - dr) * dc + v10 * dr * (1 - dc) + v11 * dr * dc
    return np.where(inside, out, np.nan)


def tile_posts(level: int, x: int, scheme_y: int) -> tuple[np.ndarray, np.ndarray]:
    west, south, east, north = scheme_tile_rect(level, x, scheme_y)
    xs = np.linspace(west, east, TILE_WIDTH)
    ys = np.linspace(north, south, TILE_WIDTH)
    return np.meshgrid(xs, ys)


def sample_tile(
    heights: np.ndarray, transform: Any, level: int, x: int, scheme_y: int
) -> tuple[np.ndarray, int]:
    """Posts for one tile and how many came from the raster (the rest are 0 m)."""
    grid_x, grid_y = tile_posts(level, x, scheme_y)
    sampled = _sample_bilinear(heights, transform, grid_x, grid_y)
    inside = int(np.isfinite(sampled).sum())
    return np.where(np.isfinite(sampled), sampled, OUTSIDE_HEIGHT_M), inside


def _child_mask(
    level: int,
    x: int,
    scheme_y: int,
    available: set[tuple[int, int, int]],
    maxzoom: int,
) -> int:
    if level >= maxzoom:
        return 0
    mask = 0
    children = (
        (x * 2, scheme_y * 2 + 1, CHILD_SW),
        (x * 2 + 1, scheme_y * 2 + 1, CHILD_SE),
        (x * 2, scheme_y * 2, CHILD_NW),
        (x * 2 + 1, scheme_y * 2, CHILD_NE),
    )
    for cx, cy, bit in children:
        tms_y = scheme_to_tms_y(level + 1, cy)
        if (level + 1, cx, tms_y) in available:
            mask |= bit
    return mask


def write_tileset(
    heights: np.ndarray,
    transform: Any,
    bounds: tuple[float, float, float, float],
    dest: Path,
    *,
    maxzoom: int = 12,
    attribution: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if dest.exists():
        raise AcquisitionError(f"release directory {dest} already exists; releases are immutable")
    dest.mkdir(parents=True)
    available_set: set[tuple[int, int, int]] = set()
    per_level: list[list[tuple[int, int, int]]] = []
    for level in range(maxzoom + 1):
        if level == 0:
            tiles = [(x, scheme_to_tms_y(0, 0), 0) for x in range(x_tiles(0))]
        else:
            tiles = tiles_intersecting(bounds, level)
        per_level.append(tiles)
        for x, tms_y, _scheme_y in tiles:
            available_set.add((level, x, tms_y))

    tile_count = 0
    height_min = float("inf")
    height_max = float("-inf")
    for level, tiles in enumerate(per_level):
        for x, tms_y, scheme_y in tiles:
            sampled, _inside = sample_tile(heights, transform, level, x, scheme_y)
            child = _child_mask(level, x, scheme_y, available_set, maxzoom)
            payload = pack_heightmap(sampled, child)
            tile_dir = dest / str(level) / str(x)
            tile_dir.mkdir(parents=True, exist_ok=True)
            (tile_dir / f"{tms_y}.terrain").write_bytes(payload)
            tile_count += 1
            height_min = min(height_min, float(np.min(sampled)))
            height_max = max(height_max, float(np.max(sampled)))

    available_json: list[list[dict[str, int]]] = []
    for _level, tiles in enumerate(per_level):
        if not tiles:
            available_json.append([])
            continue
        xs = [t[0] for t in tiles]
        ys = [t[1] for t in tiles]
        available_json.append(
            [{"startX": min(xs), "startY": min(ys), "endX": max(xs), "endY": max(ys)}]
        )

    west, south, east, north = bounds
    layer = {
        "tilejson": "2.1.0",
        "name": "bdtwin-bandarban-copernicus-glo30",
        "description": (
            "Bandarban pilot heightmap from Copernicus DEM GLO-30 2024_1 after EGM2008→ellipsoid "
            "conversion. Visualisation only. Not survey-grade, flood, irrigation, or bathymetry."
        ),
        "version": "1.0.0",
        "format": "heightmap-1.0",
        "attribution": attribution,
        "scheme": "tms",
        "tiles": ["{z}/{x}/{y}.terrain"],
        "projection": "EPSG:4326",
        "minzoom": 0,
        "maxzoom": maxzoom,
        "bounds": [west, south, east, north],
        "available": available_json,
        "metadata": {
            "vertical_datum": "WGS84 ellipsoid (EGM2008 + N)",
            "source_vertical_datum": "EGM2008 / EPSG:3855",
            "generator": GENERATOR,
            **(extra or {}),
        },
    }
    layer_path = dest / "layer.json"
    layer_path.write_text(json.dumps(layer, indent=2), encoding="utf-8")
    return {
        "dest": str(dest),
        "tile_count": tile_count,
        "bytes": _du(dest),
        "layer_sha256": sha256_file(layer_path),
        "min_height_m": height_min if tile_count else None,
        "max_height_m": height_max if tile_count else None,
        "maxzoom": maxzoom,
        "generator": GENERATOR,
    }


TILE_BYTES = TILE_WIDTH * TILE_WIDTH * 2 + 2
QUANTIZATION_TOLERANCE_M = HEIGHT_SCALE / 2 + 1e-6


def declared_tiles(layer: dict[str, Any]) -> set[tuple[int, int, int]]:
    out: set[tuple[int, int, int]] = set()
    for level, ranges in enumerate(layer.get("available") or []):
        for item in ranges:
            for x in range(int(item["startX"]), int(item["endX"]) + 1):
                for y in range(int(item["startY"]), int(item["endY"]) + 1):
                    out.add((level, x, y))
    return out


def validate_tileset(
    dest: Path,
    bounds: tuple[float, float, float, float],
    *,
    heights: np.ndarray | None = None,
    transform: Any | None = None,
) -> dict[str, Any]:
    """Structural and decode QA over every tile.

    Fails on: wrong format/scheme, bounds not covering the clip, a declared tile missing,
    an undeclared tile on disk, a tile of the wrong size, a missing parent, a child mask
    that disagrees with ``available``, an incomplete level 0, a shared edge that differs
    between neighbours, or (when ``heights``/``transform`` are given) any decoded post
    further than half a quantization step from the re-sampled source.
    """
    layer_path = dest / "layer.json"
    if not layer_path.is_file():
        raise AcquisitionError(f"missing {layer_path}")
    layer = json.loads(layer_path.read_text(encoding="utf-8"))
    if layer.get("format") != "heightmap-1.0":
        raise AcquisitionError(f"unexpected terrain format {layer.get('format')!r}")
    if layer.get("scheme") != "tms":
        raise AcquisitionError(f"unexpected scheme {layer.get('scheme')!r}")
    if layer.get("tiles") != ["{z}/{x}/{y}.terrain"]:
        raise AcquisitionError(f"unexpected tile template {layer.get('tiles')!r}")
    west, south, east, north = bounds
    layer_bounds = layer.get("bounds") or [None, None, None, None]
    if (
        layer_bounds[0] is None
        or layer_bounds[0] > west + 1e-4
        or layer_bounds[2] < east - 1e-4
        or layer_bounds[1] > south + 1e-4
        or layer_bounds[3] < north - 1e-4
    ):
        raise AcquisitionError(
            f"layer.json bounds {layer_bounds} do not cover processing extent {bounds}"
        )

    declared = declared_tiles(layer)
    on_disk = {
        (int(p.parts[-3]), int(p.parts[-2]), int(p.stem)) for p in dest.glob("*/*/*.terrain")
    }
    if missing := sorted(declared - on_disk):
        raise AcquisitionError(f"{len(missing)} declared tiles missing, e.g. {missing[:3]}")
    if extra := sorted(on_disk - declared):
        raise AcquisitionError(f"{len(extra)} undeclared tiles on disk, e.g. {extra[:3]}")
    if {(0, 0, 0), (0, 1, 0)} - declared:
        raise AcquisitionError("level 0 must declare both geographic root tiles")
    maxzoom = int(layer.get("maxzoom", 0))

    decoded: dict[tuple[int, int, int], np.ndarray] = {}
    max_resample_error = 0.0
    resample_posts = 0
    outside_posts = 0
    per_level: dict[int, dict[str, Any]] = {}
    for key in sorted(declared):
        level, x, tms_y = key
        tile = dest / str(level) / str(x) / f"{tms_y}.terrain"
        payload = tile.read_bytes()
        if len(payload) != TILE_BYTES:
            raise AcquisitionError(f"{tile} is {len(payload)} bytes; expected {TILE_BYTES}")
        tile_heights, child = unpack_heightmap(payload)
        scheme_y = tms_to_scheme_y(level, tms_y)
        expected_child = _child_mask(level, x, scheme_y, declared, maxzoom)
        if child != expected_child:
            raise AcquisitionError(f"{key} child mask {child} != expected {expected_child}")
        if level > 0 and (level - 1, x // 2, tms_y // 2) not in declared:
            raise AcquisitionError(f"{key} has no declared parent")
        if heights is not None and transform is not None:
            expected, inside = sample_tile(heights, transform, level, x, scheme_y)
            error = float(np.max(np.abs(tile_heights - expected)))
            if error > QUANTIZATION_TOLERANCE_M:
                raise AcquisitionError(
                    f"{key} decoded heights differ from source by {error:.3f} m "
                    f"(limit {QUANTIZATION_TOLERANCE_M:.3f} m)"
                )
            max_resample_error = max(max_resample_error, error)
            resample_posts += inside
            outside_posts += TILE_WIDTH * TILE_WIDTH - inside
        decoded[key] = tile_heights
        stats = per_level.setdefault(
            level, {"tiles": 0, "min_m": float("inf"), "max_m": float("-inf")}
        )
        stats["tiles"] += 1
        stats["min_m"] = min(stats["min_m"], float(tile_heights.min()))
        stats["max_m"] = max(stats["max_m"], float(tile_heights.max()))

    edge_pairs = 0
    max_edge_delta = 0.0
    for (level, x, tms_y), tile_heights in decoded.items():
        east_key = (level, (x + 1) % x_tiles(level), tms_y)
        if east_key in decoded and east_key != (level, x, tms_y):
            delta = float(np.max(np.abs(tile_heights[:, -1] - decoded[east_key][:, 0])))
            max_edge_delta = max(max_edge_delta, delta)
            edge_pairs += 1
        south_key = (level, x, tms_y - 1)
        if south_key in decoded:
            delta = float(np.max(np.abs(tile_heights[-1, :] - decoded[south_key][0, :])))
            max_edge_delta = max(max_edge_delta, delta)
            edge_pairs += 1
    if max_edge_delta > 0.0:
        raise AcquisitionError(f"neighbouring tile edges differ by up to {max_edge_delta:.3f} m")

    return {
        "format": layer["format"],
        "decoded_tiles": len(decoded),
        "declared_tiles": len(declared),
        "per_level": per_level,
        "edge_pairs_checked": edge_pairs,
        "max_edge_delta_m": max_edge_delta,
        "resample_check": heights is not None,
        "max_decode_vs_source_m": max_resample_error,
        "decode_tolerance_m": QUANTIZATION_TOLERANCE_M,
        "posts_from_raster": resample_posts,
        "posts_outside_raster_ellipsoid": outside_posts,
    }


def _du(path: Path) -> int:
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            total += item.stat().st_size
    return total
