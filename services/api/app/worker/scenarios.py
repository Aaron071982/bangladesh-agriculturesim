"""Phase 6 Redis background job queue & async scenario worker (PLAT-13, SIM-03)."""

from __future__ import annotations

import logging
import time
from collections import deque
from collections.abc import Callable

import redis
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.session import get_ingest_sessionmaker
from app.services.simulation_batch import process_run, reconcile_batches

logger = logging.getLogger(__name__)
SCENARIO_QUEUE_KEY = "bdtwin:scenario_jobs"
RECONCILE_EVERY_S = 30.0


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


def queue_available(settings: Settings | None = None) -> bool:
    resolved = settings or get_settings()
    if not resolved.redis_url:
        return False
    try:
        client = redis.Redis.from_url(
            resolved.redis_url, socket_connect_timeout=1.5, socket_timeout=2.0
        )
        try:
            return bool(client.ping())
        finally:
            client.close()
    except redis.RedisError:
        return False


def dispatch_run(
    session: Session, run_id: int, settings: Settings | None = None, *, sync: bool = False
) -> None:
    """Hand a run to the worker, or work through it and what follows from it right here."""
    pending = deque([run_id])
    while pending:
        current = pending.popleft()
        if sync or not enqueue_simulation_run(current, settings):
            pending.extend(process_run(session, current))


def finish_active_batches(session: Session) -> None:
    """Without a queue no worker will pick up an interrupted batch, so finish it here."""
    for run_id in reconcile_batches(session):
        dispatch_run(session, run_id, sync=True)


def _requeue_unfinished(client: redis.Redis) -> None:
    """Put back work that was lost. Only when the queue is empty, so nothing is queued twice."""
    if client.llen(SCENARIO_QUEUE_KEY):
        return
    with get_ingest_sessionmaker()() as session:
        unfinished = reconcile_batches(session)
    if unfinished:
        client.rpush(SCENARIO_QUEUE_KEY, *map(str, unfinished))
        logger.info("scenario_worker_requeued", extra={"count": len(unfinished)})


def run_worker_loop(
    *,
    settings: Settings | None = None,
    poll_timeout_s: int = 5,
    once: bool = False,
    should_stop: Callable[[], bool] = lambda: False,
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
    next_reconcile = 0.0
    try:
        while not should_stop():
            try:
                if time.monotonic() >= next_reconcile:
                    next_reconcile = time.monotonic() + RECONCILE_EVERY_S
                    _requeue_unfinished(client)
                item = client.blpop([SCENARIO_QUEUE_KEY], timeout=poll_timeout_s)
            except (redis.RedisError, SQLAlchemyError) as exc:
                logger.warning("scenario_worker_poll_error", extra={"error": str(exc)})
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
                    following = process_run(session, run_id)
                    if following:
                        client.rpush(SCENARIO_QUEUE_KEY, *map(str, following))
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
