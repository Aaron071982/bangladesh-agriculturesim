"""Audience isolation, optional internal Bearer token, catalog visibility, cache headers."""

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import Dataset, Source
from app.domain import (
    AccessClassification,
    DataNature,
    IngestionStatus,
    LicenseStatus,
    PublicationAudience,
)
from app.geo.demo import load_demo
from app.main import create_app
from app.services.auth import GENERIC_UNAUTHORIZED

pytestmark = pytest.mark.integration

TOKEN = "test-internal-token-not-a-production-secret"


def _settings(audience: PublicationAudience, token: str | None = None) -> Settings:
    return Settings(
        database_url=os.environ["DATABASE_URL"],
        spatial_audience=audience,
        internal_access_token=token,
    )


def _client(audience: PublicationAudience, token: str | None = None) -> TestClient:
    return TestClient(create_app(_settings(audience, token)), raise_server_exceptions=False)


def _add_restricted_dataset(db: Session) -> Dataset:
    src = Source(
        slug="restricted-agency",
        name="Restricted Agency",
        publisher="Internal MoU party",
        description="Confidential partnership — not for public catalog",
        is_demo=False,
    )
    ds = Dataset(
        slug="restricted-soil-agreement",
        title="Restricted soil agreement",
        source=src,
        data_nature=DataNature.OBSERVED,
        is_demo=False,
        access_classification=AccessClassification.RESTRICTED,
        license_status=LicenseStatus.RESTRICTED,
        ingestion_status=IngestionStatus.INGESTED,
        download_method="s3://bdtwin-internal/soil/agreement.gpkg",
        checksum_sha256="ab" * 32,
        license_verified_by="internal-steward",
        quality_notes="MoU clause 4 — do not publish",
        ingestion_status_message="loaded from /var/lib/bdtwin/restricted/soil.gpkg",
        source_url="https://intranet.example/soil",
    )
    db.add_all([src, ds])
    db.commit()
    return ds


def _add_planned_dataset(db: Session) -> Dataset:
    src = db.scalars(select(Source).where(Source.slug == "demo-synthetic")).one()
    ds = Dataset(
        slug="planned-unpublished-yield",
        title="Planned yield series",
        source=src,
        data_nature=DataNature.OBSERVED,
        is_demo=False,
        access_classification=AccessClassification.OPEN,
        license_status=LicenseStatus.UNVERIFIED,
        ingestion_status=IngestionStatus.PLANNED,
        download_method="operator scp from /data/raw/unpublished",
        checksum_sha256="cd" * 32,
    )
    db.add(ds)
    db.commit()
    return ds


def test_health_is_open_when_internal_token_is_configured(db: Session) -> None:
    load_demo(db)
    client = _client(PublicationAudience.INTERNAL, TOKEN)
    live = client.get("/api/v1/health/live")
    ready = client.get("/api/v1/health/ready")
    assert live.status_code == 200
    assert ready.status_code == 200


def test_internal_token_denies_protected_routes_without_bearer(db: Session) -> None:
    load_demo(db, audience=PublicationAudience.INTERNAL)
    client = _client(PublicationAudience.INTERNAL, TOKEN)
    paths = [
        "/api/v1/admin-units?level=district",
        "/api/v1/admin-units/DEMO-A1",
        "/api/v1/admin-units/DEMO-A1/geometry",
        "/api/v1/admin-units/geojson?level=district",
        "/api/v1/spatial/layers",
        "/api/v1/spatial/tiles/admin-boundaries/demo-grid-v1/6/45/27",
        "/api/v1/spatial/admin/search?q=DEMO",
        "/api/v1/datasets",
        "/api/v1/sources",
    ]
    for path in paths:
        r = client.get(path)
        assert r.status_code == 401, path
        body = r.json()
        assert body["error"]["code"] == "unauthorized"
        assert body["error"]["message"] == GENERIC_UNAUTHORIZED
        dumped = str(body).lower()
        assert "polygon" not in dumped
        assert "coordinates" not in dumped
        assert r.headers["cache-control"] == "private, no-store"
        assert r.headers.get("www-authenticate") == "Bearer"
        assert r.headers["x-spatial-audience"] == "internal"


