"""Zonal statistics, landscape classification and the unit-profile ingestion."""

from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import MultiPolygon, Polygon, box

from app.etl.worldcover import WORLDCOVER_CLASSES
from app.etl.zonal import LandCoverResult, ZonalError, equal_area_km2, land_cover_shares
from app.geo.landscape import LandscapeType, classify_landscape


def _tif(path: Path, data: np.ndarray, *, west: float, north: float, res: float) -> Path:
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=data.shape[1],
        height=data.shape[0],
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=from_origin(west, north, res, res),
        nodata=0,
    ) as dst:
        dst.write(data.astype("uint8"), 1)
    return path


def _grid(rows: int, cols: int, code: int) -> np.ndarray:
    return np.full((rows, cols), code, dtype="uint8")


def test_known_class_counts(tmp_path: Path) -> None:
    data = _grid(10, 10, 40)
    data[:, 6:] = 80
    tif = _tif(tmp_path / "a.tif", data, west=0, north=0.005, res=0.001)
    r = land_cover_shares(box(0, -0.005, 0.01, 0.005), [tif])
    assert r.shares_pct is not None
    assert r.shares_pct[40] == pytest.approx(60.0, abs=1e-3)
    assert r.shares_pct[80] == pytest.approx(40.0, abs=1e-3)
    assert set(r.shares_pct) == WORLDCOVER_CLASSES
    assert r.shares_pct[10] == 0.0
    assert r.unclassified_pct == pytest.approx(0.0)
    assert r.pixel_count == 100


@pytest.mark.parametrize("block", [3, 7, 1024])
def test_block_size_does_not_change_the_result(tmp_path: Path, block: int) -> None:
    rng = np.random.default_rng(1)
    data = rng.choice([0, 10, 40, 80], size=(20, 20)).astype("uint8")
    tif = _tif(tmp_path / "a.tif", data, west=0, north=0.02, res=0.001)
    unit = Polygon([(0.001, 0.0012), (0.0188, 0.004), (0.011, 0.0193)])
    expected = land_cover_shares(unit, [tif])
    actual = land_cover_shares(unit, [tif], block=block)
    assert actual.pixel_count == expected.pixel_count
    assert actual.shares_pct == pytest.approx(expected.shares_pct)
    assert actual.unclassified_pct == pytest.approx(expected.unclassified_pct)


def test_latitude_weighting(tmp_path: Path) -> None:
    data = np.array([[40], [80]], dtype="uint8")  # row centres at 60 N and the equator
    tif = _tif(tmp_path / "a.tif", data, west=0, north=90, res=60)
    r = land_cover_shares(box(0, -30, 60, 90), [tif])
    assert r.shares_pct is not None
    assert r.shares_pct[40] == pytest.approx(33.33, abs=0.1)
    assert r.shares_pct[80] == pytest.approx(66.67, abs=0.1)


def test_polygon_spanning_two_rasters_counts_each_pixel_once(tmp_path: Path) -> None:
    left = _tif(tmp_path / "l.tif", _grid(10, 10, 40), west=0, north=0.005, res=0.001)
    right = _tif(tmp_path / "r.tif", _grid(10, 10, 10), west=0.01, north=0.005, res=0.001)
    r = land_cover_shares(box(0.005, -0.005, 0.02, 0.005), [left, right], block=4)
    assert r.pixel_count == 150
    assert r.shares_pct is not None
    assert r.shares_pct[40] == pytest.approx(100 / 3, abs=1e-3)
    assert r.shares_pct[10] == pytest.approx(200 / 3, abs=1e-3)


def test_overlapping_or_misaligned_rasters_are_refused(tmp_path: Path) -> None:
    a = _tif(tmp_path / "a.tif", _grid(10, 10, 40), west=0, north=0.005, res=0.001)
    b = _tif(tmp_path / "b.tif", _grid(10, 10, 40), west=0.005, north=0.005, res=0.001)
    c = _tif(tmp_path / "c.tif", _grid(10, 10, 40), west=0.0104, north=0.005, res=0.001)
    unit = box(0, -0.005, 0.01, 0.005)
    with pytest.raises(ZonalError, match="overlap"):
        land_cover_shares(unit, [a, b])
    with pytest.raises(ZonalError, match="grid"):
        land_cover_shares(unit, [a, c])
    with pytest.raises(ZonalError, match="no land-cover raster"):
        land_cover_shares(unit, [])


