"""Pydantic response schemas for Phase 7 observability, drift, freshness, and object storage."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from app.schemas.base import ApiModel

DriftStatusLiteral = Literal["ok", "warning", "drift_detected", "insufficient_data"]
FreshnessStatusLiteral = Literal["fresh", "approaching_sla", "stale", "unscheduled"]
StorageStatusLiteral = Literal["ok", "not_configured", "error"]


class RouteMetricOut(ApiModel):
    method: str
    route: str
    requests_total: int
    errors_4xx: int
    errors_5xx: int
    avg_ms: float
    p95_ms: float


class SystemMetricsOut(ApiModel):
    service: str
    version: str
    environment: str
    uptime_seconds: float
    requests_total: int
    in_flight_requests: int
    errors_4xx_total: int
    errors_5xx_total: int
    error_rate_pct: float
    latency_p50_ms: float | None = None
    latency_p95_ms: float | None = None
    latency_p99_ms: float | None = None
    rate_limit_enabled: bool
    rate_limit_rejected_total: int
    routes: list[RouteMetricOut]


class ModelDriftItemOut(ApiModel):
    model_slug: str
    model_name: str
    algorithm: str
    crop_code: str
    target_variable: str
    unit: str
    status: DriftStatusLiteral
    evaluation_window_type: Literal["live_realized", "latest_backtest_fold", "none"]
    evaluation_period: str | None = None
    evaluated_count: int
    baseline_rmse: float | None = None
    baseline_mae: float | None = None
    recent_rmse: float | None = None
    recent_mae: float | None = None
    mean_bias: float | None = None
    rmse_ratio: float | None = None
    coverage_80_pct: float | None = None
    coverage_95_pct: float | None = None
    target_psi: float | None = None
    alerts: list[str]
    methodology_note: str


class DriftSummaryOut(ApiModel):
    checked_at: datetime
    overall_status: DriftStatusLiteral
    models_checked: int
    ok_count: int
    warning_count: int
    drift_count: int
    insufficient_data_count: int
    models: list[ModelDriftItemOut]
    disclaimer: str


class DatasetFreshnessItemOut(ApiModel):
    slug: str
    title: str
    publisher: str
    ingestion_status: str
    temporal_resolution: str | None = None
    refresh_cadence: str | None = None
    sla_max_age_days: int | None = None
    last_ingested_at: datetime | None = None
    age_days: float | None = None
    status: FreshnessStatusLiteral
    is_demo: bool


class FreshnessReportOut(ApiModel):
    checked_at: datetime
    total_datasets: int
    fresh_count: int
    approaching_sla_count: int
    stale_count: int
    unscheduled_count: int
    datasets: list[DatasetFreshnessItemOut]


class StoredArtifactOut(ApiModel):
    key: str
    size_bytes: int
    last_modified: datetime | None = None
    etag: str | None = None
    content_type: str | None = None


class ObjectStorageStatusOut(ApiModel):
    status: StorageStatusLiteral
    bucket: str | None = None
    object_count: int
    total_bytes: int
    recent_objects: list[StoredArtifactOut]
    detail: str | None = None
