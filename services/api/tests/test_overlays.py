"""WorldCover and HydroRIVERS acquisition, processing, publication gates and tiles."""

from __future__ import annotations

import hashlib
import math
import os
import zipfile
from pathlib import Path

import mapbox_vector_tile
import numpy as np
import pytest
import rasterio
import shapefile
from fastapi.testclient import TestClient
from rasterio.transform import from_origin
from shapely import wkb
from shapely.geometry import box
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import VectorFeatureSet
from app.domain import PublicationAudience
from app.etl.fsutil import AcquisitionError, download_file, sha256_file
from app.etl.hydrorivers import filter_bangladesh_reaches, inspect_archive
from app.etl.overlays import ingest_hydrorivers, ingest_worldcover
from app.etl.worldcover import (
    WORLDCOVER_CLASSES,
    WORLDCOVER_NODATA,
    inspect_cog,
    process_worldcover,
)
from app.geo import governance
from app.geo.demo import load_demo
from app.geo.registry import get_layer
from app.main import create_app


def _lonlat_to_tile(lng: float, lat: float, z: int) -> tuple[int, int]:
    n = 2**z
    x = int((lng + 180.0) / 360.0 * n)
    lat_rad = math.radians(lat)
    y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return x, y


pytestmark = pytest.mark.integration

WGS84_PRJ = (
    'GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137,298.257223563]],'
    'PRIMEM["Greenwich",0],UNIT["Degree",0.017453292519943295]]'
)


def _settings(audience: PublicationAudience) -> Settings:
    return Settings(database_url=os.environ["DATABASE_URL"], spatial_audience=audience)


def _write_tif(path: Path, values: np.ndarray) -> None:
    h, w = values.shape
    transform = from_origin(88.0, 26.0, 0.1, 0.1)
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=h,
        width=w,
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=transform,
        nodata=WORLDCOVER_NODATA,
        tiled=True,
        compress="deflate",
    ) as dst:
        dst.write(values, 1)


def _worldcover_tree(tmp: Path) -> Path:
    raw = tmp / "raw" / "worldcover" / "v200" / "2021"
    evidence = raw / "evidence"
    evidence.mkdir(parents=True)
    (evidence / "cc-by-4.0-legalcode.txt").write_text("CC BY 4.0 fixture", encoding="utf-8")
    values = np.full((50, 50), WORLDCOVER_NODATA, dtype=np.uint8)
    values[10:20, 10:20] = 10
    values[20:30, 20:30] = 40
    values[30:40, 5:15] = 80
    values[5:10, 30:40] = 95
    _write_tif(raw / "map" / "ESA_WorldCover_10m_2021_v200_N21E087_Map.tif", values)
    return tmp


def _hydrorivers_tree(tmp: Path) -> Path:
    raw = tmp / "raw" / "hydrorivers" / "v1" / "asia"
    extracted = raw / "work"
    extracted.mkdir(parents=True)
    evidence = raw / "evidence"
    evidence.mkdir(parents=True)
    (evidence / "HydroSHEDS_TechDoc_v1_4.pdf").write_text("%PDF-1.4 fixture", encoding="utf-8")
    shp = extracted / "HydroRIVERS_v10_as.shp"
    with shapefile.Writer(str(shp), shapeType=shapefile.POLYLINE) as w:
        w.field("HYRIV_ID", "N", 18, 0)
        w.field("ORD_CLAS", "N", 4, 0)
        w.field("DIS_AV_CMS", "F", 12, 3)
        w.field("LENGTH_KM", "F", 12, 3)
        w.line([[[89.0, 23.0], [89.4, 23.2]]])
        w.record(40100001, 5, 12.5, 3.2)
        w.line([[[91.0, 24.0], [91.2, 24.1], [91.3, 24.3]]])
        w.record(40100002, 8, 80.0, 10.0)
        w.line([[[10.0, 10.0], [10.2, 10.1]]])
        w.record(40100999, 3, 1.0, 1.0)
    shp.with_suffix(".prj").write_text(WGS84_PRJ, encoding="utf-8")
    archive = raw / "HydroRIVERS_v10_as_shp.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for ext in (".shp", ".shx", ".dbf", ".prj"):
            part = shp.with_suffix(ext)
            zf.write(part, arcname=part.name)
    return tmp


