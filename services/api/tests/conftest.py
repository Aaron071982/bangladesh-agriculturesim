"""Shared fixtures.

Unit tests run without any services. Integration tests (marked `integration`) require
TEST_DATABASE_URL to point at a PostGIS database that may be wiped; they FAIL (not skip) if it is
unavailable. To run only unit tests deliberately: `pytest -m "not integration"`.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

# Point the application at the disposable test database before any app module reads settings.
_TEST_DB = os.environ.get("TEST_DATABASE_URL")
if _TEST_DB:
    os.environ["DATABASE_URL"] = _TEST_DB
else:
    os.environ.setdefault(
        "DATABASE_URL", "postgresql+psycopg://unconfigured:unconfigured@127.0.0.1:1/unconfigured"
    )
os.environ.setdefault("LOG_FORMAT", "console")
os.environ.setdefault("LOG_LEVEL", "WARNING")
# Tests construct settings explicitly; ignore any developer .env in the working directory.
os.environ.pop("INGEST_DATABASE_URL", None)
os.environ.pop("REDIS_URL", None)
os.environ.pop("OBJECT_STORAGE_ENDPOINT", None)
# Tests run as a public deployment (the restrictive default) unless a test opts in to internal.
os.environ.pop("SPATIAL_AUDIENCE", None)
os.environ["INTERNAL_ACCESS_TOKEN"] = ""
os.environ["DATA_VOLUME_UUID"] = ""
os.environ["DATA_ROOT"] = "/data"
os.environ["HOST_DATA_ROOT"] = ""

from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import Engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from alembic import command  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db.session import get_engine, get_sessionmaker  # noqa: E402
from app.etl.boundaries import import_boundaries  # noqa: E402
from app.etl.manifest import BoundaryManifest  # noqa: E402
from app.geo.demo import load_demo  # noqa: E402
from app.main import create_app  # noqa: E402

API_ROOT = Path(__file__).resolve().parents[1]
DEMO_MANIFEST = API_ROOT / "app" / "etl" / "fixtures" / "demo" / "manifest.json"

TABLES = [
    "admin_unit_metrics",
    "audit_events",
    "simulation_outputs",
    "simulation_runs",
    "scenarios",
    "food_balance_records",
    "soil_profiles",
    "hazard_exposure_records",
    "water_balance_records",
    "market_prices",
    "forecasts",
    "model_versions",
    "observations",
    "crops",
    "spatial_quality_assessments",
    "vector_features",
    "layer_publications",
    "vector_feature_sets",
    "spatial_assets",
    "spatial_layers",
    "admin_units",
    "admin_entities",
    "boundary_versions",
    "ingestion_runs",
    "dataset_variables",
    "governance_events",
    "datasets",
    "sources",
]


def alembic_config(url: str) -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["database_url"] = url
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture
def unit_settings() -> Settings:
    return Settings(database_url=os.environ["DATABASE_URL"])


@pytest.fixture
def unit_client() -> Iterator[TestClient]:
    """Client for tests that must not touch the database."""
    with TestClient(create_app(), raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(scope="session")
def db_engine() -> Iterator[Engine]:
    if not _TEST_DB:
        pytest.fail(
            "TEST_DATABASE_URL is not set. Start the stack (`make up`) and export it, or run "
            '`pytest -m "not integration"` to deliberately run unit tests only.'
        )
    engine = get_engine()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        pytest.fail(f"Cannot connect to TEST_DATABASE_URL: {exc}")
    cfg = alembic_config(_TEST_DB)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield engine


@pytest.fixture
def db(db_engine: Engine) -> Iterator[Session]:
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()
        with db_engine.begin() as conn:
            conn.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    with TestClient(create_app(), raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def demo_loaded(db: Session) -> Session:
    """Demo grid imported, approved by the seeding tool and published to the public audience."""
    load_demo(db)
    return db


@pytest.fixture
def demo_staged(db: Session) -> Session:
    """Demo grid imported but not published."""
    import_boundaries(db, BoundaryManifest.load(DEMO_MANIFEST))
    return db
