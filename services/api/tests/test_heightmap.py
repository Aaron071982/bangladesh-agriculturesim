"""Cesium heightmap-1.0 encode/decode and tiling-scheme helpers."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from rasterio.transform import from_origin

from app.etl.fsutil import AcquisitionError
from app.etl.heightmap import (
    HEIGHT_OFFSET,
    HEIGHT_SCALE,
    MAX_HEIGHT_M,
    TILE_BYTES,
    _sample_bilinear,
    decode_height,
    encode_height,
    pack_heightmap,
    scheme_tile_rect,
    scheme_to_tms_y,
    tiles_intersecting,
    unpack_heightmap,
    validate_tileset,
    write_tileset,
)


def test_encode_decode_roundtrip() -> None:
    for height in (-80.0, 0.0, 37.2, 250.0, 1684.0):
        encoded = encode_height(height)
        assert 0 <= encoded <= 65535
        assert abs(decode_height(encoded) - height) <= HEIGHT_SCALE / 2 + 1e-9
    assert encode_height(HEIGHT_OFFSET) == 0
    assert decode_height(65535) == pytest.approx(MAX_HEIGHT_M)


def test_out_of_range_heights_raise_instead_of_clipping() -> None:
    with pytest.raises(AcquisitionError, match="outside"):
        encode_height(-1000.5)
    with pytest.raises(AcquisitionError, match="outside"):
        encode_height(MAX_HEIGHT_M + 1)
    grid = np.zeros((65, 65), dtype=np.float32)
    grid[3, 3] = -2000.0
    with pytest.raises(AcquisitionError, match="exceed"):
        pack_heightmap(grid, 0)
    grid[3, 3] = np.nan
    with pytest.raises(AcquisitionError, match="non-finite"):
        pack_heightmap(grid, 0)


def test_negative_ellipsoidal_heights_roundtrip() -> None:
    grid = np.full((65, 65), -52.7, dtype=np.float32)
    heights, _ = unpack_heightmap(pack_heightmap(grid, 0))
    assert np.allclose(heights, -52.7, atol=HEIGHT_SCALE / 2 + 1e-6)


def test_pack_layout_is_uint16_le_row_major_north_first() -> None:
    grid = np.zeros((65, 65), dtype=np.float32)
    grid[0, 0] = 1.0
    grid[0, 1] = 2.0
    grid[1, 0] = 3.0
    payload = pack_heightmap(grid, 0b0101)
    assert len(payload) == TILE_BYTES
    values = np.frombuffer(payload[: 65 * 65 * 2], dtype="<u2")
    assert values[0] == encode_height(1.0)
    assert values[1] == encode_height(2.0)
    assert values[65] == encode_height(3.0)
    _heights, child = unpack_heightmap(payload)
    assert child == 0b0101
    assert payload[-1] == 0


def test_bilinear_samples_pixel_centres_and_returns_nan_outside() -> None:
    array = np.arange(16, dtype=np.float64).reshape(4, 4)
    transform = from_origin(0.0, 4.0, 1.0, 1.0)
    centre = _sample_bilinear(array, transform, np.array([1.5]), np.array([2.5]))
    assert centre[0] == pytest.approx(array[1, 1])
    between = _sample_bilinear(array, transform, np.array([2.0]), np.array([2.5]))
    assert between[0] == pytest.approx((array[1, 1] + array[1, 2]) / 2)
    outside = _sample_bilinear(array, transform, np.array([10.0, 0.2]), np.array([2.0, 2.0]))
    assert np.isnan(outside).all()


def test_bandarban_extent_has_tiles_and_tms_y() -> None:
    bounds = (92.012, 21.133, 92.730, 22.401)
    tiles = tiles_intersecting(bounds, 8)
    assert tiles
    x, tms_y, scheme_y = tiles[0]
    assert tms_y == scheme_to_tms_y(8, scheme_y)
    west, south, east, north = scheme_tile_rect(8, x, scheme_y)
    assert west < east and south < north
    assert west < 93 and east > 92


def test_neighbour_rects_share_exact_edges() -> None:
    _w, _s, east, _n = scheme_tile_rect(12, 6143, 1100)
    west, _s2, _e2, _n2 = scheme_tile_rect(12, 6144, 1100)
    assert east == west
    _w, south, _e, _n = scheme_tile_rect(12, 6143, 1100)
    _w2, _s3, _e3, north = scheme_tile_rect(12, 6143, 1101)
    assert south == north


def _tiny(tmp_path: Path) -> tuple[Path, np.ndarray, object, tuple[float, float, float, float]]:
    rows, cols = np.mgrid[0:40, 0:40]
    heights = (120.0 + 3.0 * rows - 2.0 * cols - 60.0).astype(np.float32)
    transform = from_origin(92.0, 22.4, 0.02, 0.02)
    bounds = (92.1, 21.6, 92.6, 22.2)
    dest = tmp_path / "tileset"
    write_tileset(heights, transform, bounds, dest, maxzoom=6, attribution="test attribution")
    return dest, heights, transform, bounds


def test_write_and_validate_tiny_tileset(tmp_path: Path) -> None:
    dest, heights, transform, bounds = _tiny(tmp_path)
    layer = json.loads((dest / "layer.json").read_text())
    assert layer["available"][0] == [{"startX": 0, "startY": 0, "endX": 1, "endY": 0}]
    report = validate_tileset(dest, bounds, heights=heights, transform=transform)
    assert report["decoded_tiles"] == report["declared_tiles"]
    assert report["max_decode_vs_source_m"] <= HEIGHT_SCALE / 2 + 1e-6
    assert report["max_edge_delta_m"] == 0.0
    assert report["edge_pairs_checked"] > 0
    west_root, _ = unpack_heightmap((dest / "0" / "0" / "0.terrain").read_bytes())
    assert np.all(west_root == 0.0)


def test_posts_outside_the_raster_are_ellipsoid_not_edge_clamped(tmp_path: Path) -> None:
    dest, *_ = _tiny(tmp_path)
    east_root, child = unpack_heightmap((dest / "0" / "1" / "0.terrain").read_bytes())
    assert child != 0
    assert np.all(east_root == 0.0)
    (x, tms_y, scheme_y), *_rest = tiles_intersecting((92.1, 21.6, 92.6, 22.2), 4)
    tile, _ = unpack_heightmap((dest / "4" / str(x) / f"{tms_y}.terrain").read_bytes())
    west, south, east, north = scheme_tile_rect(4, x, scheme_y)
    lons, lats = np.meshgrid(np.linspace(west, east, 65), np.linspace(north, south, 65))
    inside = (lons >= 92.01) & (lons <= 92.79) & (lats >= 21.61) & (lats <= 22.39)
    assert inside.any()
    assert np.all(tile[~inside] == 0.0)
    assert np.all(tile[inside] != 0.0)


def test_release_directories_are_never_overwritten(tmp_path: Path) -> None:
    dest, heights, transform, bounds = _tiny(tmp_path)
    with pytest.raises(AcquisitionError, match="immutable"):
        write_tileset(heights, transform, bounds, dest, maxzoom=2, attribution="x")


def test_validation_detects_tampering(tmp_path: Path) -> None:
    dest, heights, transform, bounds = _tiny(tmp_path)
    tile = next(dest.glob("6/*/*.terrain"))
    payload = bytearray(tile.read_bytes())
    payload[0:2] = (65535).to_bytes(2, "little")
    tile.write_bytes(bytes(payload))
    with pytest.raises(AcquisitionError, match="differ"):
        validate_tileset(dest, bounds, heights=heights, transform=transform)


def test_validation_detects_undeclared_and_missing_tiles(tmp_path: Path) -> None:
    dest, _h, _t, bounds = _tiny(tmp_path)
    stray = dest / "6" / "1" / "1.terrain"
    stray.parent.mkdir(parents=True, exist_ok=True)
    stray.write_bytes(b"\0" * TILE_BYTES)
    with pytest.raises(AcquisitionError, match="undeclared"):
        validate_tileset(dest, bounds)
    stray.unlink()
    next(dest.glob("5/*/*.terrain")).unlink()
    with pytest.raises(AcquisitionError, match="missing"):
        validate_tileset(dest, bounds)