def test_worldcover_preserves_class_codes_and_nearest_neighbour(tmp_path: Path) -> None:
    tree = _worldcover_tree(tmp_path)
    src = next((tree / "raw/worldcover/v200/2021/map").glob("*.tif"))
    inspect_cog(src)
    dest = tmp_path / "out.tif"
    result = process_worldcover([src], box(88.5, 21.5, 92.5, 25.5), dest)
    assert result["resampling"] == "nearest"
    present = {int(c) for c in result["classes_present"]}
    assert present <= WORLDCOVER_CLASSES
    assert {10, 40, 80, 95} <= present
    with rasterio.open(dest) as ds:
        data = ds.read(1)
    assert set(np.unique(data)).issubset(WORLDCOVER_CLASSES | {WORLDCOVER_NODATA})


def test_worldcover_rejects_unexpected_class(tmp_path: Path) -> None:
    path = tmp_path / "bad.tif"
    values = np.full((10, 10), 7, dtype=np.uint8)
    _write_tif(path, values)
    with pytest.raises(AcquisitionError):
        inspect_cog(path)


def test_hydrorivers_keeps_line_geometry_and_reach_ids(tmp_path: Path) -> None:
    tree = _hydrorivers_tree(tmp_path)
    shp = next((tree / "raw/hydrorivers/v1/asia/work").glob("*.shp"))
    clip = box(88.5, 21.5, 92.5, 25.5)
    out = filter_bangladesh_reaches(shp, clip)
    ids = {f["source_feature_id"] for f in out["features"]}
    assert ids == {"40100001", "40100002"}
    assert "40100999" not in ids
    for feat in out["features"]:
        geom = wkb.loads(feat["geom_source_wkb"])
        assert geom.geom_type in {"LineString", "MultiLineString"}
        assert geom.geom_type != "Polygon"
        assert feat["properties"]["HYRIV_ID"] in {40100001, 40100002, "40100001", "40100002"}


