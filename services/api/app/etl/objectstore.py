"""Private MinIO writes for immutable source copies.

Credentials stay server-side. Objects are never marked public. Missing configuration is a
no-op so tests and hosts without MinIO still process to the local `data/` tree.
"""

from __future__ import annotations

from pathlib import Path

from app.config import Settings

try:
    from minio import Minio
except ImportError:  # pragma: no cover - optional at import time in unit tests
    Minio = None  # type: ignore[misc, assignment]


def _client(settings: Settings) -> Minio | None:
    if Minio is None:
        return None
    endpoint = (settings.object_storage_endpoint or "").strip()
    key = (settings.object_storage_access_key or "").strip()
    secret = (settings.object_storage_secret_key or "").strip()
    bucket = (settings.object_storage_bucket or "").strip()
    if not endpoint or not key or not secret or not bucket:
        return None
    host = endpoint.replace("https://", "").replace("http://", "").rstrip("/")
    secure = endpoint.startswith("https://")
    return Minio(host, access_key=key, secret_key=secret, secure=secure)


def put_private_file(settings: Settings, storage_key: str, path: Path) -> str | None:
    """Upload `path` under `storage_key`. Returns the key, or None if storage is unconfigured."""
    client = _client(settings)
    bucket = (settings.object_storage_bucket or "").strip()
    if client is None or not bucket:
        return None
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
    client.fput_object(bucket, storage_key, str(path))
    return storage_key
