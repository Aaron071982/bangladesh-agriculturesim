"""Dependency checks for the readiness endpoint.

The database (with PostGIS and migrations at head) is required. Redis and object storage are
reported but only fail readiness if they are configured and unreachable.
"""

import logging
import time
from collections.abc import Callable
from pathlib import Path

import httpx
import redis
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text

from app.config import Settings
from app.etl.volume import verify_data_root
from app.schemas.health import DependencyCheck, ReadinessOut

logger = logging.getLogger(__name__)

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def _timed(name: str, fn: Callable[[], str | None], *, verbose: bool) -> DependencyCheck:
    """Run a check. Exception text (hosts, ports, revisions) is only returned when `verbose`;
    otherwise it goes to the server log and callers see a generic message."""
    start = time.perf_counter()
    try:
        detail = fn()
    except Exception as exc:
        logger.warning("dependency_check_failed", extra={"dependency": name, "error": str(exc)})
        return DependencyCheck(
            name=name,
            status="error",
            latency_ms=round((time.perf_counter() - start) * 1000, 2),
            detail=f"{type(exc).__name__}: {exc}"[:300] if verbose else "unavailable",
        )
    return DependencyCheck(
        name=name,
        status="ok",
        latency_ms=round((time.perf_counter() - start) * 1000, 2),
        detail=detail if verbose else None,
    )


def alembic_head_revision() -> str | None:
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(ALEMBIC_INI.parent / "alembic"))
    return ScriptDirectory.from_config(cfg).get_current_head()


def check_database(engine: Engine, *, verbose: bool = True) -> DependencyCheck:
    def run() -> str:
        with engine.connect() as conn:
            postgis = conn.execute(text("SELECT postgis_lib_version()")).scalar_one()
        return f"PostGIS {postgis}"

    return _timed("database", run, verbose=verbose)


def check_migrations(engine: Engine, *, verbose: bool = True) -> DependencyCheck:
    def run() -> str:
        head = alembic_head_revision()
        with engine.connect() as conn:
            current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        if current != head:
            raise RuntimeError(f"database at revision {current!r}, expected head {head!r}")
        return f"at head {head}"

    return _timed("migrations", run, verbose=verbose)


def check_redis(settings: Settings) -> DependencyCheck:
    if not settings.redis_url:
        return DependencyCheck(name="redis", status="not_configured")
    url = settings.redis_url

    def run() -> None:
        client = redis.Redis.from_url(
            url,
            socket_timeout=settings.health_check_timeout_seconds,
            socket_connect_timeout=settings.health_check_timeout_seconds,
        )
        try:
            client.ping()
        finally:
            client.close()

    return _timed("redis", run, verbose=settings.is_local)


def check_object_storage(settings: Settings) -> DependencyCheck:
    if not settings.object_storage_endpoint:
        return DependencyCheck(name="object_storage", status="not_configured")
    url = settings.object_storage_endpoint.rstrip("/") + "/minio/health/live"

    def run() -> None:
        resp = httpx.get(url, timeout=settings.health_check_timeout_seconds)
        resp.raise_for_status()

    return _timed("object_storage", run, verbose=settings.is_local)


def check_data_volume(settings: Settings) -> DependencyCheck:
    if not (settings.data_volume_uuid or "").strip():
        return DependencyCheck(name="data_volume", status="not_configured")

    def run() -> str:
        data_root = settings.resolved_data_root()
        identity = verify_data_root(data_root, expected_uuid=settings.data_volume_uuid)
        uuid = identity["volume_uuid"] if identity else settings.data_volume_uuid
        return f"volume {uuid} at {data_root}"

    return _timed("data_volume", run, verbose=settings.is_local)


def readiness(engine: Engine, settings: Settings) -> ReadinessOut:
    checks = [
        check_database(engine, verbose=settings.is_local),
        check_migrations(engine, verbose=settings.is_local),
        check_redis(settings),
        check_object_storage(settings),
        check_data_volume(settings),
    ]
    ready = all(c.status != "error" for c in checks)
    return ReadinessOut(status="ready" if ready else "not_ready", checks=checks)