def test_overlay_ingest_tiles_and_public_block(
    db: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    load_demo(db, audience=PublicationAudience.INTERNAL)
    wc = _worldcover_tree(tmp_path)
    (wc / "raw/worldcover/v200/2021/evidence/cc-by-4.0-legalcode.txt").write_text(
        "x", encoding="utf-8"
    )
    _hydrorivers_tree(tmp_path)
    actor = "pytest overlay steward"
    wc_report = ingest_worldcover(
        db,
        data_root=tmp_path,
        boundary_version="demo-grid-v1",
        actor=actor,
        acquire=False,
    )
    hr_report = ingest_hydrorivers(
        db,
        data_root=tmp_path,
        boundary_version="demo-grid-v1",
        actor=actor,
        acquire=False,
    )
    db.commit()
    internal = TestClient(create_app(_settings(PublicationAudience.INTERNAL)))
    public = TestClient(create_app(_settings(PublicationAudience.PUBLIC)))
    layers = {row["slug"]: row for row in internal.get("/api/v1/spatial/layers").json()["data"]}
    assert layers["land-cover"]["available"] is True
    assert layers["rivers"]["available"] is True
    assert layers["land-cover"]["temporal_type"] == "reference_year"
    assert layers["rivers"]["temporal_type"] == "static"
    legend = internal.get("/api/v1/spatial/layers/land-cover/legend").json()["data"]
    assert any(
        item.get("value") == 40 and "Cropland" in str(item.get("label")) for item in legend["items"]
    )
    pub_layers = {row["slug"]: row for row in public.get("/api/v1/spatial/layers").json()["data"]}
    assert pub_layers["land-cover"]["available"] is False
    assert pub_layers["rivers"]["available"] is False
    version = layers["land-cover"]["publication"]["version"]
    zx, zy = _lonlat_to_tile(90.0, 23.5, 6)
    png = internal.get(f"/api/v1/spatial/raster/land-cover/{version}/6/{zx}/{zy}.png")
    assert png.status_code == 200
    assert png.headers["content-type"].startswith("image/png")
    assert png.headers["cache-control"] == "private, no-store"
    denied = public.get(f"/api/v1/spatial/raster/land-cover/{version}/6/{zx}/{zy}.png")
    assert denied.status_code == 404
    river_v = layers["rivers"]["publication"]["version"]
    rx, ry = _lonlat_to_tile(89.2, 23.1, 8)
    mvt = internal.get(f"/api/v1/spatial/tiles/rivers/{river_v}/8/{rx}/{ry}")
    assert mvt.status_code == 200
    decoded = mapbox_vector_tile.decode(mvt.content)
    assert "rivers" in decoded
    ids = {
        str(f["properties"].get("hyriv_id") or f["properties"].get("source_feature_id"))
        for f in decoded["rivers"]["features"]
    }
    assert ids & {"40100001", "40100002"}
    assert public.get(f"/api/v1/spatial/tiles/rivers/{river_v}/8/{rx}/{ry}").status_code == 404
    river_bbox = internal.get("/api/v1/spatial/layers/rivers/coverage").json()["data"]["bbox"]
    assert river_bbox is not None and len(river_bbox) == 4
    assert river_bbox[0] < river_bbox[2] and river_bbox[1] < river_bbox[3]
    assert public.get("/api/v1/spatial/layers/rivers/coverage").json()["data"]["bbox"] is None
    assert wc_report["publication_id"]
    assert hr_report["public_publication"] is False
    feature_set = db.get(VectorFeatureSet, hr_report["feature_set_id"])
    assert feature_set is not None
    with pytest.raises(governance.GovernanceError):
        governance.publish(
            db,
            get_layer(db, "rivers"),
            feature_set,
            version="should-fail-public",
            audience=PublicationAudience.PUBLIC,
            actor=actor,
        )


def test_missing_source_refuses_ingest(db: Session, tmp_path: Path) -> None:
    load_demo(db, audience=PublicationAudience.INTERNAL)
    with pytest.raises(AcquisitionError):
        ingest_worldcover(
            db,
            data_root=tmp_path,
            boundary_version="demo-grid-v1",
            actor="pytest",
            acquire=False,
        )
    assert sha256_file.__name__ == "sha256_file"


def test_missing_licence_evidence_blocks_worldcover(db: Session, tmp_path: Path) -> None:
    load_demo(db, audience=PublicationAudience.INTERNAL)
    tree = _worldcover_tree(tmp_path)
    (tree / "raw/worldcover/v200/2021/evidence/cc-by-4.0-legalcode.txt").unlink()
    with pytest.raises(AcquisitionError, match="licence evidence"):
        ingest_worldcover(
            db,
            data_root=tmp_path,
            boundary_version="demo-grid-v1",
            actor="pytest",
            acquire=False,
        )


def test_hydrorivers_archive_integrity(tmp_path: Path) -> None:
    missing = tmp_path / "missing.zip"
    with pytest.raises(AcquisitionError, match="missing source archive"):
        inspect_archive(missing)
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip")
    with pytest.raises(AcquisitionError, match="not a valid ZIP"):
        inspect_archive(bad)


def test_checksum_of_source_file(tmp_path: Path) -> None:
    dest = tmp_path / "sample.bin"
    dest.write_bytes(b"abc")
    digest = hashlib.sha256(b"abc").hexdigest()
    assert sha256_file(dest) == digest
    reused = download_file("https://example.invalid/unused", dest, expected_sha256=digest)
    assert reused["reused"] is True
    dest.write_bytes(b"abcd")
    with pytest.raises(AcquisitionError, match="SHA-256"):
        download_file("https://example.invalid/unused", dest, expected_sha256=digest)
