"""Spatial layers, search, geometry, tiles and audience isolation."""

import math
import os

import mapbox_vector_tile
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import AdminNameAlias, AdminUnit, BoundaryVersion
from app.domain import AdminLevel, AliasType, PublicationAudience
from app.geo.demo import load_demo
from app.main import create_app
from app.services import tiles


def _lonlat_to_tile(lng: float, lat: float, z: int) -> tuple[int, int]:
    n = 2**z
    x = int((lng + 180.0) / 360.0 * n)
    lat_rad = math.radians(lat)
    y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return x, y


pytestmark = pytest.mark.integration


def _settings(audience: PublicationAudience) -> Settings:
    return Settings(database_url=os.environ["DATABASE_URL"], spatial_audience=audience)


def _clients(db: Session) -> tuple[TestClient, TestClient]:
    load_demo(db, audience=PublicationAudience.INTERNAL)
    public = TestClient(create_app(_settings(PublicationAudience.PUBLIC)))
    internal = TestClient(create_app(_settings(PublicationAudience.INTERNAL)))
    return public, internal


def test_layers_list_hides_internal_publication_from_public(db: Session) -> None:
    public, internal = _clients(db)
    pub_layers = {row["slug"]: row for row in public.get("/api/v1/spatial/layers").json()["data"]}
    int_layers = {row["slug"]: row for row in internal.get("/api/v1/spatial/layers").json()["data"]}
    assert pub_layers["admin-boundaries"]["available"] is False
    assert pub_layers["admin-boundaries"]["availability"] in {"planned", "unpublished"}
    assert pub_layers["admin-boundaries"]["publication"] is None
    assert int_layers["admin-boundaries"]["available"] is True
    assert int_layers["admin-boundaries"]["publication"]["audience"] == "internal"
    assert int_layers["soil"]["availability"] == "restricted"
    assert int_layers["soil"]["available"] is False
    assert int_layers["rivers"]["availability"] == "planned"


def test_public_cannot_read_internal_geometry_or_tiles(db: Session) -> None:
    public, internal = _clients(db)
    assert public.get("/api/v1/admin-units", params={"level": "district"}).status_code == 404
    assert public.get("/api/v1/admin-units/DEMO-A1/geometry").status_code == 404
    x, y = _lonlat_to_tile(89.5, 23.5, 6)
    tile = public.get(f"/api/v1/spatial/tiles/admin-boundaries/demo-grid-v1/6/{x}/{y}")
    assert tile.status_code == 404
    assert tile.json()["error"]["code"] == "not_found"
    assert tile.headers["cache-control"] == "private, no-store"
    assert tile.headers["x-spatial-audience"] == "public"
    ok = internal.get(f"/api/v1/spatial/tiles/admin-boundaries/demo-grid-v1/6/{x}/{y}")
    assert ok.status_code == 200
    assert ok.headers["cache-control"] == "private, no-store"
    assert ok.headers["x-spatial-audience"] == "internal"
    assert ok.headers["content-type"].startswith("application/vnd.mapbox-vector-tile")


def test_restricted_layer_tiles_are_never_served(db: Session) -> None:
    _, internal = _clients(db)
    r = internal.get("/api/v1/spatial/tiles/soil/anything/6/45/27")
    assert r.status_code == 404


def test_search_names_codes_and_disambiguation(client: TestClient, demo_loaded: Session) -> None:
    by_name = client.get("/api/v1/spatial/admin/search", params={"q": "District A1"}).json()
    assert by_name["meta"]["total"] >= 1
    assert any(h["code"] == "DEMO-A1" for h in by_name["data"])
    by_code = client.get("/api/v1/spatial/admin/search", params={"q": "DEMO-B2"}).json()
    assert by_code["data"][0]["code"] == "DEMO-B2"
    assert by_code["data"][0]["matched_on"] == "code"
    assert by_code["data"][0]["parent"]["level"] == "division"
    empty = client.get("/api/v1/spatial/admin/search", params={"q": "zzzz-not-a-place"}).json()
    assert empty["data"] == []
    by_parent = client.get("/api/v1/spatial/admin/search", params={"q": "DEMO Division A"}).json()
    assert any(h["code"] == "DEMO-A1" and h["matched_on"] == "parent" for h in by_parent["data"])


