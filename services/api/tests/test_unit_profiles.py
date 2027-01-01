"""Zonal statistics, landscape classification and the unit-profile ingestion."""

import hashlib
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
import rasterio
from geoalchemy2.shape import from_shape, to_shape
from pyproj import Geod
from rasterio.transform import from_origin
from shapely.geometry import LineString, MultiPolygon, Polygon, box
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    AdminUnit,
    AdminUnitMetric,
    BoundaryVersion,
    Dataset,
    IngestionRun,
    Source,
    SpatialAsset,
    VectorFeature,
    VectorFeatureSet,
)
from app.db.session import get_sessionmaker
from app.domain import (
    AdminLevel,
    AssetKind,
    AssetRole,
    DataNature,
    IngestionRunStatus,
)
from app.etl import unit_profiles
from app.etl.fsutil import sha256_file
from app.etl.heightmap import write_tileset
from app.etl.hydrorivers import _to_3857
from app.etl.overlays import COPERNICUS_SLUG, HYDRORIVERS_SLUG, WORLDCOVER_SLUG
from app.etl.unit_profiles import METRIC_CODES, UnitProfileError, ingest_unit_profiles
from app.etl.worldcover import WORLDCOVER_CLASSES
from app.etl.zonal import (
    LandCoverResult,
    ZonalError,
    equal_area_km2,
    land_cover_shares,
    river_stats,
    terrain_stats,
)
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


def _unit_box(db: Session, code: str) -> tuple[AdminUnit, tuple[float, float, float, float]]:
    unit = db.scalars(select(AdminUnit).where(AdminUnit.code == code)).one()
    assert unit.geom is not None
    return unit, to_shape(unit.geom).bounds


def _rivers(db: Session, unit: AdminUnit, lines: list[tuple[LineString, int | None]]) -> int:
    fs = VectorFeatureSet(
        dataset_id=unit.boundary_version.dataset_id,
        version="test-rivers",
        geometry_type="LineString",
        feature_count=len(lines),
        is_demo=True,
    )
    db.add(fs)
    db.flush()
    for i, (line, order) in enumerate(lines):
        wkb = from_shape(_to_3857(line), srid=3857)
        db.add(
            VectorFeature(
                feature_set_id=fs.id,
                source_feature_id=str(i),
                properties={"ORD_STRA": order},
                geom_source_3857=wkb,
                geom_3857=wkb,
            )
        )
    db.flush()
    return fs.id


@pytest.mark.integration
def test_river_length_counts_only_the_part_inside(demo_loaded: Session) -> None:
    unit, (west, south, _east, north) = _unit_box(demo_loaded, "DEMO-A1")
    lat = (south + north) / 2
    geod = Geod(ellps="WGS84")
    start, _, _ = geod.fwd(west, lat, 270, 5_000)
    end, _, _ = geod.fwd(west, lat, 90, 5_000)
    outside = LineString([(west - 1, lat), (west - 0.5, lat)])
    fs_id = _rivers(demo_loaded, unit, [(LineString([(start, lat), (end, lat)]), 3), (outside, 9)])
    r = river_stats(demo_loaded, unit.id, fs_id)
    assert r.length_km == pytest.approx(5.0, rel=1e-3)
    assert r.max_stream_order == 3
    assert r.reach_count == 1


@pytest.mark.integration
def test_no_mapped_reach_is_a_measured_zero(demo_loaded: Session) -> None:
    unit, (west, south, _e, _n) = _unit_box(demo_loaded, "DEMO-A1")
    far = LineString([(west - 3, south), (west - 2, south)])
    r = river_stats(demo_loaded, unit.id, _rivers(demo_loaded, unit, [(far, 2)]))
    assert (r.length_km, r.max_stream_order, r.reach_count) == (0.0, None, 0)


BOUNDS = (92.0, 21.0, 92.2, 21.2)


