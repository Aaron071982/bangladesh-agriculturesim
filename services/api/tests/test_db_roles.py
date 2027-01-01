"""Least-privilege PostgreSQL role enforcement tests (SEC-06)."""

import pytest
from psycopg.errors import InsufficientPrivilege
from sqlalchemy import Engine, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.roles import ensure_login_roles, validate_role_name
from app.domain import PublicationAudience
from app.services.spatial import get_layer as get_layer_out
from app.services.spatial import list_layers
from app.services.terrain import terrain_status


def test_validate_role_name_rejects_unsafe_identifiers() -> None:
    assert validate_role_name("bdtwin_api_user") == "bdtwin_api_user"
    for bad in ["", "BadCaps", "1starts_num", "role; DROP TABLE x;", "has-dash", "a"]:
        with pytest.raises(ValueError):
            validate_role_name(bad)


def test_ingest_database_url_optional_in_settings() -> None:
    s1 = Settings(database_url="postgresql+psycopg://u:p@localhost:5432/db", ingest_database_url="")
    assert s1.ingest_database_url is None
    s2 = Settings(
        database_url="postgresql+psycopg://api:p@localhost:5432/db",
        ingest_database_url="postgresql+psycopg://ingest:p@localhost:5432/db",
    )
    assert str(s2.ingest_database_url).startswith("postgresql+psycopg://ingest:")


def _assert_insufficient_privilege(exc_info: pytest.ExceptionInfo[ProgrammingError]) -> None:
    orig = exc_info.value.orig
    assert isinstance(orig, InsufficientPrivilege) or getattr(orig, "sqlstate", None) == "42501"


@pytest.mark.integration
def test_group_roles_exist_and_are_nologin(db_engine: Engine) -> None:
    with db_engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT rolname, rolcanlogin, rolsuper "
                "FROM pg_roles WHERE rolname IN ('bdtwin_owner', 'bdtwin_ingest', 'bdtwin_api') "
                "ORDER BY rolname"
            )
        ).all()
    assert [(r[0], r[1], r[2]) for r in rows] == [
        ("bdtwin_api", False, False),
        ("bdtwin_ingest", False, False),
        ("bdtwin_owner", False, False),
    ]


@pytest.mark.integration
def test_bdtwin_api_role_is_strictly_read_only(db_engine: Engine, demo_loaded: Session) -> None:
    with db_engine.connect() as conn:
        trans = conn.begin()
        try:
            conn.execute(text("SET LOCAL ROLE bdtwin_api"))

            # Health checks and catalog/geography reads must succeed.
            assert conn.execute(text("SELECT postgis_lib_version()")).scalar_one()
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            assert conn.execute(text("SELECT count(*) FROM sources")).scalar_one() >= 1
            assert conn.execute(text("SELECT count(*) FROM admin_units")).scalar_one() >= 1
            assert conn.execute(text("SELECT count(*) FROM spatial_layers")).scalar_one() >= 1

            # INSERT must fail.
            with conn.begin_nested() as sp:
                with pytest.raises(ProgrammingError) as exc_ins:
                    conn.execute(
                        text(
                            "INSERT INTO sources (slug, name, publisher, is_demo) "
                            "VALUES ('sec06-api-test', 'Test', 'Test', false)"
                        )
                    )
                _assert_insufficient_privilege(exc_ins)
                sp.rollback()

            # UPDATE must fail.
            with conn.begin_nested() as sp:
                with pytest.raises(ProgrammingError) as exc_upd:
                    conn.execute(text("UPDATE sources SET name = 'Tampered'"))
                _assert_insufficient_privilege(exc_upd)
                sp.rollback()

            # DELETE must fail.
            with conn.begin_nested() as sp:
                with pytest.raises(ProgrammingError) as exc_del:
                    conn.execute(text("DELETE FROM sources"))
                _assert_insufficient_privilege(exc_del)
                sp.rollback()

            # TRUNCATE must fail.
            with conn.begin_nested() as sp:
                with pytest.raises(ProgrammingError) as exc_trunc:
                    conn.execute(text("TRUNCATE sources CASCADE"))
                _assert_insufficient_privilege(exc_trunc)
                sp.rollback()

            # DDL must fail.
            with conn.begin_nested() as sp:
                with pytest.raises(ProgrammingError) as exc_ddl:
                    conn.execute(text("CREATE TABLE sec06_api_forbidden (id int)"))
                _assert_insufficient_privilege(exc_ddl)
                sp.rollback()
        finally:
            trans.rollback()


