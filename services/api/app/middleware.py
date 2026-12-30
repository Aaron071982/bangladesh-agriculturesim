"""Pure-ASGI request middleware: tracing, metrics, security headers, rate limiting & access log."""

from __future__ import annotations

import json
import logging
import re
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import Settings, get_settings
from app.logging_config import request_id_var
from app.schemas.envelope import error_payload
from app.services.metrics import get_metrics_registry
from app.services.rate_limit import get_rate_limiter

logger = logging.getLogger("bdtwin.access")

REQUEST_ID_HEADER = "x-request-id"
TRACEPARENT_HEADER = "traceparent"
_VALID_ID = re.compile(r"^[A-Za-z0-9\-_.]{1,64}$")
_VALID_TRACEPARENT = re.compile(r"^[0-9a-f]{2}-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$")
_EXEMPT_RATE_LIMIT_PATHS = frozenset(
    {"/api/v1/health/live", "/api/v1/health/ready", "/api/v1/system/metrics/prometheus"}
)


def _security_headers(is_local: bool) -> list[tuple[bytes, bytes]]:
    headers: list[tuple[bytes, bytes]] = [
        (b"x-content-type-options", b"nosniff"),
        (b"x-frame-options", b"DENY"),
        (b"referrer-policy", b"strict-origin-when-cross-origin"),
        (b"permissions-policy", b"geolocation=(), microphone=(), camera=()"),
    ]
    if not is_local:
        headers.append((b"strict-transport-security", b"max-age=63072000; includeSubDomains"))
    return headers


def _client_key(scope: Scope, headers_map: dict[bytes, bytes]) -> str:
    forwarded = headers_map.get(b"x-forwarded-for", b"").decode(errors="ignore").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    client = scope.get("client")
    if client and len(client) >= 1 and client[0]:
        return str(client[0])[:64]
    return "unknown"


def _extract_trace_ids(headers_map: dict[bytes, bytes]) -> tuple[str, str]:
    incoming_req = headers_map.get(REQUEST_ID_HEADER.encode(), b"").decode(errors="ignore")
    request_id = incoming_req if _VALID_ID.match(incoming_req) else uuid.uuid4().hex
    incoming_tp = headers_map.get(TRACEPARENT_HEADER.encode(), b"").decode(errors="ignore")
    traceparent = (
        incoming_tp
        if _VALID_TRACEPARENT.match(incoming_tp)
        else f"00-{uuid.uuid4().hex}-{uuid.uuid4().hex[:16]}-01"
    )
    return request_id, traceparent


class RequestContextMiddleware:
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

    async def _send_rate_limited(
        self,
        send: Send,
        *,
        limit: int,
        retry_after_seconds: int,
        request_id: str,
        traceparent: str,
        rate_headers: list[tuple[bytes, bytes]],
        is_local: bool,
    ) -> None:
        body = json.dumps(
            error_payload(
                "rate_limited",
                f"Rate limit exceeded ({limit} requests/min). Retry later.",
            )
        ).encode("utf-8")
        resp_headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            (b"retry-after", str(retry_after_seconds).encode()),
            (REQUEST_ID_HEADER.encode(), request_id.encode()),
            (TRACEPARENT_HEADER.encode(), traceparent.encode()),
            *rate_headers,
            *_security_headers(is_local),
        ]
        await send({"type": "http.response.start", "status": 429, "headers": resp_headers})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        settings = self._resolve_settings(scope)
        headers_map = {k.lower(): v for k, v in scope.get("headers", [])}
        request_id, traceparent = _extract_trace_ids(headers_map)
        request_id_var.set(request_id)

        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        registry = get_metrics_registry()
        registry.on_request_start()
        start = time.perf_counter()
        status_code = 500
        extra_rate_headers: list[tuple[bytes, bytes]] = []

        if settings.effective_rate_limit_enabled and path not in _EXEMPT_RATE_LIMIT_PATHS:
            is_write = method not in {"GET", "HEAD", "OPTIONS"}
            limit = (
                settings.rate_limit_write_per_minute
                if is_write
                else settings.rate_limit_read_per_minute
            )
            decision = get_rate_limiter().check(
                _client_key(scope, headers_map), "write" if is_write else "read", limit
            )
            extra_rate_headers = [
                (b"x-ratelimit-limit", str(decision.limit).encode()),
                (b"x-ratelimit-remaining", str(decision.remaining).encode()),
            ]
            if not decision.allowed:
                status_code = 429
                registry.record_rate_limit_rejection()
                try:
                    await self._send_rate_limited(
                        send,
                        limit=decision.limit,
                        retry_after_seconds=decision.retry_after_seconds,
                        request_id=request_id,
                        traceparent=traceparent,
                        rate_headers=extra_rate_headers,
                        is_local=settings.is_local,
                    )
                finally:
                    duration_ms = round((time.perf_counter() - start) * 1000, 2)
                    registry.on_request_end(method, path, status_code, duration_ms)
                    logger.info(
                        "http_request",
                        extra={
                            "method": method,
                            "path": path,
                            "status": status_code,
                            "duration_ms": duration_ms,
                            "traceparent": traceparent,
                        },
                    )
                return

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers", []))
                existing_keys = {k.lower() for k, _ in headers}
                headers.append((REQUEST_ID_HEADER.encode(), request_id.encode()))
                if TRACEPARENT_HEADER.encode() not in existing_keys:
                    headers.append((TRACEPARENT_HEADER.encode(), traceparent.encode()))
                for k, v in (*extra_rate_headers, *_security_headers(settings.is_local)):
                    if k not in existing_keys:
                        headers.append((k, v))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            registry.on_request_end(method, path, status_code, duration_ms)
            logger.info(
                "http_request",
                extra={
                    "method": method,
                    "path": path,
                    "status": status_code,
                    "duration_ms": duration_ms,
                    "traceparent": traceparent,
                },
            )