def test_unit_detail_includes_bbox_codes_and_bangla_flag(
    client: TestClient, demo_loaded: Session
) -> None:
    unit = client.get("/api/v1/admin-units/DEMO-A1").json()["data"]
    assert unit["name_bn_available"] is False
    assert unit["name_bn"] is None
    assert unit["bbox"] is not None and len(unit["bbox"]) == 4
    assert unit["centroid"] is not None and len(unit["centroid"]) == 2
    assert unit["codes"]
    assert {c["system"] for c in unit["codes"]} == {"demo"}
    assert unit["entity_id"] is not None
    assert client.get("/api/v1/admin-units/DEMO-A1").headers["cache-control"]


def test_unit_geometry_is_single_feature(client: TestClient, demo_loaded: Session) -> None:
    fc = client.get("/api/v1/admin-units/DEMO-A1/geometry").json()
    assert fc["type"] == "FeatureCollection"
    assert len(fc["features"]) == 1
    assert fc["features"][0]["id"] == "DEMO-A1"
    assert fc["features"][0]["geometry"]["type"] == "MultiPolygon"
    assert fc["meta"]["boundary_version"] == "demo-grid-v1"


def test_tile_decodes_with_stable_ids_and_version(client: TestClient, demo_loaded: Session) -> None:
    x, y = _lonlat_to_tile(89.5, 23.5, 6)
    r = client.get(f"/api/v1/spatial/tiles/admin-boundaries/demo-grid-v1/6/{x}/{y}")
    assert r.status_code == 200
    decoded = mapbox_vector_tile.decode(r.content)
    assert "admin" in decoded
    features = decoded["admin"]["features"]
    codes = {f["properties"]["code"] for f in features}
    assert "DEMO-A" in codes or "BGD" in codes
    for feat in features:
        props = feat["properties"]
        assert props["boundary_version"] == "demo-grid-v1"
        assert "code" in props
        assert "level" in props


def test_tile_xyz_and_version_validation(client: TestClient, demo_loaded: Session) -> None:
    assert (
        client.get("/api/v1/spatial/tiles/admin-boundaries/demo-grid-v1/6/999/0").status_code == 400
    )
    assert (
        client.get("/api/v1/spatial/tiles/admin-boundaries/demo-grid-v1/20/0/0").status_code == 422
    )
    missing = client.get("/api/v1/spatial/tiles/admin-boundaries/not-published/6/45/27")
    assert missing.status_code == 404


def test_layer_metadata_never_claims_government_certification(
    client: TestClient, demo_loaded: Session
) -> None:
    meta = client.get("/api/v1/spatial/layers/admin-boundaries/metadata").json()["data"]
    assert meta["government_certified"] is False
    assert meta["available"] is True


def test_internal_cache_headers_are_private(client: TestClient, demo_loaded: Session) -> None:
    # Default test client is a public deployment serving the public demo publication.
    r = client.get("/api/v1/spatial/layers")
    assert r.headers["x-spatial-audience"] == "public"
    assert "private" in r.headers["cache-control"]


def test_search_alias_and_empty_ocean_tile(client: TestClient, demo_loaded: Session) -> None:
    unit = demo_loaded.scalars(select(AdminUnit).where(AdminUnit.code == "DEMO-A1")).one()
    demo_loaded.add(
        AdminNameAlias(
            admin_unit_id=unit.id,
            name="Historical District A1",
            lang="en",
            alias_type=AliasType.HISTORICAL,
        )
    )
    demo_loaded.commit()
    hits = client.get(
        "/api/v1/spatial/admin/search", params={"q": "Historical District A1"}
    ).json()["data"]
    assert hits[0]["code"] == "DEMO-A1"
    assert hits[0]["matched_on"] == "alias"

    x, y = _lonlat_to_tile(0.0, 0.0, 6)
    ocean = client.get(f"/api/v1/spatial/tiles/admin-boundaries/demo-grid-v1/6/{x}/{y}")
    assert ocean.status_code == 200
    assert ocean.headers["x-spatial-audience"] == "public"
    decoded = mapbox_vector_tile.decode(ocean.content) if ocean.content else {}
    features = decoded.get("admin", {}).get("features", [])
    assert features == []