def test_island_hole_and_nodata_total_100(tmp_path: Path) -> None:
    data = _grid(20, 20, 40)
    data[:3, :] = 0
    data[:, 15:] = 95
    tif = _tif(tmp_path / "a.tif", data, west=0, north=0.02, res=0.001)
    mainland = Polygon(
        box(0, 0, 0.012, 0.02).exterior.coords,
        [box(0.004, 0.004, 0.008, 0.008).exterior.coords],
    )
    offshore = box(0.018, 0.001, 0.025, 0.006)  # partly outside the raster
    r = land_cover_shares(MultiPolygon([mainland, offshore]), [tif])
    assert r.shares_pct is not None
    assert r.unclassified_pct > 0
    assert sum(r.shares_pct.values()) + r.unclassified_pct == pytest.approx(100.0)


def test_hole_cells_are_not_counted(tmp_path: Path) -> None:
    data = _grid(10, 10, 40)
    data[3:7, 3:7] = 80  # exactly the hole
    data[0, :] = 0
    tif = _tif(tmp_path / "a.tif", data, west=0, north=0.005, res=0.001)
    unit = Polygon(
        box(0, -0.005, 0.01, 0.005).exterior.coords,
        [box(0.003, -0.002, 0.007, 0.002).exterior.coords],
    )
    r = land_cover_shares(unit, [tif])
    assert r.pixel_count == 84
    assert r.shares_pct is not None
    assert r.shares_pct[80] == 0.0
    assert r.shares_pct[40] == pytest.approx(74 / 84 * 100, abs=1e-3)
    assert r.unclassified_pct == pytest.approx(10 / 84 * 100, abs=1e-3)


@pytest.mark.parametrize("unit", [box(0, -0.005, 0.01, 0.005), box(5, 5, 5.01, 5.01)])
def test_no_classified_cells_has_no_shares_and_no_type(tmp_path: Path, unit: Polygon) -> None:
    tif = _tif(tmp_path / "a.tif", _grid(10, 10, 0), west=0, north=0.005, res=0.001)
    r = land_cover_shares(unit, [tif])
    assert r.shares_pct is None
    assert r.unclassified_pct == 100.0
    kind, reason = classify_landscape(r)
    assert kind is None
    assert reason


def test_illegal_class_code_raises(tmp_path: Path) -> None:
    data = _grid(10, 10, 40)
    data[5, 5] = 37
    tif = _tif(tmp_path / "a.tif", data, west=0, north=0.005, res=0.001)
    with pytest.raises(ZonalError, match="37"):
        land_cover_shares(box(0, -0.005, 0.01, 0.005), [tif])


def test_equal_area_matches_a_known_cell() -> None:
    # One degree cell at the equator on WGS84 is about 12,309 km2.
    assert equal_area_km2(box(90, 0, 91, 1)) == pytest.approx(12_308.0, rel=1e-3)
    hole = Polygon(box(90, 0, 91, 1).exterior.coords, [box(90, 0, 90.5, 1).exterior.coords])
    assert equal_area_km2(hole) == pytest.approx(6_154.0, rel=1e-3)


def _result(unclassified: float = 0.0, **shares: float) -> LandCoverResult:
    full = {code: 0.0 for code in WORLDCOVER_CLASSES}
    full.update({int(k[1:]): v for k, v in shares.items()})
    return LandCoverResult(shares_pct=full, unclassified_pct=unclassified, pixel_count=1000)


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (_result(c95=10.0, c40=90.0), LandscapeType.MANGROVE),  # mangrove beats cropland
        (_result(c95=9.99, c40=90.01), LandscapeType.CROPLAND),
        (_result(c50=25.0, c40=75.0), LandscapeType.BUILT_UP),
        (_result(c50=24.99, c40=75.01), LandscapeType.CROPLAND),
        (_result(c80=20.0, c90=10.0, c40=70.0), LandscapeType.WATER_WETLAND),
        (_result(c80=20.0, c90=9.99, c40=70.01), LandscapeType.CROPLAND),
        (_result(c10=50.0, c40=50.0), LandscapeType.TREE_COVER),
        (_result(c10=49.99, c40=50.01), LandscapeType.CROPLAND),
        (_result(c10=49.99, c40=49.99, c30=0.02), LandscapeType.MIXED),
    ],
)
def test_rule_order_and_boundaries(result: LandCoverResult, expected: LandscapeType) -> None:
    assert classify_landscape(result) == (expected, None)


def test_low_coverage_has_shares_but_no_type() -> None:
    kind, reason = classify_landscape(_result(unclassified=10.1, c40=89.9))
    assert kind is None
    assert reason is not None
    assert "89.9%" in reason
    assert classify_landscape(_result(unclassified=10.0, c40=90.0))[0] is LandscapeType.CROPLAND
