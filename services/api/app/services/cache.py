"""Two-tier read-through response cache (L1 in-process TTL + L2 Redis) for fast API responses.

Only caches explicitly allowlisted read-only GET routes (HTTP 200 JSON responses). Disabled
automatically in `APP_ENV=test` so unit and integration tests always hit live DB state.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from typing import Any

import redis
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import AppEnv, Settings, get_settings

logger = logging.getLogger("bdtwin.cache")

# Exact paths & prefixes eligible for read-through caching (seconds TTL).
_EXACT_TTL_SECONDS: dict[str, int] = {
    "/api/v1/crops/summary": 180,
    "/api/v1/economics/summary": 180,
    "/api/v1/economics/forecasts": 180,
    "/api/v1/water/summary": 180,
    "/api/v1/food-balance/summary": 180,
    "/api/v1/forecasts/drift": 180,
    "/api/v1/forecasts/models": 180,
    "/api/v1/analytics/alerts": 120,
    "/api/v1/analytics/timeline": 180,
    "/api/v1/analytics/optimize": 120,
    "/api/v1/analytics/sensitivity": 120,
    "/api/v1/admin-units/summary": 180,
    "/api/v1/admin-units/geojson": 180,
    "/api/v1/admin-units": 120,
    "/api/v1/spatial/layers": 120,
    "/api/v1/spatial/terrain/status": 120,
    "/api/v1/spatial/terrain/national-status": 120,
}
_PREFIX_TTL_SECONDS: tuple[tuple[str, int], ...] = (
    ("/api/v1/reports/district/", 180),
    ("/api/v1/analytics/explain/", 120),
    ("/api/v1/spatial/layers/", 120),
    ("/api/v1/admin-units/", 180),
)


def _ttl_for_path(path: str) -> int | None:
    if path in _EXACT_TTL_SECONDS:
        return _EXACT_TTL_SECONDS[path]
    for prefix, ttl in _PREFIX_TTL_SECONDS:
        if path.startswith(prefix):
            return ttl
    return None


class TwoTierCache:
    """Thread-safe L1 memory cache backed by optional L2 Redis shared across API replicas."""

    def __init__(self, *, max_entries: int = 256) -> None:
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._l1: dict[str, tuple[float, bytes, str]] = {}
        self._redis: redis.Redis | None = None
        self._redis_url: str | None = None

    def _get_redis(self, url: str | None) -> redis.Redis | None:
        if not url:
            return None
        if self._redis is None or self._redis_url != url:
            try:
                self._redis = redis.Redis.from_url(
                    url, socket_timeout=0.35, socket_connect_timeout=0.35
                )
                self._redis_url = url
            except Exception:
                return None
        return self._redis

    def clear(self) -> None:
        with self._lock:
            self._l1.clear()

    def get(self, key: str, redis_url: str | None) -> tuple[bytes, str, str] | None:
        now = time.monotonic()
        with self._lock:
            hit = self._l1.get(key)
            if hit is not None:
                expires_at, body, content_type = hit
                if expires_at > now:
                    return body, content_type, "HIT-L1"
                del self._l1[key]

        client = self._get_redis(redis_url)
        if client is None:
            return None
        try:
            raw = client.get(f"bdtwin:resp:{key}")
            if isinstance(raw, bytes):
                decoded: dict[str, Any] = json.loads(raw.decode("utf-8"))
                body = str(decoded["body"]).encode("utf-8")
                ct = str(decoded.get("content_type") or "application/json")
                with self._lock:
                    self._l1[key] = (now + 30.0, body, ct)
                return body, ct, "HIT-L2"
        except Exception:
            logger.debug("redis_cache_read_skipped", extra={"cache_key": key})
        return None

    def set(
        self, key: str, body: bytes, content_type: str, ttl_seconds: int, redis_url: str | None
    ) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._l1) >= self._max_entries:
                oldest = min(self._l1.items(), key=lambda kv: kv[1][0])[0]
                del self._l1[oldest]
            self._l1[key] = (now + ttl_seconds, body, content_type)

        client = self._get_redis(redis_url)
        if client is None:
            return
        try:
            envelope = json.dumps(
                {"body": body.decode("utf-8"), "content_type": content_type}
            ).encode("utf-8")
            client.setex(f"bdtwin:resp:{key}", ttl_seconds, envelope)
        except Exception:
            logger.debug("redis_cache_write_skipped", extra={"cache_key": key})


_DEFAULT_CACHE = TwoTierCache()


def get_response_cache() -> TwoTierCache:
    return _DEFAULT_CACHE


class ResponseCacheMiddleware:
    """ASGI read-through cache for allowlisted read-only JSON GET routes."""

    def __init__(self, app: ASGIApp, *, settings: Settings | None = None) -> None:
        self.app = app
        self._settings = settings

    def _resolve_settings(self, scope: Scope) -> Settings:
        if self._settings is not None:
            return self._settings
        app_obj = scope.get("app")
        state = getattr(app_obj, "state", None)
        st = getattr(state, "settings", None)
        return st if isinstance(st, Settings) else get_settings()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        settings = self._resolve_settings(scope)
        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        ttl = _ttl_for_path(path) if method == "GET" else None

        if (
            ttl is None
            or not settings.response_cache_enabled
            or settings.app_env == AppEnv.TEST
            or (settings.internal_access_token or "").strip()
        ):
            await self.app(scope, receive, send)
            return

        qs = (scope.get("query_string") or b"").decode(errors="ignore")
        raw_key = f"{settings.spatial_audience.value}:{path}?{qs}"
        cache_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:32]
        cache = get_response_cache()

        cached = cache.get(cache_key, settings.redis_url)
        if cached is not None:
            body, content_type, hit_tier = cached
            headers = [
                (b"content-type", content_type.encode("utf-8")),
                (b"content-length", str(len(body)).encode("utf-8")),
                (b"x-cache", hit_tier.encode("utf-8")),
                (b"cache-control", f"private, max-age={min(ttl, 60)}".encode()),
            ]
            await send({"type": "http.response.start", "status": 200, "headers": headers})
            await send({"type": "http.response.body", "body": body})
            return

        status_code = 500
        content_type = "application/json"
        chunks: list[bytes] = []

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code, content_type
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                hdrs = list(message.get("headers", []))
                for k, v in hdrs:
                    if k.lower() == b"content-type":
                        content_type = v.decode(errors="ignore")
                hdrs.append((b"x-cache", b"MISS"))
                message["headers"] = hdrs
            elif message["type"] == "http.response.body" and status_code == 200:
                chunk = message.get("body", b"")
                if chunk:
                    chunks.append(chunk)
                if not message.get("more_body", False) and "json" in content_type.lower():
                    full = b"".join(chunks)
                    if full and len(full) <= 2_000_000:
                        cache.set(cache_key, full, content_type, ttl, settings.redis_url)
            await send(message)

        await self.app(scope, receive, send_wrapper)
