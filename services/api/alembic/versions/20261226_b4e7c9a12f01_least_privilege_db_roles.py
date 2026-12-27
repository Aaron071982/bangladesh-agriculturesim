"""Least-privilege database group roles (SEC-06).

Creates three NOLOGIN group roles idempotently:
- ``bdtwin_owner``: schema owner privileges for Alembic migrations.
- ``bdtwin_ingest``: SELECT, INSERT, UPDATE on catalog/geography/spatial tables and
  USAGE, SELECT on sequences for the operator CLI. No DELETE, TRUNCATE, or DDL.
- ``bdtwin_api``: SELECT only on all tables (including future tables via ALTER DEFAULT
  PRIVILEGES) for the read-only FastAPI process.

PostgreSQL roles are cluster-global, so ``downgrade()`` revokes grants in the current
database without dropping roles that may still be referenced by sibling databases
(e.g. ``bdtwin`` alongside ``bdtwin_test``).

Revision ID: b4e7c9a12f01
Revises: c2e0a11a7e25
Create Date: 2026-12-26 21:45:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b4e7c9a12f01"
down_revision: str | None = "c2e0a11a7e25"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bdtwin_owner') THEN
                CREATE ROLE bdtwin_owner NOLOGIN;
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bdtwin_ingest') THEN
                CREATE ROLE bdtwin_ingest NOLOGIN;
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bdtwin_api') THEN
                CREATE ROLE bdtwin_api NOLOGIN;
            END IF;
        END
        $$;
        """
    )

    # Disallow unprivileged users from creating objects in public.
    op.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC;")

    # Database connect grants apply to the current database only.
    op.execute(
        """
        DO $$
        BEGIN
            EXECUTE format(
                'GRANT CONNECT ON DATABASE %I TO bdtwin_owner, bdtwin_ingest, bdtwin_api',
                current_database()
            );
        END
        $$;
        """
    )

    # Owner group: full schema/table/sequence privileges.
    op.execute("GRANT ALL PRIVILEGES ON SCHEMA public TO bdtwin_owner;")
    op.execute("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO bdtwin_owner;")
    op.execute("GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO bdtwin_owner;")
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL PRIVILEGES ON TABLES TO bdtwin_owner;"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT ALL PRIVILEGES ON SEQUENCES TO bdtwin_owner;"
    )

    # Ingest group: DML (SELECT, INSERT, UPDATE) + sequence usage; no DELETE/TRUNCATE/DDL.
    op.execute("GRANT USAGE ON SCHEMA public TO bdtwin_ingest;")
    op.execute("GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO bdtwin_ingest;")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO bdtwin_ingest;")
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT SELECT, INSERT, UPDATE ON TABLES TO bdtwin_ingest;"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT USAGE, SELECT ON SEQUENCES TO bdtwin_ingest;"
    )

    # API group: strictly read-only (SELECT only) on existing and future tables.
    op.execute("GRANT USAGE ON SCHEMA public TO bdtwin_api;")
    op.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO bdtwin_api;")
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO bdtwin_api;")


def downgrade() -> None:
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE SELECT ON TABLES FROM bdtwin_api;")
    op.execute("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM bdtwin_api;")
    op.execute("REVOKE USAGE ON SCHEMA public FROM bdtwin_api;")

    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "REVOKE USAGE, SELECT ON SEQUENCES FROM bdtwin_ingest;"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "REVOKE SELECT, INSERT, UPDATE ON TABLES FROM bdtwin_ingest;"
    )
    op.execute("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM bdtwin_ingest;")
    op.execute("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM bdtwin_ingest;")
    op.execute("REVOKE USAGE ON SCHEMA public FROM bdtwin_ingest;")

    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "REVOKE ALL PRIVILEGES ON SEQUENCES FROM bdtwin_owner;"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "REVOKE ALL PRIVILEGES ON TABLES FROM bdtwin_owner;"
    )
    op.execute("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM bdtwin_owner;")
    op.execute("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM bdtwin_owner;")
    op.execute("REVOKE ALL PRIVILEGES ON SCHEMA public FROM bdtwin_owner;")

    op.execute(
        """
        DO $$
        BEGIN
            EXECUTE format(
                'REVOKE CONNECT ON DATABASE %I FROM bdtwin_owner, bdtwin_ingest, bdtwin_api',
                current_database()
            );
        END
        $$;
        """
    )
