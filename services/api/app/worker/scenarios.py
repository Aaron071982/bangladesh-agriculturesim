"""Phase 6 Redis background job queue & async scenario worker (PLAT-13, SIM-03)."""

from __future__ import annotations

import logging
import time

import redis

from app.config import Settings, get_settings
from app.db.session import get_ingest_sessionmaker
from app.services.phase6 import execute_simulation_run

logger = logging.getLogger(__name__)
SCENARIO_QUEUE_KEY = "bdtwin:scenario_jobs"


def enqueue_simulation_run(run_id: int, settings: Settings | None = None) -> bool:
    """Push a simulation run ID onto the Redis queue. Returns False when Redis is unavailable."""
    resolved = settings or get_settings()
    if not resolved.redis_url:
        return False
    try:
        client = redis.Redis.from_url(
            resolved.redis_url,
            socket_connect_timeout=1.5,
            socket_timeout=2.0,
            decode_responses=True,
        )
        try:
            client.rpush(SCENARIO_QUEUE_KEY, str(run_id))
            return True
        finally:
            client.close()
    except Exception:
        logger.warning("redis_enqueue_failed_falling_back_sync", extra={"run_id": run_id})
        return False


def run_worker_loop(
    *,
    settings: Settings | None = None,
    poll_timeout_s: int = 5,
    once: bool = False,
) -> int:
    """Blocking worker loop consuming queued simulation run IDs from Redis."""
    resolved = settings or get_settings()
    if not resolved.redis_url:
        raise RuntimeError("REDIS_URL must be configured to run the scenario worker.")

    client = redis.Redis.from_url(
        resolved.redis_url,
        socket_connect_timeout=5.0,
        socket_timeout=poll_timeout_s + 5.0,
        decode_responses=True,
    )
    logger.info("scenario_worker_started", extra={"queue": SCENARIO_QUEUE_KEY})
    processed = 0
    try:
        while True:
            try:
                item = client.blpop([SCENARIO_QUEUE_KEY], timeout=poll_timeout_s)
            except redis.RedisError as exc:
                logger.warning("scenario_worker_redis_error", extra={"error": str(exc)})
                if once:
                    break
                time.sleep(2.0)
                continue

            if not isinstance(item, (tuple, list)) or len(item) != 2:
                if once:
                    break
                continue

            _queue, raw_id = item[0], item[1]
            try:
                run_id = int(raw_id)
            except ValueError:
                logger.warning("scenario_worker_invalid_payload", extra={"payload": raw_id})
                continue

            with get_ingest_sessionmaker()() as session:
                try:
                    execute_simulation_run(session, run_id)
                    session.commit()
                    processed += 1
                    logger.info("scenario_worker_run_finished", extra={"run_id": run_id})
                except Exception as exc:
                    session.rollback()
                    logger.exception(
                        "scenario_worker_run_crashed",
                        extra={"run_id": run_id, "error": str(exc)},
                    )
            if once:
                break
    finally:
        client.close()
    return processed