@pytest.mark.integration
def test_bdtwin_ingest_role_allows_dml_but_blocks_delete_and_ddl(
    db_engine: Engine, demo_loaded: Session
) -> None:
    with db_engine.connect() as conn:
        trans = conn.begin()
        try:
            conn.execute(text("SET LOCAL ROLE bdtwin_ingest"))

            # SELECT, INSERT, and UPDATE (with sequence usage) must succeed.
            new_id = conn.execute(
                text(
                    "INSERT INTO sources (slug, name, publisher, is_demo) "
                    "VALUES ('sec06-ingest-test', 'Ingest Source', 'Test', false) "
                    "RETURNING id"
                )
            ).scalar_one()
            assert isinstance(new_id, int)
            conn.execute(
                text("UPDATE sources SET name = 'Ingest Updated' WHERE id = :id"),
                {"id": new_id},
            )
            updated = conn.execute(
                text("SELECT name FROM sources WHERE id = :id"), {"id": new_id}
            ).scalar_one()
            assert updated == "Ingest Updated"

            # DELETE must fail.
            with conn.begin_nested() as sp:
                with pytest.raises(ProgrammingError) as exc_del:
                    conn.execute(text("DELETE FROM sources WHERE id = :id"), {"id": new_id})
                _assert_insufficient_privilege(exc_del)
                sp.rollback()

            # DDL must fail.
            with conn.begin_nested() as sp:
                with pytest.raises(ProgrammingError) as exc_ddl:
                    conn.execute(text("CREATE TABLE sec06_ingest_forbidden (id int)"))
                _assert_insufficient_privilege(exc_ddl)
                sp.rollback()
        finally:
            trans.rollback()


_INSERT_METRIC = text(
    "INSERT INTO admin_unit_metrics (admin_unit_id, metric_code, value, unit, period_label, "
    "data_nature, dataset_id, ingestion_run_id, is_demo) "
    "SELECT u.id, 'area_km2', :v, 'km2', 'static', 'estimated', b.dataset_id, r.id, true "
    "FROM admin_units u JOIN boundary_versions b ON b.id = u.boundary_version_id "
    "JOIN ingestion_runs r ON r.dataset_id = b.dataset_id WHERE u.code = 'DEMO-A1' "
    "ORDER BY r.id LIMIT 1 "
    "ON CONFLICT (admin_unit_id, metric_code) DO UPDATE SET value = EXCLUDED.value"
)


@pytest.mark.integration
def test_unit_metrics_are_read_only_for_api_and_upsert_only_for_ingest(
    db_engine: Engine, demo_loaded: Session
) -> None:
    with db_engine.connect() as conn:
        trans = conn.begin()
        try:
            conn.execute(text("SET LOCAL ROLE bdtwin_ingest"))
            conn.execute(_INSERT_METRIC, {"v": 1.0})
            conn.execute(_INSERT_METRIC, {"v": 2.0})
            assert conn.execute(text("SELECT value FROM admin_unit_metrics")).scalar_one() == 2.0
            with conn.begin_nested() as sp:
                with pytest.raises(ProgrammingError) as exc_del:
                    conn.execute(text("DELETE FROM admin_unit_metrics"))
                _assert_insufficient_privilege(exc_del)
                sp.rollback()
            conn.execute(text("SET LOCAL ROLE bdtwin_api"))
            assert conn.execute(text("SELECT value FROM admin_unit_metrics")).scalar_one() == 2.0
            with conn.begin_nested() as sp:
                with pytest.raises(ProgrammingError) as exc_ins:
                    conn.execute(_INSERT_METRIC, {"v": 3.0})
                _assert_insufficient_privilege(exc_ins)
                sp.rollback()
        finally:
            trans.rollback()


