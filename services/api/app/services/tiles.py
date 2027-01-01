"""Vector tiles from PostGIS (`ST_AsMVT`) for published administrative boundaries.

Zoom bands (Web Mercator):
  0-4   national outline (union of divisions) at 1200 m tolerance
  5-6   divisions at 1200 m
  7-8   divisions + districts at 300 m
  9-10  districts + ADM3 at 75 m
  11-14 ADM3 at full stored resolution (0 m)

ADM3 is never sent at national zoom unless the caller asks for one `level`. Such a tile holds
only that level, without the country outline, at 300 m tolerance or finer so that neighbouring
units do not show gaps. Geometry comes from `admin_unit_simplified`;
source polygons are not rewritten.
"""

from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session, joinedload

from app.db.models import BoundaryVersion, LayerPublication, SpatialLayer, VectorFeatureSet
from app.domain import AccessClassification, AdminLevel, PublicationAudience, PublicationStatus
from app.errors import InvalidRequestError, NotFoundError
from app.geo.governance import ADMIN_BOUNDARIES_LAYER

MAX_ZOOM = 14
MVT_EXTENT = 4096
MVT_BUFFER = 64
MVT_MEDIA_TYPE = "application/vnd.mapbox-vector-tile"

_MVT_SQL = text(
    """
    WITH tile AS (
        SELECT ST_TileEnvelope(:z, :x, :y) AS env
    ),
    units AS (
        SELECT
            u.code,
            u.name_en,
            u.name_bn,
            u.level::text AS level,
            p.code AS parent_code,
            CAST(:bv_code AS text) AS boundary_version,
            u.is_demo,
            u.entity_id,
            ST_AsMVTGeom(s.geom_3857, tile.env, :extent, :buffer, true) AS geom
        FROM admin_unit_simplified s
        JOIN admin_units u ON u.id = s.admin_unit_id
        LEFT JOIN admin_units p ON p.id = u.parent_id
        CROSS JOIN tile
        WHERE u.boundary_version_id = :bv_id
          AND s.tolerance_m = :tol
          AND (:has_levels AND u.level::text = ANY(string_to_array(:levels_csv, ',')))
          AND s.geom_3857 && tile.env
    ),
    country_geom AS (
        SELECT ST_UnaryUnion(ST_Collect(s.geom_3857)) AS geom_3857
        FROM admin_unit_simplified s
        JOIN admin_units u ON u.id = s.admin_unit_id
        WHERE :include_country
          AND u.boundary_version_id = :bv_id
          AND u.level = 'division'
          AND s.tolerance_m = :tol
    ),
    country AS (
        SELECT
            CAST('BGD' AS text) AS code,
            CAST('Bangladesh' AS text) AS name_en,
            CAST(NULL AS text) AS name_bn,
            CAST('country' AS text) AS level,
            CAST(NULL AS text) AS parent_code,
            CAST(:bv_code AS text) AS boundary_version,
            CAST(:is_demo AS boolean) AS is_demo,
            CAST(NULL AS integer) AS entity_id,
            ST_AsMVTGeom(country_geom.geom_3857, tile.env, :extent, :buffer, true) AS geom
        FROM country_geom
        CROSS JOIN tile
        WHERE :include_country AND country_geom.geom_3857 IS NOT NULL
    ),
    combined AS (
        SELECT * FROM units
        UNION ALL
        SELECT * FROM country
    )
    SELECT ST_AsMVT(combined, 'admin', :extent, 'geom')
    FROM combined
    WHERE geom IS NOT NULL
    """
)


@dataclass(frozen=True)
class TileRef:
    layer_slug: str
    version: str
    z: int
    x: int
    y: int
    level: AdminLevel | None = None


@dataclass(frozen=True)
class TileResult:
    body: bytes
    layer_slug: str
    version: str
    audience: PublicationAudience
    immutable: bool


def _tolerance_m(z: int, level: AdminLevel | None = None) -> float:
    if level is not None:
        return min(_tolerance_m(z), 300.0)
    if z <= 6:
        return 1200.0
    if z <= 8:
        return 300.0
    if z <= 10:
        return 75.0
    return 0.0


def _levels(z: int, level: AdminLevel | None = None) -> list[str]:
    if level is not None:
        return [level.value]
    if z <= 4:
        return []
    if z <= 6:
        return ["division"]
    if z <= 8:
        return ["division", "district"]
    if z <= 10:
        return ["district", "upazila"]
    return ["upazila"]


def validate_tile_xyz(z: int, x: int, y: int) -> None:
    if z < 0 or z > MAX_ZOOM:
        raise InvalidRequestError(f"Zoom {z} is outside the supported range 0-{MAX_ZOOM}.")
    size = 1 << z
    if x < 0 or x >= size or y < 0 or y >= size:
        raise InvalidRequestError(f"Tile {z}/{x}/{y} is outside the valid range for that zoom.")


