import json
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import Select, String, exists, func, or_, select
from sqlalchemy.orm import Session, aliased, defer, joinedload
from sqlalchemy.orm.interfaces import LoaderOption

from app.db.models import (
    AdminCode,
    AdminNameAlias,
    AdminUnit,
    BoundaryVersion,
    LayerPublication,
    SpatialLayer,
)
from app.domain import AdminLevel, PublicationAudience, PublicationStatus
from app.errors import InvalidRequestError, NotFoundError
from app.geo.governance import ADMIN_BOUNDARIES_LAYER
from app.schemas.geography import (
    AdminAliasOut,
    AdminCodeOut,
    AdminLevelCount,
    AdminSummaryOut,
    AdminUnitOut,
    AdminUnitRef,
    BoundaryVersionOut,
    GeoJSONFeature,
    GeoJSONFeatureCollection,
    GeoJSONMeta,
)
from app.schemas.spatial import SearchHitOut


@dataclass(frozen=True)
class UnitFilter:
    level: AdminLevel | None = None
    parent_code: str | None = None
    search: str | None = None
    code: str | None = None


def _servable_publications(audience: PublicationAudience) -> Select[tuple[LayerPublication]]:
    """Admin-boundary publications this deployment may serve (withdrawn ones never are)."""
    return (
        select(LayerPublication)
        .join(SpatialLayer, SpatialLayer.id == LayerPublication.layer_id)
        .where(
            SpatialLayer.slug == ADMIN_BOUNDARIES_LAYER,
            LayerPublication.boundary_version_id.is_not(None),
            LayerPublication.status != PublicationStatus.WITHDRAWN,
            LayerPublication.audience.in_(audience.visible),
        )
    )


def servable_version_ids(audience: PublicationAudience) -> Select[tuple[int | None]]:
    """Ids of boundary versions published to this audience and not withdrawn."""
    return _servable_publications(audience).with_only_columns(LayerPublication.boundary_version_id)


def active_boundary_version_id(session: Session, audience: PublicationAudience) -> int | None:
    pub = session.scalars(
        _servable_publications(audience).where(LayerPublication.status == PublicationStatus.ACTIVE)
    ).one_or_none()
    return pub.boundary_version_id if pub else None


def resolve_boundary_version(
    session: Session, code: str | None, audience: PublicationAudience
) -> BoundaryVersion:
    """The active published version, or a named version that has been published (active or
    superseded) for this audience. Staged, withdrawn and other-audience versions are hidden."""
    stmt = select(BoundaryVersion).options(joinedload(BoundaryVersion.dataset))
    if code is None:
        bv_id = active_boundary_version_id(session, audience)
        if bv_id is None:
            raise NotFoundError(
                "No boundary version is published for this deployment. Import and publish "
                "administrative boundaries (see docs/SPATIAL_INGESTION.md) or pass "
                "?boundary_version=<code>."
            )
        return session.scalars(stmt.where(BoundaryVersion.id == bv_id)).one()
    published_ids = servable_version_ids(audience)
    bv = session.scalars(
        stmt.where(BoundaryVersion.code == code, BoundaryVersion.id.in_(published_ids))
    ).one_or_none()
    if bv is None:
        raise NotFoundError(
            f"Boundary version '{code}' does not exist or is not published for this deployment."
        )
    return bv


def boundary_version_out(bv: BoundaryVersion, active_id: int | None) -> BoundaryVersionOut:
    return BoundaryVersionOut(
        code=bv.code,
        name=bv.name,
        description=bv.description,
        dataset_slug=bv.dataset.slug,
        valid_from=bv.valid_from,
        valid_to=bv.valid_to,
        is_default=bv.id == active_id,
        is_demo=bv.is_demo,
    )


def list_boundary_versions(
    session: Session, audience: PublicationAudience
) -> list[BoundaryVersionOut]:
    published_ids = servable_version_ids(audience)
    rows = session.scalars(
        select(BoundaryVersion)
        .options(joinedload(BoundaryVersion.dataset))
        .where(BoundaryVersion.id.in_(published_ids))
        .order_by(BoundaryVersion.code)
    ).all()
    active_id = active_boundary_version_id(session, audience)
    return sorted(
        (boundary_version_out(bv, active_id) for bv in rows),
        key=lambda b: (not b.is_default, b.code),
    )


def find_unit(
    session: Session, bv: BoundaryVersion, code: str, *, load_geom: bool = True
) -> AdminUnit:
    opts = [_parent_load()] if load_geom else [defer(AdminUnit.geom), _parent_load()]
    unit = session.scalars(
        select(AdminUnit)
        .options(*opts)
        .where(AdminUnit.boundary_version_id == bv.id, AdminUnit.code == code)
    ).one_or_none()
    if unit is None:
        raise NotFoundError(
            f"Administrative unit '{code}' not found in boundary version '{bv.code}'."
        )
    return unit


