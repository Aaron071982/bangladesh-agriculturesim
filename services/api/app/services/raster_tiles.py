"""PNG raster tiles from a published categorical COG.

Tiles are generated on demand from the derived Bangladesh COG using nearest-neighbour
resampling. The browser never receives the full raster or MinIO credentials. Empty
windows are a transparent PNG (200), not 404.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.enums import Resampling
from rasterio.errors import RasterioIOError
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import LayerPublication, SpatialAsset, SpatialLayer
from app.domain import AccessClassification, LayerKind, PublicationAudience, PublicationStatus
from app.errors import InvalidRequestError, NotFoundError
from app.etl.fsutil import PathContainmentError, resolve_data_path
from app.geo.registry import WORLDCOVER_LEGEND
from app.services.tiles import TileRef, TileResult

RASTER_MAX_ZOOM = 16
PNG_MEDIA_TYPE = "image/png"
TILE_SIZE = 256
WEB_MERCATOR = 20037508.342789244

_COLOR: dict[int, tuple[int, int, int, int]] = {
    int(item["value"]): (
        int(item["color"].lstrip("#")[0:2], 16),
        int(item["color"].lstrip("#")[2:4], 16),
        int(item["color"].lstrip("#")[4:6], 16),
        255,
    )
    for item in WORLDCOVER_LEGEND
    if "value" in item and "color" in item
}


@lru_cache(maxsize=1)
def _empty_png() -> bytes:
    img = Image.new("RGBA", (TILE_SIZE, TILE_SIZE), (0, 0, 0, 0))
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _tile_bounds_3857(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    size = (WEB_MERCATOR * 2) / (2**z)
    minx = -WEB_MERCATOR + x * size
    maxy = WEB_MERCATOR - y * size
    return minx, maxy - size, minx + size, maxy


def validate_raster_xyz(z: int, x: int, y: int) -> None:
    if z < 0 or z > RASTER_MAX_ZOOM:
        raise InvalidRequestError(f"Zoom {z} is outside the supported range 0-{RASTER_MAX_ZOOM}.")
    size = 1 << z
    if x < 0 or x >= size or y < 0 or y >= size:
        raise InvalidRequestError(f"Tile {z}/{x}/{y} is outside the valid range for that zoom.")


def _published_asset(
    session: Session, ref: TileRef, audience: PublicationAudience
) -> tuple[SpatialLayer, LayerPublication, SpatialAsset]:
    layer = session.scalars(
        select(SpatialLayer).where(SpatialLayer.slug == ref.layer_slug)
    ).one_or_none()
    if (
        layer is None
        or layer.access_classification is not AccessClassification.OPEN
        or layer.kind is not LayerKind.RASTER
    ):
        raise NotFoundError(
            f"Tile version '{ref.version}' of '{ref.layer_slug}' is not published "
            "for this deployment."
        )
    pub = session.scalars(
        select(LayerPublication).where(
            LayerPublication.layer_id == layer.id,
            LayerPublication.version == ref.version,
            LayerPublication.status != PublicationStatus.WITHDRAWN,
            LayerPublication.audience.in_(audience.visible),
            LayerPublication.asset_id.is_not(None),
        )
    ).one_or_none()
    if pub is None or pub.asset_id is None:
        raise NotFoundError(
            f"Tile version '{ref.version}' of '{ref.layer_slug}' is not published "
            "for this deployment."
        )
    asset = session.get_one(SpatialAsset, pub.asset_id)
    return layer, pub, asset


def render_png(values: np.ndarray, nodata: int) -> bytes:
    h, w = values.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    for code, color in _COLOR.items():
        mask = values == code
        if mask.any():
            rgba[mask] = color
    rgba[values == nodata] = (0, 0, 0, 0)
    img = Image.fromarray(rgba)
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _data_root() -> Path:
    env = os.environ.get("DATA_ROOT")
    if env:
        return Path(env)
    return get_settings().data_root


def _resolve_source(key: str, root: Path) -> Path:
    try:
        return resolve_data_path(key, root)
    except PathContainmentError as exc:
        raise NotFoundError("Raster source is not available for this deployment.") from exc


def _source_paths(asset: SpatialAsset) -> list[Path]:
    root = _data_root()
    path = _resolve_source(asset.storage_key, root)
    if path.suffix.lower() in {".tif", ".tiff"}:
        return [path]
    if path.suffix.lower() == ".json" and path.is_file():
        payload = json.loads(path.read_text(encoding="utf-8"))
        return [_resolve_source(str(item), root) for item in payload.get("sources", [])]
    history = asset.processing_history or {}
    return [_resolve_source(str(item), root) for item in history.get("source_paths", [])]


def _read_categorical_window(
    paths: list[Path], bounds_3857: tuple[float, float, float, float], nodata: int
) -> np.ndarray:
    mosaic = np.full((TILE_SIZE, TILE_SIZE), nodata, dtype=np.uint8)
    west, south, east, north = bounds_3857
    for path in paths:
        if not path.is_file():
            continue
        with rasterio.open(path) as src:
            left, bottom, right, top = transform_bounds(
                "EPSG:3857", src.crs, west, south, east, north, densify_pts=21
            )
            window = from_bounds(left, bottom, right, top, transform=src.transform)
            data = src.read(
                1,
                window=window,
                out_shape=(TILE_SIZE, TILE_SIZE),
                resampling=Resampling.nearest,
                boundless=True,
                fill_value=nodata,
            )
            mosaic = np.where(data != nodata, data, mosaic)
    return mosaic


def render_raster_tile(session: Session, ref: TileRef, audience: PublicationAudience) -> TileResult:
    validate_raster_xyz(ref.z, ref.x, ref.y)
    layer, pub, asset = _published_asset(session, ref, audience)
    paths = [p for p in _source_paths(asset) if p.is_file()]
    if not paths:
        return TileResult(
            body=_empty_png(),
            layer_slug=layer.slug,
            version=ref.version,
            audience=audience,
            immutable=False,
        )
    nodata = int(asset.nodata) if asset.nodata is not None else 0
    try:
        data = _read_categorical_window(paths, _tile_bounds_3857(ref.z, ref.x, ref.y), nodata)
    except RasterioIOError:
        body = _empty_png()
    else:
        body = _empty_png() if not np.any(data != nodata) else render_png(data, nodata)
    return TileResult(
        body=body,
        layer_slug=layer.slug,
        version=ref.version,
        audience=audience,
        immutable=pub.status in {PublicationStatus.ACTIVE, PublicationStatus.SUPERSEDED},
    )
