"""Database-level guarantees from the migration (constraints, trigger, model/migration parity)."""

from datetime import date

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from geoalchemy2 import alembic_helpers
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import AdminUnit, BoundaryVersion, Dataset, DatasetVariable, Source
from app.domain import AdminLevel, DataNature, LicenseStatus, VariableValueType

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
