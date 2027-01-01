"""Database-level guarantees from the migration (constraints, trigger, model/migration parity)."""

import os
from datetime import UTC, date, datetime

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from geoalchemy2 import alembic_helpers
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.db.base import Base
from app.db.models import (
    AdminUnit,
    AdminUnitMetric,
    BoundaryVersion,
    Crop,
    Dataset,
    DatasetVariable,
    IngestionRun,
    Source,
)
from app.domain import (
    AdminLevel,
    CropSeason,
    DataNature,
    IngestionRunStatus,
    LicenseStatus,
    VariableValueType,
)
from tests.conftest import alembic_config
from tests.metric_fixtures import add_version

pytestmark = pytest.mark.integration


def _include(obj, name, type_, reflected, compare_to):  # type: ignore[no-untyped-def]
    if type_ == "table" and name == "spatial_ref_sys":
        return False
    return alembic_helpers.include_object(obj, name, type_, reflected, compare_to)  # type: ignore[no-untyped-call]


def test_postgis_is_installed(db_engine: Engine) -> None:
    with db_engine.connect() as conn:
        assert conn.execute(text("SELECT postgis_lib_version()")).scalar_one()


def test_models_match_migrations(db_engine: Engine) -> None:
    with db_engine.connect() as conn:
        # Restrict reflection to `public` so PostGIS's pre-installed `tiger` / `topology`
        # schemas on default PostGIS containers (e.g. GitHub Actions) are not reflected.
        conn.execute(text("SET search_path TO public"))
        ctx = MigrationContext.configure(
            conn, opts={"include_object": _include, "compare_type": True}
        )
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == []


def _dataset(db: Session, **kw: object) -> Dataset:
    src = Source(slug="s", name="S", publisher="P", is_demo=True)
    ds = Dataset(slug="d", title="D", source=src, data_nature=DataNature.REFERENCE, is_demo=True)
    for k, v in kw.items():
        setattr(ds, k, v)
    db.add(ds)
    return ds


def test_verified_license_requires_evidence(db: Session) -> None:
    _dataset(db, license_status=LicenseStatus.VERIFIED, license_name="CC BY 4.0")
    with pytest.raises(IntegrityError, match="verified_license_has_evidence"):
        db.flush()


def test_numeric_variable_requires_unit(db: Session) -> None:
    ds = _dataset(db)
    ds.variables.append(
        DatasetVariable(
            code="yield", name="Yield", unit="n/a", value_type=VariableValueType.NUMERIC
        )
    )
    with pytest.raises(IntegrityError, match="numeric_requires_unit"):
        db.flush()


def test_temporal_coverage_order(db: Session) -> None:
    _dataset(db, temporal_coverage_start=date(2020, 1, 1), temporal_coverage_end=date(2019, 1, 1))
    with pytest.raises(IntegrityError, match="temporal_coverage_order"):
        db.flush()


def _version(db: Session) -> BoundaryVersion:
    bv = BoundaryVersion(code="v", name="V", dataset=_dataset(db), is_demo=True)
    db.add(bv)
    db.flush()
    return bv


def _unit(bv: BoundaryVersion, level: AdminLevel, code: str, **kw: object) -> AdminUnit:
    return AdminUnit(
        boundary_version=bv, level=level, code=code, name_en=code, **({"is_demo": True} | kw)
    )


def test_hierarchy_trigger_rejects_skipped_level(db: Session) -> None:
    bv = _version(db)
    div = AdminUnit(
        boundary_version=bv, level=AdminLevel.DIVISION, code="D", name_en="D", is_demo=True
    )
    db.add(div)
    db.flush()
    db.add(
        AdminUnit(
            boundary_version=bv,
            level=AdminLevel.UPAZILA,
            code="U",
            name_en="U",
            parent=div,
            is_demo=True,
        )
    )
    with pytest.raises(IntegrityError, match="invalid hierarchy"):
        db.flush()


def test_division_cannot_have_parent_and_district_must(db: Session) -> None:
    bv = _version(db)
    db.add(
        AdminUnit(
            boundary_version=bv, level=AdminLevel.DISTRICT, code="X", name_en="X", is_demo=True
        )
    )
    with pytest.raises(IntegrityError, match="division_is_root"):
        db.flush()


def test_demo_and_real_units_cannot_mix(db: Session) -> None:
    bv = _version(db)
    div = AdminUnit(
        boundary_version=bv, level=AdminLevel.DIVISION, code="D", name_en="D", is_demo=True
    )
    db.add(div)
    db.flush()
    db.add(
        AdminUnit(
            boundary_version=bv,
            level=AdminLevel.DISTRICT,
            code="K",
            name_en="K",
            parent=div,
            is_demo=False,
        )
    )
    with pytest.raises(IntegrityError, match="demo and non-demo"):
        db.flush()


def test_only_one_default_boundary_version(db: Session) -> None:
    ds = _dataset(db)
    db.add_all(
        [
            BoundaryVersion(code="a", name="A", dataset=ds, is_default=True, is_demo=True),
            BoundaryVersion(code="b", name="B", dataset=ds, is_default=True, is_demo=True),
        ]
    )
    with pytest.raises(IntegrityError, match="single_default"):
        db.flush()


