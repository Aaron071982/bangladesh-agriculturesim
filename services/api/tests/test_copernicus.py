"""Copernicus DEM catalogue parsing, credential gates and public terrain denial."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from shapely.geometry import box
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain import PublicationAudience, QualityStatus
from app.etl.copernicus import (
    LICENSE_NAME,
    PRODUCT_TYPE,
    CopernicusProduct,
    acquire_copernicus,
    enumerate_catalogue,
    latest_by_grid,
    parse_product,
    unique_grid_ids,
)
from app.etl.fsutil import AcquisitionError, assert_space
from app.etl.terrain import process_terrain_preview
from app.etl.volume import VolumeError
from app.geo.demo import load_demo
from app.main import create_app

SAMPLE_PRODUCT = {
    "Id": "8e23a810-c6c3-46f1-bb43-e38febff4a9d",
    "Name": "DEM1_SAR_DGE_30_example.DEM",
    "ContentLength": 109611092,
    "Checksum": [{"Algorithm": "MD5", "Value": "Aa" * 16}],
    "GeoFootprint": {
        "type": "Polygon",
        "coordinates": [[[90.0, 25.0], [91.0, 25.0], [91.0, 26.0], [90.0, 26.0], [90.0, 25.0]]],
    },
    "Attributes": [
        {"Name": "gridId", "Value": "N25_E090"},
        {"Name": "dataset", "Value": "COP-DEM_GLO-30-DGED/2022_1"},
        {"Name": "productType", "Value": PRODUCT_TYPE},
        {"Name": "datasetFull", "Value": "COP-DEM_GLO-30-DGED"},
    ],
}


def _settings(audience: PublicationAudience) -> Settings:
    return Settings(database_url=os.environ["DATABASE_URL"], spatial_audience=audience)


def test_parse_official_product_fields() -> None:
    product = parse_product(SAMPLE_PRODUCT)
    assert isinstance(product, CopernicusProduct)
    assert product.product_id == "8e23a810-c6c3-46f1-bb43-e38febff4a9d"
    assert product.grid_id == "N25_E090"
    assert product.edition == "2022_1"
    assert product.west == 90.0
    assert product.north == 26.0
    assert unique_grid_ids([product]) == ["N25_E090"]
    older = CopernicusProduct(
        product_id="old",
        name="old",
        grid_id="N25_E090",
        content_length=1,
        dataset="COP-DEM_GLO-30-DGED/2019_1",
        edition="2019_1",
        checksum=None,
        checksum_algorithm=None,
        west=90.0,
        south=25.0,
        east=91.0,
        north=26.0,
    )
    assert latest_by_grid([older, product])[0].edition == "2022_1"


def test_catalogue_truncation_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Response:
        status_code = 200

        def json(self) -> dict[str, object]:
            return {"value": [SAMPLE_PRODUCT], "@odata.nextLink": "https://catalogue.example/next"}

    class _Client:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            return None

        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def get(self, _url: str) -> _Response:
            return _Response()

    monkeypatch.setattr("app.etl.copernicus.httpx.Client", _Client)
    with pytest.raises(AcquisitionError, match="truncated"):
        enumerate_catalogue(88.0, 20.5, 92.8, 26.7, max_pages=1)


def test_missing_credentials_block_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "app.etl.copernicus.enumerate_catalogue",
        lambda *args, **kwargs: [parse_product(SAMPLE_PRODUCT)],
    )
    monkeypatch.setattr(
        "app.etl.copernicus.acquire_license_evidence",
        lambda data_root: {"path": str(data_root / "license.pdf"), "license_name": LICENSE_NAME},
    )
    settings = Settings(
        database_url="postgresql+psycopg://x:x@localhost:1/x",
        cdse_username=None,
        cdse_password=None,
    )
    result = acquire_copernicus(tmp_path, box(88, 20.5, 92.8, 26.7), settings)
    assert result["download"] == "blocked"
    assert "CDSE_USERNAME" in result["blocked_reason"]
    assert (tmp_path / "raw/copernicus-dem-glo30/catalogue/products.json").is_file()
    assert not list((tmp_path / "raw/copernicus-dem-glo30/tiles").glob("*"))


def test_preview_without_sources_is_blocked(tmp_path: Path) -> None:
    with pytest.raises(AcquisitionError, match=r"No Copernicus DEM|missing|not present|volume"):
        process_terrain_preview(tmp_path, clip_bounds=(92.0, 21.4, 92.6, 22.3))


def test_preview_does_not_create_replacement_volume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = tmp_path / "Volumes" / "2TB" / "Bangladesh-Digital-Twin"
    monkeypatch.setenv("DATA_VOLUME_UUID", "EEE2F25F-3236-361A-B097-6FFF7AF72E97")
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        with pytest.raises(VolumeError, match="not mounted"):
            process_terrain_preview(missing, clip_bounds=(92.0, 21.4, 92.6, 22.3))
        assert not missing.exists()
    finally:
        monkeypatch.setenv("DATA_VOLUME_UUID", "")
        get_settings.cache_clear()


def test_small_raster_space_check_does_not_require_2gib(tmp_path: Path) -> None:
    assert_space(tmp_path, 1024, reserve=64 * 1024**2)


@pytest.mark.integration
def test_public_terrain_tiles_denied(db: Session) -> None:
    load_demo(db, audience=PublicationAudience.INTERNAL)
    public = TestClient(create_app(_settings(PublicationAudience.PUBLIC)))
    internal = TestClient(create_app(_settings(PublicationAudience.INTERNAL)))
    status = internal.get("/api/v1/spatial/terrain/status")
    assert status.status_code == 200
    body = status.json()["data"]
    assert body["surface"] == "ellipsoid"
    assert body["available"] is False
    assert "flood" in body["scientific_limitations"].lower()
    assert public.get("/api/v1/spatial/terrain/v1/layer.json").status_code == 404
    assert public.get("/api/v1/spatial/terrain/v1/0/0/0.terrain").status_code == 404
    assert internal.get("/api/v1/spatial/terrain/v1/layer.json").status_code == 404
    layer = internal.get("/api/v1/spatial/terrain")
    assert layer.status_code == 200
    assert layer.json()["data"]["available"] is False
    assert layer.headers["cache-control"] == "private, no-store"


@pytest.mark.integration
def test_published_heightmap_child_tiles_stay_internal(
    db: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import numpy as np
    from geoalchemy2.shape import from_shape
    from rasterio.transform import from_origin
    from shapely.geometry import box

    from app.db.models import SpatialAsset
    from app.domain import AssetKind, AssetRole, DataNature
    from app.etl.heightmap import write_tileset
    from app.etl.overlays import _dataset, _grant_internal, _source
    from app.geo import governance
    from app.geo.registry import get_layer, sync_layers

    dest = tmp_path / "processed" / "terrain" / "releases" / "pilot-v1"
    heights = np.full((20, 20), 80.0, dtype=np.float32)
    write_tileset(
        heights,
        from_origin(92.0, 22.3, 0.03, 0.03),
        (92.1, 21.6, 92.6, 22.2),
        dest,
        maxzoom=5,
        attribution="test attribution",
    )
    sync_layers(db)
    source = _source(db, "copernicus-dem-test", name="DEM", publisher="ESA", is_demo=True)
    dataset = _dataset(
        db,
        "copernicus-dem-test",
        source,
        title="test terrain",
        data_nature=DataNature.REFERENCE,
        is_demo=True,
        attribution="test attribution",
        quality_status=QualityStatus.PASSED,
    )
    asset = SpatialAsset(
        dataset=dataset,
        version="pilot-v1",
        kind=AssetKind.TERRAIN_TILESET,
        role=AssetRole.DEM,
        storage_key="processed/terrain/releases/pilot-v1",
        media_type="application/json",
        size_bytes=100,
        checksum_sha256="ab" * 32,
        crs="EPSG:4326",
        bbox=from_shape(box(92.1, 21.6, 92.6, 22.2), srid=4326),
        vertical_datum="WGS84 ellipsoid (EGM2008 + N)",
        processing_history={"preview": False, "coverage": "Bandarban (BD2003) + 0.05° buffer"},
        is_demo=True,
    )
    db.add(asset)
    db.flush()
    _grant_internal(db, dataset, actor="tester", evidence="unit test tileset")
    governance.publish(
        db,
        get_layer(db, "terrain"),
        asset,
        version="pilot-v1",
        audience=PublicationAudience.INTERNAL,
        actor="tester",
        notes="test",
    )
    db.commit()

    internal_settings = _settings(PublicationAudience.INTERNAL)
    internal_settings.data_root = tmp_path
    public_settings = _settings(PublicationAudience.PUBLIC)
    public_settings.data_root = tmp_path
    monkeypatch.setattr("app.api.v1.spatial.get_settings", lambda: internal_settings)
    internal = TestClient(create_app(internal_settings))
    public = TestClient(create_app(public_settings))
    status = internal.get("/api/v1/spatial/terrain/status")
    assert status.status_code == 200
    body = status.json()["data"]
    assert body["surface"] == "dem"
    assert body["available"] is True
    assert "ellipsoid" in (body["vertical_datum"] or "").lower()
    layer = internal.get("/api/v1/spatial/terrain/pilot-v1/layer.json")
    assert layer.status_code == 200
    assert layer.headers["cache-control"] == "private, no-store"
    tile = internal.get("/api/v1/spatial/terrain/pilot-v1/0/1/0.terrain")
    assert tile.status_code == 200
    assert tile.content
    monkeypatch.setattr("app.api.v1.spatial.get_settings", lambda: public_settings)
    assert public.get("/api/v1/spatial/terrain/status").json()["data"]["surface"] == "ellipsoid"
    assert public.get("/api/v1/spatial/terrain/pilot-v1/layer.json").status_code == 404
    assert public.get("/api/v1/spatial/terrain/pilot-v1/0/1/0.terrain").status_code == 404
    assert public.get("/api/v1/spatial/terrain/pilot-v1/12/1/1.terrain").status_code == 404
