"""Terrain status and gated tile delivery.

Unpublished terrain is described honestly as an ellipsoid fallback. Tile and layer.json
routes raise NotFoundError for any audience that cannot see an active publication. Public
approved_public is never inferred.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import LayerPublication, SpatialAsset, SpatialLayer
from app.domain import PublicationAudience, PublicationStatus
from app.errors import NotFoundError
from app.etl.fsutil import PathContainmentError, read_contained_bytes, resolve_data_path
from app.schemas.spatial import TerrainStatusOut
from app.services.spatial import get_layer as get_layer_out


def terrain_status(session: Session, audience: PublicationAudience) -> TerrainStatusOut:
    layer = get_layer_out(session, "terrain", audience)
    pub = layer.publication
    if not layer.available or pub is None:
        return TerrainStatusOut(
            slug="terrain",
            surface="ellipsoid",
            available=False,
            is_preview=False,
            provider_url=None,
            version=None,
            vertical_datum=None,
            resolution=None,
            coverage=None,
            attribution=layer.attribution,
            limitations=layer.limitations,
            quality_status=None,
            publication_status=None,
            scientific_limitations=(
                "No licensed DEM is published for this audience. The 3D viewer must use the "
                "WGS84 ellipsoid and must not imply elevation, flood depth, or irrigation design."
            ),
        )
    row = session.scalars(select(SpatialLayer).where(SpatialLayer.slug == "terrain")).one()
    active = next(
        (
            item
            for item in row.publications
            if item.status is PublicationStatus.ACTIVE and item.audience is audience
        ),
        None,
    )
    asset = session.get(SpatialAsset, active.asset_id) if active and active.asset_id else None
    history = asset.processing_history if asset else None
    is_preview = bool(history and history.get("preview"))
    surface = "preview" if is_preview else "dem"
    version = pub.version
    coverage = None
    if isinstance(history, dict):
        coverage = history.get("coverage")
    return TerrainStatusOut(
        slug="terrain",
        surface=surface,
        available=True,
        is_preview=is_preview,
        provider_url=f"/spatial/terrain/{version}",
        version=version,
        vertical_datum=asset.vertical_datum if asset else "WGS84 ellipsoid (EGM2008 + N)",
        resolution=asset.resolution_unit if asset else None,
        coverage=coverage if isinstance(coverage, str) else None,
        attribution=layer.attribution,
        limitations=layer.limitations,
        quality_status=None,
        publication_status=pub.status.value if hasattr(pub.status, "value") else str(pub.status),
        scientific_limitations=(
            "Copernicus DEM GLO-30 is a digital surface model. Heights served to Cesium are "
            "WGS84 ellipsoidal after a spatially varying EGM2008 geoid correction (h = H + N). "
            "This is not bare-earth terrain, not survey-grade, not flood depth, not irrigation "
            "engineering, not drainage design, and not river bathymetry. Rendering is not "
            "scientific validation."
        ),
    )


def _published_asset(
    session: Session, version: str, audience: PublicationAudience
) -> tuple[LayerPublication, SpatialAsset]:
    layer = session.scalars(
        select(SpatialLayer).where(SpatialLayer.slug == "terrain")
    ).one_or_none()
    if layer is None:
        raise NotFoundError("Terrain layer is not registered.")
    pub = next(
        (
            item
            for item in layer.publications
            if item.status is PublicationStatus.ACTIVE
            and item.audience is audience
            and item.version == version
        ),
        None,
    )
    if pub is None or pub.asset_id is None:
        raise NotFoundError("Terrain tileset is not published for this deployment.")
    if audience is PublicationAudience.PUBLIC:
        raise NotFoundError("Terrain tileset is not published for this deployment.")
    asset = session.get(SpatialAsset, pub.asset_id)
    if asset is None:
        raise NotFoundError("Terrain tileset is not published for this deployment.")
    return pub, asset


def _contained_key(key: str, data_root: Path) -> Path:
    try:
        return resolve_data_path(key, data_root)
    except PathContainmentError as exc:
        raise NotFoundError("Terrain tileset is not published for this deployment.") from exc


def _read_contained(path: Path, data_root: Path, missing: str) -> bytes:
    try:
        if not path.is_file():
            raise NotFoundError(missing)
        return read_contained_bytes(path, data_root)
    except PathContainmentError as exc:
        raise NotFoundError(missing) from exc


def read_layer_json(
    session: Session, version: str, audience: PublicationAudience, data_root: Path
) -> bytes:
    _, asset = _published_asset(session, version, audience)
    path = _contained_key(asset.storage_key, data_root)
    layer = path / "layer.json" if path.is_dir() else path
    return _read_contained(layer, data_root, "Terrain layer.json is missing.")


def read_terrain_tile(
    session: Session,
    *,
    version: str,
    z: int,
    x: int,
    y: int,
    audience: PublicationAudience,
    data_root: Path,
) -> bytes:
    _, asset = _published_asset(session, version, audience)
    path = _contained_key(asset.storage_key, data_root)
    tile = path / str(z) / str(x) / f"{y}.terrain" if path.is_dir() else None
    if tile is None:
        raise NotFoundError("Terrain tile is not published for this deployment.")
    return _read_contained(tile, data_root, "Terrain tile is not published for this deployment.")