def _metric(db: Session, **kw: object) -> AdminUnitMetric:
    bv = _version(db)
    unit = _unit(bv, AdminLevel.DIVISION, "M1")
    run = IngestionRun(
        dataset=bv.dataset,
        status=IngestionRunStatus.SUCCEEDED,
        started_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    db.add_all([unit, run])
    db.flush()
    fields: dict[str, object] = {
        "admin_unit_id": unit.id,
        "metric_code": "area_km2",
        "value": 12.5,
        "unit": "km2",
        "period_label": "static",
        "data_nature": DataNature.ESTIMATED,
        "dataset_id": bv.dataset_id,
        "ingestion_run_id": run.id,
        "is_demo": True,
    }
    metric = AdminUnitMetric(**(fields | kw))
    db.add(metric)
    return metric


def test_unit_metric_accepts_a_number_a_text_or_a_reason(db: Session) -> None:
    first = _metric(db)
    db.flush()
    common = {
        "admin_unit_id": first.admin_unit_id,
        "period_label": "static",
        "data_nature": DataNature.ESTIMATED,
        "dataset_id": first.dataset_id,
        "ingestion_run_id": first.ingestion_run_id,
        "is_demo": True,
    }
    db.add(AdminUnitMetric(metric_code="type", value_text="mixed", unit="n/a", **common))
    db.add(AdminUnitMetric(metric_code="dem", null_reason="no DEM", unit="m", **common))
    db.flush()


@pytest.mark.parametrize(
    "kw",
    [
        {"null_reason": "no data"},
        {"value_text": "also text"},
        {"value": None},
    ],
)
def test_unit_metric_needs_exactly_one_value_or_reason(db: Session, kw: dict[str, object]) -> None:
    _metric(db, **kw)
    with pytest.raises(IntegrityError, match="value_or_reason"):
        db.flush()


def test_unit_metric_requires_a_unit(db: Session) -> None:
    _metric(db, unit=" ")
    with pytest.raises(IntegrityError, match="unit_not_blank"):
        db.flush()


def test_unit_metric_is_unique_per_unit_and_code(db: Session) -> None:
    first = _metric(db)
    db.flush()
    db.add(
        AdminUnitMetric(
            admin_unit_id=first.admin_unit_id,
            metric_code="area_km2",
            value=1.0,
            unit="km2",
            period_label="2021",
            data_nature=DataNature.ESTIMATED,
            dataset_id=first.dataset_id,
            ingestion_run_id=first.ingestion_run_id,
            is_demo=True,
        )
    )
    with pytest.raises(IntegrityError, match="uq_admin_unit_metrics_unit_metric"):
        db.flush()


def test_unit_metrics_migration_goes_down_and_up(db_engine: Engine) -> None:
    cfg = alembic_config(os.environ["DATABASE_URL"])
    exists = text("SELECT to_regclass('public.admin_unit_metrics') IS NOT NULL")
    command.downgrade(cfg, "e7a1c4b89f23")
    try:
        with db_engine.connect() as conn:
            assert conn.execute(exists).scalar_one() is False
    finally:
        command.upgrade(cfg, "head")
    with db_engine.connect() as conn:
        assert conn.execute(exists).scalar_one() is True


def test_scenario_version_backfill(db_engine: Engine, demo_loaded: Session) -> None:
    """District scenarios take their unit's version; an ambiguous national one stays NULL."""
    cfg = alembic_config(os.environ["DATABASE_URL"])
    unit = demo_loaded.scalars(
        select(AdminUnit).where(AdminUnit.level == AdminLevel.DISTRICT).order_by(AdminUnit.code)
    ).first()
    assert unit is not None
    version_id, unit_id = unit.boundary_version_id, unit.id
    demo_loaded.add(Crop(code="rice_boro", name_en="Boro rice", season=CropSeason.BORO))
    demo_loaded.commit()

    def add(slug: str, admin_unit_id: int | None) -> None:
        with db_engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO scenarios (slug, name, admin_unit_id, crop_id, "
                    "target_period_label, horizon_type, parameters, assumptions, created_by, "
                    "created_role, data_nature, is_hypothetical, is_demo) "
                    "SELECT :slug, :slug, :unit, id, '2026-27', 'near_term_2026_2028', '{}', "
                    "'[]', 't', 'policy_analyst', 'scenario', true, true FROM crops"
                ),
                {"slug": slug, "unit": admin_unit_id},
            )

    def versions() -> dict[str, int | None]:
        with db_engine.connect() as conn:
            rows = conn.execute(text("SELECT slug, boundary_version_id FROM scenarios"))
            return dict(rows.tuples().all())

    command.downgrade(cfg, "f1b6d2c80a47")
    try:
        add("district", unit_id)
        add("national", None)
    finally:
        command.upgrade(cfg, "head")
    assert versions() == {"district": version_id, "national": version_id}

    add_version(demo_loaded)
    command.downgrade(cfg, "f1b6d2c80a47")
    command.upgrade(cfg, "head")
    assert versions() == {"district": version_id, "national": None}