def test_adm3_tiles_include_upazila_not_national_dump(
    client: TestClient, demo_loaded: Session
) -> None:
    x, y = _lonlat_to_tile(89.5, 23.5, 11)
    r = client.get(f"/api/v1/spatial/tiles/admin-boundaries/demo-grid-v1/11/{x}/{y}")
    assert r.status_code == 200
    features = mapbox_vector_tile.decode(r.content)["admin"]["features"]
    levels = {f["properties"]["level"] for f in features}
    assert "upazila" in levels
    assert "country" not in levels
    assert "division" not in levels


def _tile_url(z: int, lng: float = 89.5, lat: float = 23.5) -> str:
    x, y = _lonlat_to_tile(lng, lat, z)
    return f"/api/v1/spatial/tiles/admin-boundaries/demo-grid-v1/{z}/{x}/{y}"


def _tile_levels(client: TestClient, url: str) -> set[str]:
    r = client.get(url)
    assert r.status_code == 200, r.text
    return {
        f["properties"]["level"] for f in mapbox_vector_tile.decode(r.content)["admin"]["features"]
    }


@pytest.mark.parametrize("z", [4, 6, 8, 11])
@pytest.mark.parametrize("level", ["division", "district", "upazila"])
def test_level_param_returns_only_that_level_at_every_zoom(
    client: TestClient, demo_loaded: Session, z: int, level: str
) -> None:
    assert _tile_levels(client, f"{_tile_url(z)}?level={level}") == {level}


@pytest.mark.parametrize("z", [4, 6, 8, 10, 11])
def test_default_tile_bytes_are_unchanged(client: TestClient, demo_loaded: Session, z: int) -> None:
    """Golden parameters of the zoom bands as they were before `level` existed."""
    bands: dict[int, tuple[float, list[str], bool]] = {
        4: (1200.0, [], True),
        6: (1200.0, ["division"], True),
        8: (300.0, ["division", "district"], False),
        10: (75.0, ["district", "upazila"], False),
        11: (0.0, ["upazila"], False),
    }
    tol, levels, country = bands[z]
    x, y = _lonlat_to_tile(89.5, 23.5, z)
    bv = demo_loaded.scalars(
        select(BoundaryVersion).where(BoundaryVersion.code == "demo-grid-v1")
    ).one()
    expected = demo_loaded.execute(
        tiles._MVT_SQL,
        {
            "z": z,
            "x": x,
            "y": y,
            "bv_id": bv.id,
            "bv_code": bv.code,
            "tol": tol,
            "has_levels": bool(levels),
            "levels_csv": ",".join(levels),
            "include_country": country,
            "is_demo": True,
            "extent": 4096,
            "buffer": 64,
        },
    ).scalar()
    assert expected is not None
    assert client.get(_tile_url(z)).content == bytes(expected)


def test_level_is_rejected_for_rivers_and_unknown_levels(
    client: TestClient, demo_loaded: Session
) -> None:
    river = client.get("/api/v1/spatial/tiles/rivers/any/6/47/27?level=district")
    assert river.status_code == 400
    assert client.get(f"{_tile_url(6)}?level=village").status_code == 422
    assert client.get(f"{_tile_url(6)}?level=country").status_code == 422


def test_level_tiles_never_use_the_coarsest_geometry() -> None:
    assert tiles._tolerance_m(5, AdminLevel.DISTRICT) == 300.0
    assert tiles._tolerance_m(9, AdminLevel.DISTRICT) == 75.0
    assert tiles._tolerance_m(5) == 1200.0