@pytest.mark.integration
def test_default_privileges_apply_to_future_tables(db_engine: Engine) -> None:
    with db_engine.connect() as conn:
        trans = conn.begin()
        try:
            conn.execute(text("CREATE TABLE sec06_future_probe (id serial PRIMARY KEY, val text)"))
            conn.execute(text("INSERT INTO sec06_future_probe (val) VALUES ('ok')"))

            # API role can SELECT on future tables, cannot INSERT.
            with conn.begin_nested() as sp:
                conn.execute(text("SET LOCAL ROLE bdtwin_api"))
                assert conn.execute(text("SELECT val FROM sec06_future_probe")).scalar_one() == "ok"
                with pytest.raises(ProgrammingError) as exc:
                    conn.execute(text("INSERT INTO sec06_future_probe (val) VALUES ('no')"))
                _assert_insufficient_privilege(exc)
                sp.rollback()

            # Ingest role can INSERT/UPDATE on future tables, cannot DELETE.
            with conn.begin_nested() as sp:
                conn.execute(text("SET LOCAL ROLE bdtwin_ingest"))
                conn.execute(text("INSERT INTO sec06_future_probe (val) VALUES ('ingested')"))
                with pytest.raises(ProgrammingError) as exc:
                    conn.execute(text("DELETE FROM sec06_future_probe"))
                _assert_insufficient_privilege(exc)
                sp.rollback()
        finally:
            trans.rollback()


@pytest.mark.integration
def test_ensure_login_roles_creates_non_superuser_members(db_engine: Engine) -> None:
    res = ensure_login_roles(
        db_engine,
        api_user="bdtwin_api_test_user",
        api_password="test-only-api-password-1234",
        ingest_user="bdtwin_ingest_test_user",
        ingest_password="test-only-ingest-password-1234",
    )
    assert res["bdtwin_api_test_user"] in {"created", "updated"}
    assert res["bdtwin_ingest_test_user"] in {"created", "updated"}

    with db_engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
                "pg_has_role(rolname, 'bdtwin_api', 'MEMBER') AS is_api, "
                "pg_has_role(rolname, 'bdtwin_ingest', 'MEMBER') AS is_ingest "
                "FROM pg_roles "
                "WHERE rolname IN ('bdtwin_api_test_user', 'bdtwin_ingest_test_user') "
                "ORDER BY rolname"
            )
        ).all()
        assert [tuple(r) for r in rows] == [
            ("bdtwin_api_test_user", True, False, False, False, True, False),
            ("bdtwin_ingest_test_user", True, False, False, False, False, True),
        ]

    # Clean up test-only login roles.
    with db_engine.begin() as conn:
        conn.execute(text("DROP ROLE IF EXISTS bdtwin_api_test_user"))
        conn.execute(text("DROP ROLE IF EXISTS bdtwin_ingest_test_user"))


@pytest.mark.integration
def test_spatial_read_services_succeed_under_read_only_api_role(demo_loaded: Session) -> None:
    """GET service paths must never attempt writes (caught by bdtwin_api role)."""
    demo_loaded.execute(text("SET LOCAL ROLE bdtwin_api"))
    layers = list_layers(demo_loaded, PublicationAudience.INTERNAL)
    assert any(layer.slug == "admin-boundaries" for layer in layers)
    admin = get_layer_out(demo_loaded, "admin-boundaries", PublicationAudience.INTERNAL)
    assert admin.available is True
    status = terrain_status(demo_loaded, PublicationAudience.INTERNAL)
    assert status.slug == "terrain"
