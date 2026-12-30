"""Unit tests for TwoTierCache and ResponseCacheMiddleware."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import AppEnv, Settings
from app.services.cache import ResponseCacheMiddleware, TwoTierCache, get_response_cache


def test_two_tier_cache_l1_hit_and_eviction() -> None:
    cache = TwoTierCache(max_entries=2)
    assert cache.get("k1", None) is None

    cache.set("k1", b'{"a":1}', "application/json", 60, None)
    hit = cache.get("k1", None)
    assert hit is not None
    body, ct, tier = hit
    assert body == b'{"a":1}'
    assert ct == "application/json"
    assert tier == "HIT-L1"

    cache.set("k2", b'{"b":2}', "application/json", 120, None)
    cache.set("k3", b'{"c":3}', "application/json", 180, None)
    # k1 had the earliest expiry so it was evicted when inserting k3
    assert cache.get("k1", None) is None
    assert cache.get("k2", None) is not None
    assert cache.get("k3", None) is not None


def test_response_cache_middleware_caches_allowlisted_get_and_bypasses_mutations() -> None:
    get_response_cache().clear()
    calls = {"summary": 0, "post": 0, "other": 0}

    app = FastAPI()
    settings = Settings(
        app_env=AppEnv.DEVELOPMENT,
        response_cache_enabled=True,
        redis_url="",
        internal_access_token="",
    )
    app.add_middleware(ResponseCacheMiddleware, settings=settings)

    @app.get("/api/v1/crops/summary")
    def crops_summary() -> dict[str, int]:
        calls["summary"] += 1
        return {"count": calls["summary"]}

    @app.post("/api/v1/crops/summary")
    def crops_post() -> dict[str, int]:
        calls["post"] += 1
        return {"count": calls["post"]}

    @app.get("/api/v1/uncached")
    def uncached() -> dict[str, int]:
        calls["other"] += 1
        return {"count": calls["other"]}

    with TestClient(app) as client:
        r1 = client.get("/api/v1/crops/summary")
        assert r1.status_code == 200
        assert r1.headers.get("x-cache") == "MISS"
        assert r1.json() == {"count": 1}

        r2 = client.get("/api/v1/crops/summary")
        assert r2.status_code == 200
        assert r2.headers.get("x-cache") == "HIT-L1"
        assert r2.json() == {"count": 1}
        assert calls["summary"] == 1

        # Distinct query string gets its own cache key
        r3 = client.get("/api/v1/crops/summary?crop=rice_boro")
        assert r3.status_code == 200
        assert r3.headers.get("x-cache") == "MISS"
        assert r3.json() == {"count": 2}

        # POST is never cached
        p1 = client.post("/api/v1/crops/summary")
        p2 = client.post("/api/v1/crops/summary")
        assert p1.json() == {"count": 1}
        assert p2.json() == {"count": 2}
        assert "x-cache" not in p1.headers

        # Non-allowlisted GET is never cached
        u1 = client.get("/api/v1/uncached")
        u2 = client.get("/api/v1/uncached")
        assert u1.json() == {"count": 1}
        assert u2.json() == {"count": 2}
        assert "x-cache" not in u1.headers


def test_response_cache_middleware_disabled_in_test_env() -> None:
    get_response_cache().clear()
    calls = {"n": 0}
    app = FastAPI()
    settings = Settings(app_env=AppEnv.TEST, response_cache_enabled=True, redis_url="")
    app.add_middleware(ResponseCacheMiddleware, settings=settings)

    @app.get("/api/v1/crops/summary")
    def crops_summary() -> dict[str, int]:
        calls["n"] += 1
        return {"count": calls["n"]}

    with TestClient(app) as client:
        assert client.get("/api/v1/crops/summary").json() == {"count": 1}
        assert client.get("/api/v1/crops/summary").json() == {"count": 2}
