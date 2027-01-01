"""S3-compatible object storage service for model artifacts and exported briefs (PLAT-12).

Wraps MinIO cleanly with strict key validation, SHA-256 verification, and graceful degradation
when ``OBJECT_STORAGE_ENDPOINT`` is not configured (e.g. unit tests or CI).
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from minio import Minio
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import AdminUnit, ModelVersion, SimulationRun
from app.schemas.system import ObjectStorageStatusOut, StoredArtifactOut

logger = logging.getLogger(__name__)

_SAFE_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/\-]{0,254}$")


@dataclass(frozen=True)
class StoredArtifactRecord:
    uri: str
    bucket: str
    key: str
    size_bytes: int
    sha256: str
    content_type: str


def validate_object_key(key: str) -> str:
    """Reject empty, absolute, or path-traversal keys before touching object storage."""
    cleaned = key.strip()
    if (
        not cleaned
        or cleaned.startswith("/")
        or ".." in cleaned
        or "\\" in cleaned
        or not _SAFE_KEY_RE.match(cleaned)
    ):
        raise ValueError(f"Invalid object storage key: {key!r}")
    return cleaned


def _build_minio_client(settings: Settings) -> tuple[Minio, str] | None:
    endpoint = (settings.object_storage_endpoint or "").strip()
    access = (settings.object_storage_access_key or "").strip()
    secret = (settings.object_storage_secret_key or "").strip()
    bucket = (settings.object_storage_bucket or "").strip()
    if not (endpoint and access and secret and bucket):
        return None
    parsed = urlparse(endpoint)
    host = parsed.netloc or parsed.path
    secure = parsed.scheme.lower() == "https"
    client = Minio(host, access_key=access, secret_key=secret, secure=secure)
    return client, bucket


def put_artifact_bytes(
    settings: Settings,
    key: str,
    payload: bytes,
    *,
    content_type: str = "application/octet-stream",
    metadata: dict[str, str] | None = None,
    client_override: Any | None = None,
) -> StoredArtifactRecord | None:
    """Upload bytes to the configured private artifact bucket with SHA-256 metadata."""
    safe_key = validate_object_key(key)
    bucket = (settings.object_storage_bucket or "").strip()
    client: Any
    if client_override is not None:
        client = client_override
        bucket = bucket or "bdtwin-artifacts"
    else:
        built = _build_minio_client(settings)
        if built is None:
            return None
        client, bucket = built

    digest = hashlib.sha256(payload).hexdigest()
    meta = dict(metadata or {})
    meta["sha256"] = digest
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
    client.put_object(
        bucket,
        safe_key,
        io.BytesIO(payload),
        length=len(payload),
        content_type=content_type,
        metadata=meta,
    )
    return StoredArtifactRecord(
        uri=f"s3://{bucket}/{safe_key}",
        bucket=bucket,
        key=safe_key,
        size_bytes=len(payload),
        sha256=digest,
        content_type=content_type,
    )


def get_storage_status(
    settings: Settings,
    *,
    prefix: str = "",
    limit: int = 25,
    client_override: Any | None = None,
) -> ObjectStorageStatusOut:
    """Inspect private artifact bucket status and list recent objects (read-only)."""
    if client_override is not None:
        client: Any = client_override
        bucket = (settings.object_storage_bucket or "").strip() or "bdtwin-artifacts"
    else:
        built = _build_minio_client(settings)
        if built is None:
            return ObjectStorageStatusOut(
                status="not_configured",
                bucket=settings.object_storage_bucket,
                object_count=0,
                total_bytes=0,
                recent_objects=[],
                detail="OBJECT_STORAGE_ENDPOINT or credentials are not configured.",
            )
        client, bucket = built

    try:
        if not client.bucket_exists(bucket):
            return ObjectStorageStatusOut(
                status="error",
                bucket=bucket,
                object_count=0,
                total_bytes=0,
                recent_objects=[],
                detail=(
                    f"Bucket '{bucket}' does not exist." if settings.is_local else "unavailable"
                ),
            )
        items: list[StoredArtifactOut] = []
        total_count = 0
        total_bytes = 0
        for obj in client.list_objects(bucket, prefix=prefix, recursive=True):
            total_count += 1
            size = int(getattr(obj, "size", 0) or 0)
            total_bytes += size
            items.append(
                StoredArtifactOut(
                    key=str(obj.object_name),
                    size_bytes=size,
                    last_modified=getattr(obj, "last_modified", None),
                    etag=getattr(obj, "etag", None),
                    content_type=getattr(obj, "content_type", None),
                )
            )
        items.sort(
            key=lambda x: x.last_modified or datetime.min.replace(tzinfo=UTC),
            reverse=True,
        )
        return ObjectStorageStatusOut(
            status="ok",
            bucket=bucket,
            object_count=total_count,
            total_bytes=total_bytes,
            recent_objects=items[:limit],
            detail=f"Connected to private bucket '{bucket}'" if settings.is_local else None,
        )
    except Exception as exc:
        logger.warning("object_storage_status_failed", extra={"error": str(exc)})
        return ObjectStorageStatusOut(
            status="error",
            bucket=bucket,
            object_count=0,
            total_bytes=0,
            recent_objects=[],
            detail=f"{type(exc).__name__}: {exc}"[:250] if settings.is_local else "unavailable",
        )


def sync_system_artifacts(
    session: Session,
    settings: Settings,
    *,
    client_override: Any | None = None,
) -> dict[str, Any]:
    """Archive model cards & recent simulation run manifests to private object storage.

    Updates ``ModelVersion.artifact_uri`` when run under the ingest/write session.
    """
    uploaded: list[dict[str, Any]] = []
    models = session.scalars(select(ModelVersion).order_by(ModelVersion.slug)).all()
    for mv in models:
        payload = json.dumps(
            {
                "slug": mv.slug,
                "name": mv.name,
                "algorithm": mv.algorithm,
                "target_variable": mv.target_variable,
                "target_unit": mv.target_unit,
                "training_start": mv.training_start.isoformat(),
                "training_end": mv.training_end.isoformat(),
                "seed": mv.seed,
                "model_card": mv.model_card,
                "backtest_metrics": mv.backtest_metrics,
                "dataset_checksums": mv.dataset_checksums,
            },
            indent=2,
            sort_keys=True,
        ).encode("utf-8")
        rec = put_artifact_bytes(
            settings,
            f"models/{mv.slug}/model_card.json",
            payload,
            content_type="application/json",
            metadata={"model_slug": mv.slug},
            client_override=client_override,
        )
        if rec is None:
            return {"status": "not_configured", "uploaded_count": 0, "artifacts": []}
        mv.artifact_uri = rec.uri
        uploaded.append({"uri": rec.uri, "sha256": rec.sha256, "size_bytes": rec.size_bytes})

    runs = session.scalars(
        select(SimulationRun)
        .where(SimulationRun.parent_run_id.is_(None))
        .order_by(SimulationRun.id.desc())
        .limit(20)
    ).all()
    for run in runs:
        children = session.execute(
            select(
                SimulationRun.id,
                AdminUnit.code,
                SimulationRun.status,
                SimulationRun.baseline_sha256,
            )
            .join(AdminUnit, AdminUnit.id == SimulationRun.admin_unit_id)
            .where(SimulationRun.parent_run_id == run.id)
            .order_by(AdminUnit.code)
        ).tuples()
        payload = json.dumps(
            {
                "run_kind": run.run_kind.value,
                "children": [
                    {
                        "run_id": child_id,
                        "district": code,
                        "status": status.value,
                        "baseline_sha256": digest,
                    }
                    for child_id, code, status, digest in children
                ],
                "run_id": run.id,
                "scenario_id": run.scenario_id,
                "status": run.status.value,
                "seed": run.seed,
                "code_version": run.code_version,
                "model_version_slug": run.model_version_slug,
                "dataset_checksums": run.dataset_checksums,
                "execution_ms": run.execution_ms,
                "requested_by": run.requested_by,
            },
            indent=2,
            sort_keys=True,
        ).encode("utf-8")
        rec = put_artifact_bytes(
            settings,
            f"simulations/run-{run.id}/manifest.json",
            payload,
            content_type="application/json",
            metadata={"run_id": str(run.id)},
            client_override=client_override,
        )
        if rec is not None:
            uploaded.append({"uri": rec.uri, "sha256": rec.sha256, "size_bytes": rec.size_bytes})

    session.commit()
    return {"status": "ok", "uploaded_count": len(uploaded), "artifacts": uploaded}