def _filtered(bv: BoundaryVersion, session: Session, f: UnitFilter) -> Select[tuple[AdminUnit]]:
    stmt = select(AdminUnit).where(AdminUnit.boundary_version_id == bv.id)
    if f.code is not None:
        stmt = stmt.where(AdminUnit.code == f.code)
    if f.parent_code is not None:
        parent = find_unit(session, bv, f.parent_code)
        if f.level is not None and f.level.parent_level != parent.level:
            raise InvalidRequestError(
                f"A {f.level.value} cannot have a {parent.level.value} as its parent."
            )
        stmt = stmt.where(AdminUnit.parent_id == parent.id)
    if f.level is not None:
        stmt = stmt.where(AdminUnit.level == f.level)
    if f.search:
        escaped = f.search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        alias_hit = exists(
            select(AdminNameAlias.id).where(
                AdminNameAlias.admin_unit_id == AdminUnit.id,
                AdminNameAlias.name.ilike(pattern, escape="\\"),
            )
        )
        code_hit = exists(
            select(AdminCode.id).where(
                AdminCode.admin_unit_id == AdminUnit.id,
                AdminCode.code.ilike(pattern, escape="\\"),
            )
        )
        stmt = stmt.where(
            or_(
                AdminUnit.name_en.ilike(pattern, escape="\\"),
                AdminUnit.code.ilike(pattern, escape="\\"),
                alias_hit,
                code_hit,
            )
        )
    return stmt


def _parent_ref(unit: AdminUnit) -> AdminUnitRef | None:
    parent = unit.parent
    if parent is None:
        return None
    return AdminUnitRef(code=parent.code, name_en=parent.name_en, level=parent.level)


def _codes_and_aliases(
    session: Session, unit_ids: list[int]
) -> tuple[dict[int, list[AdminCodeOut]], dict[int, list[AdminAliasOut]]]:
    codes: dict[int, list[AdminCodeOut]] = defaultdict(list)
    aliases: dict[int, list[AdminAliasOut]] = defaultdict(list)
    if not unit_ids:
        return codes, aliases
    for code_row in session.scalars(select(AdminCode).where(AdminCode.admin_unit_id.in_(unit_ids))):
        codes[code_row.admin_unit_id].append(
            AdminCodeOut(
                system=code_row.code_system, code=code_row.code, is_primary=code_row.is_primary
            )
        )
    for alias_row in session.scalars(
        select(AdminNameAlias).where(AdminNameAlias.admin_unit_id.in_(unit_ids))
    ):
        aliases[alias_row.admin_unit_id].append(
            AdminAliasOut(name=alias_row.name, lang=alias_row.lang, alias_type=alias_row.alias_type)
        )
    return codes, aliases


def _parse_box2d(value: str | None) -> list[float] | None:
    """Parse PostGIS ``Box2D`` text ``BOX(xmin ymin,xmax ymax)`` into ``[w,s,e,n]``."""
    if not value:
        return None
    text = value.strip()
    if len(text) < 8 or not text.upper().startswith("BOX(") or not text.endswith(")"):
        return None
    try:
        left, right = text[4:-1].split(",", 1)
        west, south = left.split()
        east, north = right.split()
        return [float(west), float(south), float(east), float(north)]
    except (TypeError, ValueError):
        return None


def _bbox_centroid(
    box_text: str | None,
    point: tuple[float | None, float | None],
) -> tuple[list[float] | None, list[float] | None]:
    lng, lat = point
    centroid = None if lng is None or lat is None else [float(lng), float(lat)]
    return _parse_box2d(box_text), centroid


def _parent_load() -> LoaderOption:
    """Parent identity only — never load the parent's toasted geometry."""
    return joinedload(AdminUnit.parent).load_only(
        AdminUnit.id, AdminUnit.code, AdminUnit.name_en, AdminUnit.level
    )


def _to_out(
    unit: AdminUnit,
    bv: BoundaryVersion,
    children_count: int,
    has_geom: bool,
    *,
    codes: list[AdminCodeOut],
    aliases: list[AdminAliasOut],
    bbox: list[float] | None,
    centroid: list[float] | None,
) -> AdminUnitOut:
    return AdminUnitOut(
        code=unit.code,
        name_en=unit.name_en,
        name_bn=unit.name_bn,
        name_bn_available=unit.name_bn is not None,
        level=unit.level,
        parent=_parent_ref(unit),
        boundary_version=bv.code,
        has_geometry=has_geom,
        children_count=children_count,
        is_demo=unit.is_demo,
        entity_id=unit.entity_id,
        bbox=bbox,
        centroid=centroid,
        codes=codes,
        aliases=aliases,
    )