def _release(
    tmp_path: Path, height: Callable[[np.ndarray, np.ndarray], np.ndarray]
) -> tuple[Path, Path]:
    """A small ellipsoidal release and a geoid grid with a constant undulation of -50 m."""
    res = 1 / 3600
    west, south, east, north = BOUNDS
    cols = round((east - west) / res) + 4
    rows = round((north - south) / res) + 4
    transform = from_origin(west - 2 * res, north + 2 * res, res, res)
    lon = west - 2 * res + (np.arange(cols) + 0.5) * res
    lat = north + 2 * res - (np.arange(rows) + 0.5) * res
    heights = height(*np.meshgrid(lon, lat))
    dest = tmp_path / "release"
    write_tileset(heights, transform, BOUNDS, dest, maxzoom=12, attribution="test")
    geoid = tmp_path / "geoid.tif"
    with rasterio.open(
        geoid,
        "w",
        driver="GTiff",
        width=48,
        height=48,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(91, 22, 1 / 24, 1 / 24),
    ) as dst:
        dst.write(np.full((48, 48), -50.0, dtype="float32"), 1)
    return dest, geoid


def _fingerprint(root: Path) -> dict[str, tuple[str, int]]:
    return {
        str(p.relative_to(root)): (
            hashlib.sha256(p.read_bytes()).hexdigest(),
            p.stat().st_mtime_ns,
        )
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_terrain_converts_to_height_above_mean_sea_level(tmp_path: Path) -> None:
    dest, geoid = _release(tmp_path, lambda lon, lat: np.full(lon.shape, 60.0))
    before = _fingerprint(dest)
    t = terrain_stats(box(92.05, 21.05, 92.15, 21.15), dest, geoid)
    assert (t.min_m, t.mean_m, t.max_m) == pytest.approx((110.0, 110.0, 110.0), abs=0.11)
    assert t.coverage_pct == 100.0
    assert _fingerprint(dest) == before


def test_terrain_posts_on_tile_edges_count_once(tmp_path: Path) -> None:
    dest, geoid = _release(tmp_path, lambda lon, lat: (lon - 92.0) * 1000)
    t = terrain_stats(box(92.05, 21.05, 92.15, 21.15), dest, geoid)
    spacing = 180 / 4096 / 64
    assert t.post_count == pytest.approx((0.1 / spacing) ** 2, rel=0.02)
    assert t.mean_m == pytest.approx(150.0, abs=0.5)
    assert t.min_m == pytest.approx(100.0, abs=1.0)
    assert t.max_m == pytest.approx(200.0, abs=1.0)


def test_partly_covered_unit_has_no_elevation(tmp_path: Path) -> None:
    dest, geoid = _release(tmp_path, lambda lon, lat: np.full(lon.shape, 60.0))
    t = terrain_stats(box(92.1, 21.05, 92.2004, 21.15), dest, geoid)
    assert 99.0 < t.coverage_pct < 100.0
    assert (t.min_m, t.mean_m, t.max_m, t.post_count) == (None, None, None, 0)
    far = terrain_stats(box(89, 23, 89.1, 23.1), dest, geoid)
    assert far.coverage_pct == 0.0
    assert far.mean_m is None


def test_missing_terrain_tile_is_an_error(tmp_path: Path) -> None:
    dest, geoid = _release(tmp_path, lambda lon, lat: np.full(lon.shape, 60.0))
    next((dest / "12").rglob("*.terrain")).unlink()
    with pytest.raises(ZonalError, match="missing"):
        terrain_stats(box(92.001, 21.001, 92.199, 21.199), dest, geoid)


# --- ingestion -------------------------------------------------------------------------------

UPAZILAS = 29  # with their district: 30 units


@pytest.fixture
def real_units(db: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Non-demo units inside a tiny synthetic data root; returns the data root."""
    root = tmp_path / "data"
    maps = root / "raw/worldcover/v200/2021/map"
    maps.mkdir(parents=True)
    codes = _grid(200, 400, 40)
    codes[:, 200:] = 10
    _tif(maps / "ESA_WorldCover_10m_2021_v200_T_Map.tif", codes, west=92, north=21.2, res=0.001)
    release, geoid = _release(tmp_path, lambda lon, lat: np.full(lon.shape, 60.0))
    (root / "processed/terrain/releases").mkdir(parents=True)
    release.rename(root / "processed/terrain/releases" / unit_profiles.TERRAIN_RELEASE)
    (root / "processed/terrain/geoid").mkdir()
    geoid.rename(root / "processed/terrain/geoid/us_nga_egm08_25.tif")
    monkeypatch.setattr(
        unit_profiles,
        "EGM2008_SHA256",
        sha256_file(root / "processed/terrain/geoid/us_nga_egm08_25.tif"),
    )

    source = Source(slug="real", name="Real", publisher="P")
    datasets = {
        slug: Dataset(slug=slug, title=slug, source=source, data_nature=DataNature.REFERENCE)
        for slug in (
            "bounds",
            WORLDCOVER_SLUG,
            HYDRORIVERS_SLUG,
            COPERNICUS_SLUG,
        )
    }
    bv = BoundaryVersion(code="real-v1", name="Real", dataset=datasets["bounds"])
    db.add_all([*datasets.values(), bv])
    db.flush()

    def unit(level: AdminLevel, code: str, shape: Polygon, parent: AdminUnit | None) -> AdminUnit:
        row = AdminUnit(
            boundary_version_id=bv.id,
            level=level,
            code=code,
            name_en=code,
            parent=parent,
            geom=from_shape(MultiPolygon([shape]), srid=4326),
            geom_sha256=hashlib.sha256(shape.wkb).hexdigest(),
            source_area_sqkm=equal_area_km2(shape),
        )
        db.add(row)
        db.flush()
        return row

    whole = box(92.01, 21.01, 92.39, 21.19)
    division = unit(AdminLevel.DIVISION, "R", whole, None)
    district = unit(AdminLevel.DISTRICT, "R01", whole, division)
    width = 0.38 / UPAZILAS
    for i in range(UPAZILAS):
        west = 92.01 + i * width
        unit(AdminLevel.UPAZILA, f"R01{i:02d}", box(west, 21.01, west + width, 21.19), district)
    fs = VectorFeatureSet(
        dataset_id=datasets[HYDRORIVERS_SLUG].id,
        version="v1-real-v1",
        geometry_type="LineString",
        feature_count=1,
        output_checksum_sha256="b" * 64,
        clip_boundary_version_id=bv.id,
    )
    db.add(fs)
    db.flush()
    line = from_shape(_to_3857(LineString([(92.0, 21.1), (92.05, 21.1)])), srid=3857)
    db.add(
        VectorFeature(
            feature_set_id=fs.id,
            source_feature_id="1",
            properties={"ORD_STRA": 4},
            geom_source_3857=line,
            geom_3857=line,
        )
    )
    layer = root / "processed/terrain/releases" / unit_profiles.TERRAIN_RELEASE / "layer.json"
    db.add(
        SpatialAsset(
            dataset_id=datasets[COPERNICUS_SLUG].id,
            version=unit_profiles.TERRAIN_RELEASE,
            kind=AssetKind.TERRAIN_TILESET,
            role=AssetRole.DEM,
            storage_key=f"processed/terrain/releases/{unit_profiles.TERRAIN_RELEASE}",
            media_type="application/json",
            size_bytes=1,
            checksum_sha256=sha256_file(layer),
            crs="EPSG:4326",
            bbox=from_shape(box(*BOUNDS), srid=4326),
            vertical_datum="WGS84 ellipsoid",
        )
    )
    db.commit()
    return root


def _run(db: Session, root: Path, **kw: object) -> dict[str, object]:
    return ingest_unit_profiles(
        db,
        data_root=root,
        boundary_version_code="real-v1",
        actor="tester",
        **kw,  # type: ignore[arg-type]
    )


Row = tuple[str, str, float | None, str | None, str | None, int]


def _rows(db: Session) -> list[Row]:
    db.expire_all()
    return [
        (code, m.metric_code, m.value, m.value_text, m.null_reason, m.ingestion_run_id)
        for m, code in db.execute(
            select(AdminUnitMetric, AdminUnit.code)
            .join(AdminUnit)
            .order_by(AdminUnit.code, AdminUnitMetric.metric_code)
        )
    ]


@pytest.mark.integration
def test_ingest_writes_every_metric_for_districts_and_upazilas(
    db: Session, real_units: Path
) -> None:
    summary = _run(db, real_units)
    assert summary["units"] == UPAZILAS + 1
    rows = _rows(db)
    assert len(rows) == (UPAZILAS + 1) * len(METRIC_CODES)
    west = {
        code: (value, text, reason)
        for unit, code, value, text, reason, _ in rows
        if unit == "R0100"
    }
    assert west["lc_40"][0] == pytest.approx(100.0)
    assert west["landscape_type"][1] == "cropland"
    assert west["max_stream_order"][0] == 4
    assert west["drainage_density_km_km2"][0] == pytest.approx(
        west["river_length_km"][0] / west["area_km2"][0]  # type: ignore[operator]
    )
    assert west["elevation_mean_m"][0] == pytest.approx(110.0, abs=0.11)
    runs = db.scalars(select(IngestionRun)).all()
    assert len(runs) == 4
    assert len({r.dataset_id for r in runs}) == 4
    for run in runs:
        assert run.pipeline == "unit_profiles"
        assert run.status is IngestionRunStatus.SUCCEEDED
        assert run.input_checksum_sha256 is not None
        assert run.code_version


@pytest.mark.integration
def test_units_without_rivers_or_terrain_explain_themselves(db: Session, real_units: Path) -> None:
    _run(db, real_units)
    last = {c: (v, reason) for u, c, v, _, reason, _ in _rows(db) if u == f"R01{UPAZILAS - 1:02d}"}
    assert last["river_length_km"] == (0.0, None)
    assert last["max_stream_order"][0] is None
    assert "no mapped" in str(last["max_stream_order"][1]).lower()
    assert last["elevation_mean_m"][0] is None
    assert "0.0%" in str(last["elevation_mean_m"][1])


@pytest.mark.integration
def test_second_run_gives_identical_values_without_duplicates(
    db: Session, real_units: Path
) -> None:
    _run(db, real_units)
    first = _rows(db)
    _run(db, real_units)
    second = _rows(db)
    assert [r[:5] for r in second] == [r[:5] for r in first]
    assert {r[5] for r in second}.isdisjoint({r[5] for r in first})


@pytest.mark.integration
def test_failure_keeps_older_rows_and_readers_never_see_a_partial_run(
    db: Session, real_units: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(db, real_units)
    before = _rows(db)
    real = land_cover_shares
    calls = 0
    seen: list[list[Row]] = []

    def failing(polygon: Polygon, rasters: list[Path]) -> LandCoverResult:
        nonlocal calls
        calls += 1
        if calls == 20:
            with get_sessionmaker()() as reader:
                seen.append(_rows(reader))
        if calls == 26:
            raise ZonalError("broken raster")
        return real(polygon, rasters)

    monkeypatch.setattr(unit_profiles, "land_cover_shares", failing)
    with pytest.raises(ZonalError, match="broken raster"):
        _run(db, real_units)
    assert seen == [before]
    assert _rows(db) == before
    statuses = db.scalars(select(IngestionRun.status).order_by(IngestionRun.id)).all()
    assert statuses == [IngestionRunStatus.SUCCEEDED] * 4 + [IngestionRunStatus.FAILED] * 4
    failed = db.scalars(select(IngestionRun).order_by(IngestionRun.id.desc())).first()
    assert failed is not None
    assert "broken raster" in str(failed.message)


@pytest.mark.integration
def test_codes_limit_the_run_and_unknown_codes_are_refused(db: Session, real_units: Path) -> None:
    _run(db, real_units, codes=["R0103"])
    assert {r[0] for r in _rows(db)} == {"R0103"}
    with pytest.raises(UnitProfileError, match="NOPE"):
        _run(db, real_units, codes=["R0103", "NOPE"])


@pytest.mark.integration
def test_demo_units_are_refused(demo_loaded: Session, tmp_path: Path) -> None:
    with pytest.raises(UnitProfileError, match="demo"):
        ingest_unit_profiles(
            demo_loaded,
            data_root=tmp_path,
            boundary_version_code="demo-grid-v1",
            actor="tester",
        )
    assert demo_loaded.scalar(select(func.count(AdminUnitMetric.id))) == 0


@pytest.mark.integration
def test_changed_terrain_release_is_refused(db: Session, real_units: Path) -> None:
    layer = real_units / "processed/terrain/releases" / unit_profiles.TERRAIN_RELEASE / "layer.json"
    layer.write_text(layer.read_text() + " ")
    with pytest.raises(UnitProfileError, match="checksum"):
        _run(db, real_units)
    assert db.scalar(select(func.count(IngestionRun.id))) == 0
