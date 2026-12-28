"""Read-only HTTP Range byte-serving for the internal self-hosted PMTiles basemap."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import LayerPublication, SpatialAsset, SpatialLayer
from app.domain import (
    AccessClassification,
    AssetKind,
    LayerKind,
    PublicationAudience,
    PublicationStatus,
)
from app.errors import InvalidRequestError, NotFoundError
from app.etl.fsutil import PathContainmentError, contain_path, resolve_data_path

PMTILES_MEDIA_TYPE = "application/vnd.pmtiles"
_RANGE_RE = re.compile(r"^bytes=(\d+)-(\d*)$")
_MAX_RANGE_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class BasemapSlice:
    body: bytes
    status_code: int
    total_size: int
    start: int
    end: int
    etag: str
    version: str
    immutable: bool


def _data_root() -> Path:
    env = os.environ.get("DATA_ROOT")
    return Path(env) if env else get_settings().data_root


def _resolve_basemap_asset(
    session: Session, version: str, audience: PublicationAudience
) -> tuple[LayerPublication, SpatialAsset, Path]:
    layer = session.scalars(
        select(SpatialLayer).where(SpatialLayer.slug == "basemap")
    ).one_or_none()
    if (
        layer is None
        or layer.access_classification is not AccessClassification.OPEN
        or layer.kind is not LayerKind.BASEMAP
    ):
        raise NotFoundError(f"Basemap version '{version}' is not published for this deployment.")
    pub = session.scalars(
        select(LayerPublication).where(
            LayerPublication.layer_id == layer.id,
            LayerPublication.version == version,
            LayerPublication.status != PublicationStatus.WITHDRAWN,
            LayerPublication.audience.in_(audience.visible),
            LayerPublication.asset_id.is_not(None),
        )
    ).one_or_none()
    if pub is None or pub.asset_id is None:
        raise NotFoundError(f"Basemap version '{version}' is not published for this deployment.")
    asset = session.get_one(SpatialAsset, pub.asset_id)
    if asset.kind is not AssetKind.PMTILES:
        raise NotFoundError(f"Basemap version '{version}' is not a PMTiles archive.")
    root = _data_root()
    try:
        resolved = contain_path(resolve_data_path(asset.storage_key, root), root)
    except PathContainmentError as exc:
        raise NotFoundError("Basemap archive is not available for this deployment.") from exc
    if not resolved.is_file() or resolved.is_symlink():
        raise NotFoundError("Basemap archive file is missing.")
    return pub, asset, resolved


def read_pmtiles_range(
    session: Session,
    *,
    version: str,
    audience: PublicationAudience,
    range_header: str | None,
    head_only: bool = False,
) -> BasemapSlice:
    """Serve an HTTP Range slice (or HEAD metadata) of the published PMTiles archive."""
    pub, asset, path = _resolve_basemap_asset(session, version, audience)
    total_size = path.stat().st_size
    etag = f'"{asset.checksum_sha256[:16]}"'
    immutable = pub.status in {PublicationStatus.ACTIVE, PublicationStatus.SUPERSEDED}

    if head_only:
        return BasemapSlice(
            body=b"",
            status_code=200,
            total_size=total_size,
            start=0,
            end=max(0, total_size - 1),
            etag=etag,
            version=version,
            immutable=immutable,
        )

    if not range_header:
        # Refuse full-archive un-ranged download over 8 MiB; PMTiles clients always send Range.
        if total_size > _MAX_RANGE_BYTES:
            raise InvalidRequestError(
                "PMTiles archive requires an HTTP Range header (e.g. Range: bytes=0-16383)."
            )
        start, end = 0, total_size - 1
        status_code = 200
    else:
        match = _RANGE_RE.match(range_header.strip())
        if not match:
            raise InvalidRequestError("Malformed Range header; expected 'bytes=<start>-<end>'.")
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else min(total_size - 1, start + 65535)
        if start >= total_size or end < start:
            raise InvalidRequestError("Requested byte range is outside the PMTiles archive size.")
        end = min(end, total_size - 1)
        if (end - start + 1) > _MAX_RANGE_BYTES:
            raise InvalidRequestError("Requested byte range exceeds the 8 MiB per-request limit.")
        status_code = 206

    length = end - start + 1
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, os.O_RDONLY | nofollow)
    try:
        os.lseek(fd, start, os.SEEK_SET)
        chunks: list[bytes] = []
        remaining = length
        while remaining > 0:
            block = os.read(fd, min(remaining, 1024 * 1024))
            if not block:
                break
            chunks.append(block)
            remaining -= len(block)
        body = b"".join(chunks)
    finally:
        os.close(fd)

    return BasemapSlice(
        body=body,
        status_code=status_code,
        total_size=total_size,
        start=start,
        end=start + len(body) - 1,
        etag=etag,
        version=version,
        immutable=immutable,
    )
