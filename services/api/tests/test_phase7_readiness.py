"""Unit and integration tests for Phase 7 operational readiness (FCST-08, PLAT-12/15/17, SEC-10)."""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import AppEnv, Settings
from app.db.models import Crop, Dataset, Forecast, ModelVersion, Source
from app.domain import (
    CropSeason,
    DataNature,
    ForecastHorizonType,
    IngestionStatus,
    TemporalResolution,
)
from app.main import create_app
from app.services import drift, freshness, object_storage
from app.services.metrics import get_metrics_registry, normalize_route_path
from app.services.rate_limit import get_rate_limiter


@dataclass
class _FakeMinioObj:
    object_name: str
    size: int
    last_modified: datetime
    etag: str = "etag123"
    content_type: str = "application/json"


class _FakeMinioClient:
    def __init__(self, *, bucket_present: bool = True) -> None:
        self.bucket_present = bucket_present
        self.objects: dict[str, tuple[bytes, dict[str, str], str]] = {}

    def bucket_exists(self, bucket: str) -> bool:
        return self.bucket_present

    def make_bucket(self, bucket: str) -> None:
        self.bucket_present = True

    def put_object(
        self,
        bucket: str,
        key: str,
        data: io.BytesIO,
        *,
        length: int,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
    ) -> None:
        self.objects[key] = (data.read(length), dict(metadata or {}), content_type)

    def list_objects(
        self, bucket: str, prefix: str = "", recursive: bool = True
    ) -> list[_FakeMinioObj]:
        now = datetime.now(UTC)
        return [
            _FakeMinioObj(
                object_name=k,
                size=len(v[0]),
                last_modified=now,
                content_type=v[2],
            )
            for k, v in self.objects.items()
            if k.startswith(prefix)
        ]


def test_metrics_endpoint_and_prometheus_exposition(unit_settings: Settings) -> None:
    registry = get_metrics_registry()
    registry.reset()
    client = TestClient(create_app(unit_settings))

    r_live = client.get("/api/v1/health/live")
    assert r_live.status_code == 200
    assert r_live.headers["x-content-type-options"] == "nosniff"
    assert r_live.headers["x-frame-options"] == "DENY"
    assert "permissions-policy" in r_live.headers
    assert "traceparent" in r_live.headers
    assert len(r_live.headers["traceparent"].split("-")) == 4

    r_metrics = client.get("/api/v1/system/metrics")
    assert r_metrics.status_code == 200
    payload = r_metrics.json()["data"]
    assert payload["requests_total"] >= 1
    assert payload["errors_5xx_total"] == 0
    assert payload["latency_p50_ms"] is not None

    r_prom = client.get("/api/v1/system/metrics/prometheus")
    assert r_prom.status_code == 200
    assert "text/plain" in r_prom.headers["content-type"]
    assert "bdtwin_http_requests_total" in r_prom.text
    assert "bdtwin_http_request_duration_seconds_bucket" in r_prom.text


def test_traceparent_is_propagated_when_valid(unit_settings: Settings) -> None:
    client = TestClient(create_app(unit_settings))
    valid_tp = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    r = client.get("/api/v1/health/live", headers={"traceparent": valid_tp})
    assert r.status_code == 200
    assert r.headers["traceparent"] == valid_tp

    r_bad = client.get("/api/v1/health/live", headers={"traceparent": "invalid-header"})
    assert r_bad.headers["traceparent"] != "invalid-header"


def test_hsts_header_only_outside_local(unit_settings: Settings) -> None:
    local_client = TestClient(create_app(unit_settings))
    assert "strict-transport-security" not in local_client.get("/api/v1/health/live").headers

    prod_settings = unit_settings.model_copy(update={"app_env": AppEnv.PRODUCTION})
    prod_client = TestClient(create_app(prod_settings))
    hsts = prod_client.get("/api/v1/health/live").headers.get("strict-transport-security", "")
    assert "max-age=" in hsts


def test_rate_limiter_enforces_429_with_standard_envelope(unit_settings: Settings) -> None:
    get_rate_limiter().reset()
    get_metrics_registry().reset()
    rl_settings = unit_settings.model_copy(
        update={
            "rate_limit_enabled": True,
            "rate_limit_read_per_minute": 2,
            "rate_limit_write_per_minute": 1,
        }
    )
    client = TestClient(create_app(rl_settings))
    r1 = client.get("/api/v1/system/metrics")
    r2 = client.get("/api/v1/system/metrics")
    r3 = client.get("/api/v1/system/metrics")
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 429
    assert r3.json()["error"]["code"] == "rate_limited"
    assert "retry-after" in r3.headers
    assert r3.headers["x-ratelimit-limit"] == "2"
    assert r3.headers["x-ratelimit-remaining"] == "0"
    get_rate_limiter().reset()


def test_route_normalization_bounds_cardinality() -> None:
    assert normalize_route_path("/api/v1/admin-units/BD5064") == "/api/v1/admin-units/{admin_code}"
    assert normalize_route_path("/api/v1/scenarios/runs/42") == "/api/v1/scenarios/runs/{id}"
    assert (
        normalize_route_path("/api/v1/spatial/layers/admin/tiles/8/192/110.mvt")
        == "/api/v1/spatial/layers/admin/tiles/{z}/{x}/{y}"
    )