def render_admin_tile(session: Session, ref: TileRef, audience: PublicationAudience) -> TileResult:
    validate_tile_xyz(ref.z, ref.x, ref.y)
    layer = session.scalars(
        select(SpatialLayer).where(SpatialLayer.slug == ADMIN_BOUNDARIES_LAYER)
    ).one_or_none()
    if layer is None:
        raise NotFoundError("Administrative boundary layer is not registered.")
    if layer.access_classification is not AccessClassification.OPEN:
        raise NotFoundError(
            f"Tile version '{ref.version}' of '{ADMIN_BOUNDARIES_LAYER}' is not published "
            "for this deployment."
        )
    pub = session.scalars(
        select(LayerPublication).where(
            LayerPublication.layer_id == layer.id,
            LayerPublication.version == ref.version,
            LayerPublication.status != PublicationStatus.WITHDRAWN,
            LayerPublication.audience.in_(audience.visible),
            LayerPublication.boundary_version_id.is_not(None),
        )
    ).one_or_none()
    if pub is None:
        raise NotFoundError(
            f"Tile version '{ref.version}' of '{ADMIN_BOUNDARIES_LAYER}' is not published "
            "for this deployment."
        )
    bv = session.scalars(
        select(BoundaryVersion)
        .options(joinedload(BoundaryVersion.dataset))
        .where(BoundaryVersion.id == pub.boundary_version_id)
    ).one()
    levels = _levels(ref.z, ref.level)
    payload = session.execute(
        _MVT_SQL,
        {
            "z": ref.z,
            "x": ref.x,
            "y": ref.y,
            "bv_id": bv.id,
            "bv_code": bv.code,
            "tol": _tolerance_m(ref.z, ref.level),
            "has_levels": bool(levels),
            "levels_csv": ",".join(levels),
            "include_country": ref.level is None and ref.z <= 6,
            "is_demo": bv.is_demo,
            "extent": MVT_EXTENT,
            "buffer": MVT_BUFFER,
        },
    ).scalar()
    body = bytes(payload) if payload else b""
    return TileResult(
        body=body,
        layer_slug=layer.slug,
        version=ref.version,
        audience=audience,
        immutable=pub.status is PublicationStatus.ACTIVE
        or pub.status is PublicationStatus.SUPERSEDED,
    )


_RIVER_MVT_SQL = text(
    """
    WITH tile AS (
        SELECT ST_TileEnvelope(:z, :x, :y) AS env
    )
    SELECT ST_AsMVT(q, 'rivers', :extent, 'geom')
    FROM (
        SELECT
            vf.source_feature_id,
            vf.properties->>'HYRIV_ID' AS hyriv_id,
            vf.properties->>'ORD_CLAS' AS ord_clas,
            vf.properties->>'ORD_STRA' AS ord_stra,
            vf.properties->>'DIS_AV_CMS' AS dis_av_cms,
            vf.properties->>'LENGTH_KM' AS length_km,
            CAST(true AS boolean) AS discharge_is_source_estimate,
            ST_AsMVTGeom(vf.geom_3857, tile.env, :extent, :buffer, true) AS geom
        FROM vector_features vf
        CROSS JOIN tile
        WHERE vf.feature_set_id = :fs_id
          AND vf.min_zoom <= :z
          AND vf.geom_3857 && tile.env
    ) AS q
    WHERE q.geom IS NOT NULL
    """
)


def render_river_tile(session: Session, ref: TileRef, audience: PublicationAudience) -> TileResult:
    validate_tile_xyz(ref.z, ref.x, ref.y)
    layer = session.scalars(
        select(SpatialLayer).where(SpatialLayer.slug == ref.layer_slug)
    ).one_or_none()
    if layer is None or layer.access_classification is not AccessClassification.OPEN:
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
            LayerPublication.feature_set_id.is_not(None),
        )
    ).one_or_none()
    if pub is None or pub.feature_set_id is None:
        raise NotFoundError(
            f"Tile version '{ref.version}' of '{ref.layer_slug}' is not published "
            "for this deployment."
        )
    fs = session.get_one(VectorFeatureSet, pub.feature_set_id)
    payload = session.execute(
        _RIVER_MVT_SQL,
        {
            "z": ref.z,
            "x": ref.x,
            "y": ref.y,
            "fs_id": fs.id,
            "extent": MVT_EXTENT,
            "buffer": MVT_BUFFER,
        },
    ).scalar()
    body = bytes(payload) if payload else b""
    return TileResult(
        body=body,
        layer_slug=layer.slug,
        version=ref.version,
        audience=audience,
        immutable=pub.status in {PublicationStatus.ACTIVE, PublicationStatus.SUPERSEDED},
    )


def render_tile(session: Session, ref: TileRef, audience: PublicationAudience) -> TileResult:
    """Serve tiles only for published, open, audience-visible layers."""
    if ref.level is not None and ref.layer_slug != ADMIN_BOUNDARIES_LAYER:
        raise InvalidRequestError(f"'level' applies only to '{ADMIN_BOUNDARIES_LAYER}' tiles.")
    layer = session.scalars(
        select(SpatialLayer).where(SpatialLayer.slug == ref.layer_slug)
    ).one_or_none()
    if layer is None or layer.access_classification is not AccessClassification.OPEN:
        raise NotFoundError(
            f"Tile version '{ref.version}' of '{ref.layer_slug}' is not published "
            "for this deployment."
        )
    if layer.slug == ADMIN_BOUNDARIES_LAYER:
        return render_admin_tile(session, ref, audience)
    if layer.slug == "rivers":
        return render_river_tile(session, ref, audience)
    raise NotFoundError(
        f"Tile version '{ref.version}' of '{ref.layer_slug}' is not published for this deployment."
    )