def test_wrong_token_matches_missing_token(db: Session) -> None:
    load_demo(db, audience=PublicationAudience.INTERNAL)
    client = _client(PublicationAudience.INTERNAL, TOKEN)
    r = client.get(
        "/api/v1/admin-units/DEMO-A1/geometry",
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert r.status_code == 401
    assert r.json()["error"]["message"] == GENERIC_UNAUTHORIZED
    assert "coordinates" not in str(r.json()).lower()


def test_valid_token_allows_internal_geometry_and_tiles(db: Session) -> None:
    load_demo(db, audience=PublicationAudience.INTERNAL)
    client = _client(PublicationAudience.INTERNAL, TOKEN)
    headers = {"Authorization": f"Bearer {TOKEN}"}
    units = client.get("/api/v1/admin-units", params={"level": "district"}, headers=headers)
    assert units.status_code == 200
    assert units.headers["cache-control"] == "private, no-store"
    geom = client.get("/api/v1/admin-units/DEMO-A1/geometry", headers=headers)
    assert geom.status_code == 200
    assert geom.json()["type"] == "FeatureCollection"
    tile = client.get(
        "/api/v1/spatial/tiles/admin-boundaries/demo-grid-v1/6/45/27", headers=headers
    )
    assert tile.status_code == 200
    assert tile.headers["cache-control"] == "private, no-store"
    assert tile.headers["content-type"].startswith("application/vnd.mapbox-vector-tile")


def test_public_audience_never_requires_token_and_still_hides_internal(
    db: Session,
) -> None:
    load_demo(db, audience=PublicationAudience.INTERNAL)
    public = _client(PublicationAudience.PUBLIC, TOKEN)
    r = public.get("/api/v1/admin-units", params={"level": "district"})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"
    assert r.headers["cache-control"] == "private, no-store"
    tile = public.get("/api/v1/spatial/tiles/admin-boundaries/demo-grid-v1/6/45/27")
    assert tile.status_code == 404
    assert "coordinates" not in str(tile.json()).lower()


def test_unset_token_keeps_localhost_internal_access(db: Session) -> None:
    load_demo(db, audience=PublicationAudience.INTERNAL)
    client = _client(PublicationAudience.INTERNAL, None)
    r = client.get("/api/v1/admin-units", params={"level": "district"})
    assert r.status_code == 200
    assert r.headers["cache-control"] == "private, no-store"


def test_public_catalog_hides_restricted_and_unpublished(db: Session) -> None:
    load_demo(db)
    _add_restricted_dataset(db)
    _add_planned_dataset(db)
    public = _client(PublicationAudience.PUBLIC)
    internal = _client(PublicationAudience.INTERNAL)

    pub_slugs = {row["slug"] for row in public.get("/api/v1/datasets").json()["data"]}
    int_slugs = {row["slug"] for row in internal.get("/api/v1/datasets").json()["data"]}
    assert "demo-admin-boundaries" in pub_slugs
    assert "restricted-soil-agreement" not in pub_slugs
    assert "planned-unpublished-yield" not in pub_slugs
    assert "restricted-soil-agreement" in int_slugs
    assert "planned-unpublished-yield" in int_slugs

    hidden = public.get("/api/v1/datasets/restricted-soil-agreement")
    assert hidden.status_code == 404
    assert hidden.json()["error"]["code"] == "not_found"
    leaked = str(hidden.json()).lower()
    assert "s3://" not in leaked
    assert "mou" not in leaked
    assert "steward" not in leaked

    assert public.get("/api/v1/sources/restricted-agency").status_code == 404
    assert internal.get("/api/v1/sources/restricted-agency").status_code == 200

    detail = internal.get("/api/v1/datasets/restricted-soil-agreement").json()["data"]
    assert detail["ingestion"]["download_method"].startswith("s3://")
    assert detail["license"]["verified_by"] == "internal-steward"
    assert "MoU" in detail["quality_notes"]


def test_public_catalog_redacts_operational_fields_on_open_datasets(
    db: Session,
) -> None:
    load_demo(db)
    public = _client(PublicationAudience.PUBLIC)
    internal = _client(PublicationAudience.INTERNAL)
    pub = public.get("/api/v1/datasets/demo-admin-boundaries").json()["data"]
    priv = internal.get("/api/v1/datasets/demo-admin-boundaries").json()["data"]
    assert pub["ingestion"]["checksum_sha256"] == priv["ingestion"]["checksum_sha256"]
    assert len(pub["ingestion"]["checksum_sha256"]) == 64
    assert pub["ingestion"]["download_method"] is None
    assert priv["ingestion"]["download_method"]
    assert pub["license"]["verified_by"] is None
    assert pub["quality_notes"] is None
    assert public.get("/api/v1/datasets").headers["cache-control"] == "private, max-age=60"
    assert internal.get("/api/v1/datasets").headers["cache-control"] == "private, no-store"