def test_object_storage_validation_and_put_list(unit_settings: Settings) -> None:
    for bad in ("", "../secret", "/etc/passwd", "foo\\bar", "a/../b"):
        with pytest.raises(ValueError, match="Invalid object storage key"):
            object_storage.validate_object_key(bad)

    fake = _FakeMinioClient()
    rec = object_storage.put_artifact_bytes(
        unit_settings,
        "models/boro-yield-ridge-v1/model_card.json",
        b'{"ok":true}',
        content_type="application/json",
        client_override=fake,
    )
    assert rec is not None
    assert rec.uri == "s3://bdtwin-artifacts/models/boro-yield-ridge-v1/model_card.json"
    assert len(rec.sha256) == 64

    status = object_storage.get_storage_status(unit_settings, client_override=fake)
    assert status.status == "ok"
    assert status.object_count == 1
    assert status.total_bytes == 11
    assert status.recent_objects[0].key == "models/boro-yield-ridge-v1/model_card.json"

    unconfigured = unit_settings.model_copy(
        update={"object_storage_endpoint": None, "object_storage_bucket": None}
    )
    assert object_storage.get_storage_status(unconfigured).status == "not_configured"


def test_psi_pure_detects_shift() -> None:
    ref = [4.0 + 0.05 * i for i in range(20)]
    same = [4.02 + 0.05 * i for i in range(20)]
    shifted = [5.5 + 0.05 * i for i in range(20)]
    psi_same = drift.compute_psi_pure(ref, same)
    psi_shift = drift.compute_psi_pure(ref, shifted)
    assert psi_same is not None and psi_same < 0.15
    assert psi_shift is not None and psi_shift > 0.25


@pytest.mark.integration
def test_drift_and_freshness_integration(
    db_session: Session, seeded_demo: Any, integration_client: TestClient
) -> None:
    # Seed one active model with 6 realized backtest rows & 1 stale dataset to test both services.
    src = Source(slug="phase7-test-src", name="Phase 7 Test", publisher="Test Org")
    db_session.add(src)
    db_session.flush()

    stale_ds = Dataset(
        slug="phase7-stale-monthly",
        source_id=src.id,
        title="Monthly Test Series",
        data_nature=DataNature.OBSERVED,
        temporal_resolution=TemporalResolution.MONTHLY,
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=datetime.now(UTC) - timedelta(days=90),
    )
    fresh_ds = Dataset(
        slug="phase7-fresh-annual",
        source_id=src.id,
        title="Annual Test Series",
        data_nature=DataNature.OBSERVED,
        temporal_resolution=TemporalResolution.ANNUAL,
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=datetime.now(UTC) - timedelta(days=10),
    )
    db_session.add_all([stale_ds, fresh_ds])

    crop = Crop(code="boro_test", name_en="Boro Test", season=CropSeason.BORO, is_pilot=True)
    db_session.add(crop)
    db_session.flush()

    mv = ModelVersion(
        slug="boro-test-drift-v1",
        name="Boro Test Drift Model",
        algorithm="ridge",
        target_variable="yield_t_ha",
        target_unit="t/ha",
        crop_id=crop.id,
        training_start=date(2015, 1, 1),
        training_end=date(2023, 6, 30),
        split_strategy="expanding_origin",
        horizon_type=ForecastHorizonType.NEAR_TERM_2026_2028,
        seed=42,
        is_baseline=False,
        beats_baselines=True,
        model_card={"supports_causal_claims": False},
        backtest_metrics={"rmse": 0.20, "mae": 0.15},
        dataset_checksums={"test": "a" * 64},
        is_active=True,
    )
    db_session.add(mv)
    db_session.flush()

    from sqlalchemy import select

    from app.db.models import AdminUnit
    from app.domain import AdminLevel

    districts = db_session.scalars(
        select(AdminUnit).where(AdminUnit.level == AdminLevel.DISTRICT).limit(6)
    ).all()
    for idx, unit in enumerate(districts):
        actual = 4.2 + 0.1 * idx
        pred = actual + (0.05 if idx % 2 == 0 else -0.05)
        db_session.add(
            Forecast(
                model_version_id=mv.id,
                admin_unit_id=unit.id,
                crop_id=crop.id,
                variable_code="yield_t_ha",
                unit="t/ha",
                period_label="2023-24",
                period_start=date(2023, 11, 1),
                period_end=date(2024, 5, 31),
                horizon_type=ForecastHorizonType.NEAR_TERM_2026_2028,
                data_nature=DataNature.FORECAST,
                point_estimate=pred,
                lower_80=pred - 0.20,
                upper_80=pred + 0.20,
                lower_95=pred - 0.40,
                upper_95=pred + 0.40,
                actual_value=actual,
                is_backtest=True,
            )
        )
    db_session.commit()

    fr = freshness.evaluate_dataset_freshness(db_session)
    by_slug = {d.slug: d for d in fr.datasets}
    assert by_slug["phase7-stale-monthly"].status == "stale"
    assert by_slug["phase7-fresh-annual"].status == "fresh"

    dr = drift.evaluate_all_models_drift(db_session)
    assert dr.models_checked >= 1
    row = next(m for m in dr.models if m.model_slug == "boro-test-drift-v1")
    assert row.status == "ok"
    assert row.evaluated_count == len(districts)
    assert row.coverage_95_pct == 100.0

    # Verify HTTP routes work end-to-end
    r_drift = integration_client.get("/api/v1/forecasts/drift")
    assert r_drift.status_code == 200
    assert r_drift.json()["data"]["models_checked"] >= 1

    r_fresh = integration_client.get("/api/v1/system/freshness")
    assert r_fresh.status_code == 200
    assert r_fresh.json()["data"]["total_datasets"] >= 2

    r_stor = integration_client.get("/api/v1/system/storage")
    assert r_stor.status_code == 200
    assert r_stor.json()["data"]["status"] in {"ok", "not_configured", "error"}
