"""In-process HTTP and operational telemetry collector with Prometheus exposition (PLAT-15)."""

from __future__ import annotations

import math
import re
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field

from app import __version__
from app.schemas.system import RouteMetricOut, SystemMetricsOut

_UUID_RE = re.compile(
    r"/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?=/|$)", re.IGNORECASE
)
_NUMERIC_SEG_RE = re.compile(r"/\d+(?=/|$)")
_DISTRICT_CODE_RE = re.compile(r"/BD\d{2,8}(?=/|$)", re.IGNORECASE)
_TILE_RE = re.compile(r"/tiles/\d+/\d+/\d+\.[a-z0-9]+$", re.IGNORECASE)

_HISTOGRAM_BUCKETS_S: tuple[float, ...] = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.1,
    0.25,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
)


def normalize_route_path(path: str) -> str:
    """Collapse high-cardinality path parameters to keep metric label sets bounded."""
    norm = _TILE_RE.sub("/tiles/{z}/{x}/{y}", path)
    norm = _UUID_RE.sub("/{uuid}", norm)
    norm = _DISTRICT_CODE_RE.sub("/{admin_code}", norm)
    norm = _NUMERIC_SEG_RE.sub("/{id}", norm)
    return norm or "/"


def _percentile(sorted_values: list[float], pct: float) -> float | None:
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return round(sorted_values[0], 2)
    idx = (pct / 100.0) * (len(sorted_values) - 1)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(sorted_values[lo], 2)
    frac = idx - lo
    val = sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac
    return round(val, 2)


@dataclass
class _RouteStats:
    requests_total: int = 0
    errors_4xx: int = 0
    errors_5xx: int = 0
    duration_ms_sum: float = 0.0
    latencies_ms: deque[float] = field(default_factory=lambda: deque(maxlen=512))