def list_units(
    session: Session, bv: BoundaryVersion, f: UnitFilter, limit: int, offset: int
) -> tuple[list[AdminUnitOut], int]:
    base = _filtered(bv, session, f)
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0

    child = aliased(AdminUnit)
    counts = (
        select(child.parent_id, func.count().label("n"))
        .where(child.parent_id.is_not(None))
        .group_by(child.parent_id)
        .subquery()
    )
    # Profile (COD-AB 64 districts): selecting AdminUnit.geom transferred ~7.5 MB of
    # toasted WKB; four ST_XMin/YMin/XMax/YMax calls detoasted the same payload
    # (~377 ms, ~4.6k buffers). Defer geom and compute Box2D once. label_point is
    # already a stored point (~2 kB) and is the centroid source of record.
    stmt = (
        base.add_columns(
            func.coalesce(counts.c.n, 0),
            AdminUnit.geom.is_not(None),
            func.cast(func.Box2D(AdminUnit.geom), String),
            func.ST_X(AdminUnit.label_point),
            func.ST_Y(AdminUnit.label_point),
        )
        .outerjoin(counts, counts.c.parent_id == AdminUnit.id)
        .options(defer(AdminUnit.geom), _parent_load())
        .order_by(AdminUnit.level, AdminUnit.name_en, AdminUnit.code)
        .limit(limit)
        .offset(offset)
    )
    rows = session.execute(stmt).all()
    units = [row[0] for row in rows]
    code_map, alias_map = _codes_and_aliases(session, [u.id for u in units])
    out = []
    for unit, n, g, box_text, lng, lat in rows:
        bbox, centroid = _bbox_centroid(box_text, (lng, lat))
        out.append(
            _to_out(
                unit,
                bv,
                int(n),
                bool(g),
                codes=code_map[unit.id],
                aliases=alias_map[unit.id],
                bbox=bbox,
                centroid=centroid,
            )
        )
    return out, int(total)


def get_unit(session: Session, bv: BoundaryVersion, code: str) -> AdminUnitOut:
    unit = find_unit(session, bv, code, load_geom=False)
    n = session.scalar(select(func.count()).where(AdminUnit.parent_id == unit.id)) or 0
    has_geom, box_text, lng, lat = session.execute(
        select(
            AdminUnit.geom.is_not(None),
            func.cast(func.Box2D(AdminUnit.geom), String),
            func.ST_X(AdminUnit.label_point),
            func.ST_Y(AdminUnit.label_point),
        ).where(AdminUnit.id == unit.id)
    ).one()
    bbox, centroid = _bbox_centroid(box_text, (lng, lat))
    code_map, alias_map = _codes_and_aliases(session, [unit.id])
    return _to_out(
        unit,
        bv,
        int(n),
        bool(has_geom),
        codes=code_map[unit.id],
        aliases=alias_map[unit.id],
        bbox=bbox,
        centroid=centroid,
    )


def summary(
    session: Session, bv: BoundaryVersion, audience: PublicationAudience
) -> AdminSummaryOut:
    rows = session.execute(
        select(AdminUnit.level, func.count())
        .where(AdminUnit.boundary_version_id == bv.id)
        .group_by(AdminUnit.level)
    ).all()
    by_level = {level: int(n) for level, n in rows}
    return AdminSummaryOut(
        boundary_version=boundary_version_out(bv, active_boundary_version_id(session, audience)),
        counts=[AdminLevelCount(level=lv, count=by_level.get(lv, 0)) for lv in AdminLevel],
    )


def geojson(
    session: Session, bv: BoundaryVersion, f: UnitFilter, simplify_tolerance_deg: float
) -> GeoJSONFeatureCollection:
    if f.level is None and f.parent_code is None and f.code is None:
        raise InvalidRequestError(
            "Specify 'level', 'parent_code' or a single unit code when requesting geometries."
        )
    geom_expr: Any = AdminUnit.geom
    if simplify_tolerance_deg > 0:
        geom_expr = func.ST_Multi(
            func.ST_SimplifyPreserveTopology(AdminUnit.geom, simplify_tolerance_deg)
        )
    stmt = (
        _filtered(bv, session, f)
        .add_columns(func.ST_AsGeoJSON(geom_expr, 6))
        .options(_parent_load())
        .order_by(AdminUnit.code)
    )
    features = [
        GeoJSONFeature(
            id=unit.code,
            geometry=json.loads(gj) if gj else None,
            properties={
                "code": unit.code,
                "name_en": unit.name_en,
                "name_bn": unit.name_bn,
                "level": unit.level.value,
                "parent_code": unit.parent.code if unit.parent else None,
                "boundary_version": bv.code,
                "is_demo": unit.is_demo,
            },
        )
        for unit, gj in session.execute(stmt).all()
    ]
    return GeoJSONFeatureCollection(
        features=features,
        meta=GeoJSONMeta(
            boundary_version=bv.code,
            dataset_slug=bv.dataset.slug,
            is_demo=bv.is_demo,
            simplify_tolerance_deg=simplify_tolerance_deg,
        ),
    )


