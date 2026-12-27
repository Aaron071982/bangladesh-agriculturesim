"""Admin-unit, catalog and readiness endpoints against a real PostGIS database."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.session import get_engine
from app.services import health

pytestmark = pytest.mark.integration


def test_no_default_boundary_version_is_explicit_404(client: TestClient) -> None:
    r = client.get("/api/v1/admin-units", params={"level": "district"})
    assert r.status_code == 404
    assert "No boundary version is published" in r.json()["error"]["message"]


def test_list_divisions(client: TestClient, demo_loaded: Session) -> None:
    r = client.get("/api/v1/admin-units", params={"level": "division"})
    assert r.status_code == 200
    body = r.json()
    assert body["meta"]["total"] == 2
    assert [u["code"] for u in body["data"]] == ["DEMO-A", "DEMO-B"]
    first = body["data"][0]
    assert first["parent"] is None
    assert first["children_count"] == 2
    assert first["is_demo"] is True
    assert first["boundary_version"] == "demo-grid-v1"


def test_pagination_meta(client: TestClient, demo_loaded: Session) -> None:
    r = client.get("/api/v1/admin-units", params={"level": "upazila", "limit": 3, "offset": 6})
    body = r.json()
    assert body["meta"] == body["meta"] | {"total": 8, "limit": 3, "offset": 6}
    assert len(body["data"]) == 2


def test_children_and_detail(client: TestClient, demo_loaded: Session) -> None:
    r = client.get("/api/v1/admin-units/DEMO-A/children")
    assert [u["code"] for u in r.json()["data"]] == ["DEMO-A1", "DEMO-A2"]

    r = client.get("/api/v1/admin-units/DEMO-A1-2")
    unit = r.json()["data"]
    assert unit["level"] == "upazila"
    assert unit["parent"] == {"code": "DEMO-A1", "name_en": "DEMO District A1", "level": "district"}
    assert unit["has_geometry"] is True


def test_invalid_level_parent_combination_is_rejected(
    client: TestClient, demo_loaded: Session
) -> None:
    r = client.get("/api/v1/admin-units", params={"level": "upazila", "parent_code": "DEMO-A"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_request"


def test_unknown_unit_and_version(client: TestClient, demo_loaded: Session) -> None:
    assert client.get("/api/v1/admin-units/NOPE").status_code == 404
    r = client.get("/api/v1/admin-units", params={"boundary_version": "missing"})
    assert r.status_code == 404


def test_search_escapes_wildcards(client: TestClient, demo_loaded: Session) -> None:
    assert client.get("/api/v1/admin-units", params={"q": "%"}).json()["meta"]["total"] == 0
    assert (
        client.get("/api/v1/admin-units", params={"q": "district a"}).json()["meta"]["total"] == 2
    )


def test_summary_counts(client: TestClient, demo_loaded: Session) -> None:
    data = client.get("/api/v1/admin-units/summary").json()["data"]
    assert {c["level"]: c["count"] for c in data["counts"]} == {
        "division": 2,
        "district": 4,
        "upazila": 8,
    }
    assert data["boundary_version"]["is_demo"] is True


def test_geojson(client: TestClient, demo_loaded: Session) -> None:
    r = client.get("/api/v1/admin-units/geojson", params={"level": "district"})
    assert r.status_code == 200
    fc = r.json()
    assert fc["type"] == "FeatureCollection"
    assert len(fc["features"]) == 4
    assert fc["features"][0]["geometry"]["type"] == "MultiPolygon"
    assert fc["meta"]["is_demo"] is True
    assert fc["meta"]["dataset_slug"] == "demo-admin-boundaries"
    assert client.get("/api/v1/admin-units/geojson").status_code == 400


def test_boundary_versions(client: TestClient, demo_loaded: Session) -> None:
    data = client.get("/api/v1/boundary-versions").json()["data"]
    assert [v["code"] for v in data] == ["demo-grid-v1"]


def test_dataset_catalog(client: TestClient, demo_loaded: Session) -> None:
    body = client.get("/api/v1/datasets").json()
    assert body["meta"]["total"] == 1
    assert body["data"][0]["source"]["slug"] == "demo-synthetic"

    d = client.get("/api/v1/datasets/demo-admin-boundaries").json()["data"]
    assert d["is_demo"] is True
    assert d["data_nature"] == "reference"
    assert d["license"]["status"] == "unverified"
    assert d["ingestion"]["status"] == "ingested"
    assert len(d["ingestion"]["checksum_sha256"]) == 64
    assert d["ingestion"]["download_method"] is None
    assert d["license"]["verified_by"] is None
    assert d["quality_notes"] is None
    assert d["variables"][0]["unit"] == "n/a"
    assert d["recent_ingestion_runs"][0]["status"] == "succeeded"
    assert d["temporal_coverage"]["resolution"] == "static"


def test_dataset_filters(client: TestClient, demo_loaded: Session) -> None:
    assert (
        client.get("/api/v1/datasets", params={"include_demo": "false"}).json()["meta"]["total"]
        == 0
    )
    assert (
        client.get("/api/v1/datasets", params={"data_nature": "observed"}).json()["meta"]["total"]
        == 0
    )
    assert client.get("/api/v1/datasets", params={"data_nature": "guess"}).status_code == 422


def test_sources(client: TestClient, demo_loaded: Session) -> None:
    assert client.get("/api/v1/sources").json()["meta"]["total"] == 1
    assert client.get("/api/v1/sources/demo-synthetic").json()["data"]["is_demo"] is True
    assert client.get("/api/v1/sources/missing").status_code == 404
    assert client.get("/api/v1/datasets/missing").json()["error"]["code"] == "not_found"


def test_readiness_with_database(client: TestClient) -> None:
    r = client.get("/api/v1/health/ready")
    assert r.status_code == 200, r.json()
    checks = {c["name"]: c["status"] for c in r.json()["data"]["checks"]}
    assert checks == {
        "database": "ok",
        "migrations": "ok",
        "redis": "not_configured",
        "object_storage": "not_configured",
        "data_volume": "not_configured",
    }


def test_readiness_fails_when_configured_dependency_down(db: Session) -> None:
    s = Settings(database_url=str(get_engine().url.render_as_string(hide_password=False)))
    s = s.model_copy(update={"object_storage_endpoint": "http://127.0.0.1:1"})
    result = health.readiness(get_engine(), s)
    assert result.status == "not_ready"
