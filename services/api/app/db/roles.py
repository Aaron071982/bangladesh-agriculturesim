"""Idempotent provisioning for least-privilege PostgreSQL login roles (SEC-06).

The Alembic migration creates the NOLOGIN group roles (``bdtwin_owner``, ``bdtwin_ingest``,
``bdtwin_api``) and their schema/table/default privileges. This module creates or updates
the non-superuser LOGIN roles that inherit those groups using environment-supplied secrets.
Passwords are never logged or returned.
"""

from __future__ import annotations

import logging
import re

from psycopg import sql
from sqlalchemy import Engine

logger = logging.getLogger(__name__)

_ROLE_RE = re.compile(r"^[a-z][a-z0-9_]{1,62}$")
_GROUP_ROLES = ("bdtwin_owner", "bdtwin_ingest", "bdtwin_api")


def validate_role_name(name: str) -> str:
    if not _ROLE_RE.match(name):
        raise ValueError(f"Invalid PostgreSQL role identifier: {name!r}")
    return name


def _ensure_login_role(
    engine: Engine,
    *,
    login_role: str,
    password: str,
    group_role: str,
) -> str:
    validate_role_name(login_role)
    validate_role_name(group_role)
    if group_role not in _GROUP_ROLES:
        raise ValueError(f"Unsupported group role: {group_role!r}")
    if not password or len(password) < 8:
        raise ValueError(f"Password for role {login_role!r} must be at least 8 characters")

    raw_conn = engine.raw_connection()
    try:
        cur = raw_conn.cursor()
        try:
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (group_role,))
            if cur.fetchone() is None:
                raise RuntimeError(
                    f"Group role {group_role!r} does not exist. Run Alembic migrations first."
                )

            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (login_role,))
            exists = cur.fetchone() is not None
            if exists:
                stmt = sql.SQL(
                    "ALTER ROLE {role} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                    "INHERIT PASSWORD {pwd}"
                ).format(role=sql.Identifier(login_role), pwd=sql.Literal(password))
                action = "updated"
            else:
                stmt = sql.SQL(
                    "CREATE ROLE {role} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                    "INHERIT PASSWORD {pwd}"
                ).format(role=sql.Identifier(login_role), pwd=sql.Literal(password))
                action = "created"
            cur.execute(stmt)
            cur.execute(
                sql.SQL("GRANT {group} TO {role}").format(
                    group=sql.Identifier(group_role),
                    role=sql.Identifier(login_role),
                )
            )
        finally:
            cur.close()
        raw_conn.commit()
    except Exception:
        raw_conn.rollback()
        raise
    finally:
        raw_conn.close()

    logger.info(
        "db_login_role_ensured",
        extra={"role": login_role, "group": group_role, "action": action},
    )
    return action


def ensure_login_roles(
    engine: Engine,
    *,
    api_user: str | None = None,
    api_password: str | None = None,
    ingest_user: str | None = None,
    ingest_password: str | None = None,
) -> dict[str, str]:
    """Ensure API (read-only) and ingest (DML-only) login roles exist with current passwords."""
    results: dict[str, str] = {}
    if api_user and api_password:
        results[api_user] = _ensure_login_role(
            engine,
            login_role=api_user,
            password=api_password,
            group_role="bdtwin_api",
        )
    if ingest_user and ingest_password:
        results[ingest_user] = _ensure_login_role(
            engine,
            login_role=ingest_user,
            password=ingest_password,
            group_role="bdtwin_ingest",
        )
    return results