def unit_geometry(
    session: Session, bv: BoundaryVersion, code: str, simplify_tolerance_deg: float
) -> GeoJSONFeatureCollection:
    """One unit as a FeatureCollection so map clients can fly to or highlight it."""
    find_unit(session, bv, code, load_geom=False)
    return geojson(session, bv, UnitFilter(code=code), simplify_tolerance_deg)


def search_units(
    session: Session, bv: BoundaryVersion, query: str, limit: int
) -> list[SearchHitOut]:
    """Ranked search over English names, source aliases and official codes.

    Bangla names are included when the source supplied them; none are generated.
    """
    q = query.strip()
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"

    hits: list[SearchHitOut] = []
    seen: set[int] = set()

    def add(
        unit: AdminUnit,
        matched_on: Literal["name_en", "alias", "code", "parent"],
        matched_value: str,
    ) -> None:
        if unit.id in seen or len(hits) >= limit:
            return
        seen.add(unit.id)
        hits.append(
            SearchHitOut(
                code=unit.code,
                name_en=unit.name_en,
                name_bn=unit.name_bn,
                name_bn_available=unit.name_bn is not None,
                level=unit.level,
                parent=_parent_ref(unit),
                boundary_version=bv.code,
                matched_on=matched_on,
                matched_value=matched_value,
                is_demo=unit.is_demo,
            )
        )

    # 1. Exact / prefix code matches (any code system).
    code_rows = session.execute(
        select(AdminUnit, AdminCode.code)
        .join(AdminCode, AdminCode.admin_unit_id == AdminUnit.id)
        .options(defer(AdminUnit.geom), _parent_load())
        .where(
            AdminUnit.boundary_version_id == bv.id,
            or_(
                func.lower(AdminCode.code) == q.lower(),
                AdminCode.code.ilike(pattern, escape="\\"),
            ),
        )
        .order_by((func.lower(AdminCode.code) == q.lower()).desc(), AdminUnit.level)
        .limit(limit)
    ).all()
    for unit, code in code_rows:
        add(unit, "code", code)

    # 2. English name matches.
    name_stmt = (
        select(AdminUnit)
        .options(defer(AdminUnit.geom), _parent_load())
        .where(
            AdminUnit.boundary_version_id == bv.id,
            AdminUnit.name_en.ilike(pattern, escape="\\"),
        )
        .order_by(
            (func.lower(AdminUnit.name_en) == q.lower()).desc(),
            AdminUnit.level,
            AdminUnit.name_en,
        )
        .limit(limit)
    )
    for unit in session.scalars(name_stmt):
        add(unit, "name_en", unit.name_en)

    # 3. Historical / alternate aliases from the source.
    alias_rows = session.execute(
        select(AdminUnit, AdminNameAlias.name)
        .join(AdminNameAlias, AdminNameAlias.admin_unit_id == AdminUnit.id)
        .options(defer(AdminUnit.geom), _parent_load())
        .where(
            AdminUnit.boundary_version_id == bv.id,
            AdminNameAlias.name.ilike(pattern, escape="\\"),
        )
        .order_by(AdminUnit.level, AdminNameAlias.name)
        .limit(limit)
    ).all()
    for unit, alias in alias_rows:
        add(unit, "alias", alias)

    # 4. Parent division / district name or code (does not fabricate child names).
    parent = aliased(AdminUnit)
    parent_stmt = (
        select(AdminUnit, parent.name_en, parent.code)
        .join(parent, parent.id == AdminUnit.parent_id)
        .options(defer(AdminUnit.geom), _parent_load())
        .where(
            AdminUnit.boundary_version_id == bv.id,
            or_(
                parent.name_en.ilike(pattern, escape="\\"),
                parent.code.ilike(pattern, escape="\\"),
            ),
        )
        .order_by(AdminUnit.level, AdminUnit.name_en)
        .limit(limit)
    )
    for unit, parent_name, parent_code in session.execute(parent_stmt).all():
        add(unit, "parent", parent_name or parent_code)

    return hits