class MetricsRegistry:
    """Thread-safe metrics registry for HTTP traffic, latencies, and rate limiting."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started_at = time.monotonic()
        self._in_flight = 0
        self._requests_total = 0
        self._errors_4xx = 0
        self._errors_5xx = 0
        self._rate_limit_rejected = 0
        self._all_latencies_ms: deque[float] = deque(maxlen=4096)
        self._status_counts: dict[tuple[str, str, str], int] = defaultdict(int)
        self._routes: dict[tuple[str, str], _RouteStats] = defaultdict(_RouteStats)
        self._hist_buckets: dict[float, int] = dict.fromkeys(_HISTOGRAM_BUCKETS_S, 0)
        self._hist_sum_s: float = 0.0
        self._hist_count: int = 0

    def reset(self) -> None:
        with self._lock:
            self._started_at = time.monotonic()
            self._in_flight = 0
            self._requests_total = 0
            self._errors_4xx = 0
            self._errors_5xx = 0
            self._rate_limit_rejected = 0
            self._all_latencies_ms.clear()
            self._status_counts.clear()
            self._routes.clear()
            self._hist_buckets = dict.fromkeys(_HISTOGRAM_BUCKETS_S, 0)
            self._hist_sum_s = 0.0
            self._hist_count = 0

    def on_request_start(self) -> None:
        with self._lock:
            self._in_flight += 1

    def on_request_end(self, method: str, path: str, status_code: int, duration_ms: float) -> None:
        route = normalize_route_path(path)
        status_class = f"{status_code // 100}xx"
        duration_s = max(0.0, duration_ms / 1000.0)
        with self._lock:
            self._in_flight = max(0, self._in_flight - 1)
            self._requests_total += 1
            if 400 <= status_code < 500:
                self._errors_4xx += 1
            elif status_code >= 500:
                self._errors_5xx += 1
            self._all_latencies_ms.append(duration_ms)
            self._status_counts[(method.upper(), route, status_class)] += 1

            rs = self._routes[(method.upper(), route)]
            rs.requests_total += 1
            if 400 <= status_code < 500:
                rs.errors_4xx += 1
            elif status_code >= 500:
                rs.errors_5xx += 1
            rs.duration_ms_sum += duration_ms
            rs.latencies_ms.append(duration_ms)

            self._hist_count += 1
            self._hist_sum_s += duration_s
            for bound in _HISTOGRAM_BUCKETS_S:
                if duration_s <= bound:
                    self._hist_buckets[bound] += 1

    def record_rate_limit_rejection(self) -> None:
        with self._lock:
            self._rate_limit_rejected += 1

    def snapshot(self, *, environment: str, rate_limit_enabled: bool) -> SystemMetricsOut:
        with self._lock:
            uptime = round(time.monotonic() - self._started_at, 2)
            sorted_all = sorted(self._all_latencies_ms)
            total = self._requests_total
            err_rate = round(100.0 * self._errors_5xx / total, 3) if total > 0 else 0.0
            route_rows: list[RouteMetricOut] = []
            for (method, route), rs in sorted(
                self._routes.items(), key=lambda kv: (-kv[1].requests_total, kv[0])
            )[:30]:
                sorted_r = sorted(rs.latencies_ms)
                avg_ms = (
                    round(rs.duration_ms_sum / rs.requests_total, 2) if rs.requests_total else 0.0
                )
                route_rows.append(
                    RouteMetricOut(
                        method=method,
                        route=route,
                        requests_total=rs.requests_total,
                        errors_4xx=rs.errors_4xx,
                        errors_5xx=rs.errors_5xx,
                        avg_ms=avg_ms,
                        p95_ms=_percentile(sorted_r, 95.0) or 0.0,
                    )
                )

            return SystemMetricsOut(
                service="bdtwin-api",
                version=__version__,
                environment=environment,
                uptime_seconds=uptime,
                requests_total=total,
                in_flight_requests=self._in_flight,
                errors_4xx_total=self._errors_4xx,
                errors_5xx_total=self._errors_5xx,
                error_rate_pct=err_rate,
                latency_p50_ms=_percentile(sorted_all, 50.0),
                latency_p95_ms=_percentile(sorted_all, 95.0),
                latency_p99_ms=_percentile(sorted_all, 99.0),
                rate_limit_enabled=rate_limit_enabled,
                rate_limit_rejected_total=self._rate_limit_rejected,
                routes=route_rows,
            )

    def render_prometheus(self) -> str:
        """Render standard Prometheus 0.0.4 text exposition format."""
        lines: list[str] = [
            "# HELP bdtwin_uptime_seconds Process uptime in seconds.",
            "# TYPE bdtwin_uptime_seconds gauge",
        ]
        with self._lock:
            lines.append(f"bdtwin_uptime_seconds {round(time.monotonic() - self._started_at, 3)}")
            lines.extend(
                [
                    "# HELP bdtwin_http_requests_in_flight Currently active HTTP requests.",
                    "# TYPE bdtwin_http_requests_in_flight gauge",
                    f"bdtwin_http_requests_in_flight {self._in_flight}",
                    "# HELP bdtwin_http_requests_total Total HTTP requests by route and status.",
                    "# TYPE bdtwin_http_requests_total counter",
                ]
            )
            for (method, route, status_class), count in sorted(self._status_counts.items()):
                safe_route = route.replace("\\", "\\\\").replace('"', '\\"')
                lines.append(
                    f'bdtwin_http_requests_total{{method="{method}",route="{safe_route}",'
                    f'status_class="{status_class}"}} {count}'
                )
            lines.extend(
                [
                    "# HELP bdtwin_http_request_duration_seconds HTTP request latency histogram.",
                    "# TYPE bdtwin_http_request_duration_seconds histogram",
                ]
            )
            for bound in _HISTOGRAM_BUCKETS_S:
                lines.append(
                    f'bdtwin_http_request_duration_seconds_bucket{{le="{bound}"}} '
                    f"{self._hist_buckets[bound]}"
                )
            lines.append(
                f'bdtwin_http_request_duration_seconds_bucket{{le="+Inf"}} {self._hist_count}'
            )
            lines.append(f"bdtwin_http_request_duration_seconds_sum {round(self._hist_sum_s, 6)}")
            lines.append(f"bdtwin_http_request_duration_seconds_count {self._hist_count}")
            lines.extend(
                [
                    "# HELP bdtwin_rate_limit_rejected_total Requests rejected by rate limiting.",
                    "# TYPE bdtwin_rate_limit_rejected_total counter",
                    f"bdtwin_rate_limit_rejected_total {self._rate_limit_rejected}",
                ]
            )
        return "\n".join(lines) + "\n"


_DEFAULT_REGISTRY = MetricsRegistry()


def get_metrics_registry() -> MetricsRegistry:
    return _DEFAULT_REGISTRY
