"""Approved-boundary clip geometries used by overlay pipelines."""

from __future__ import annotations

from shapely import wkb
from shapely.geometry.base import BaseGeometry
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import BoundaryVersion
from app.etl.fsutil import AcquisitionError


def clip_polygon(
    session: Session, boundary_version_code: str
) -> tuple[BoundaryVersion, BaseGeometry]:
    """Union of division polygons for a staged/published boundary version."""
    bv = session.scalars(
        select(BoundaryVersion).where(BoundaryVersion.code == boundary_version_code)
    ).one_or_none()
    if bv is None:
        raise AcquisitionError(f"unknown boundary version '{boundary_version_code}'")
    row = session.execute(
        text(
            "SELECT ST_AsBinary(ST_UnaryUnion(ST_Collect(geom))) "
            "FROM admin_units WHERE boundary_version_id = :bv AND level = 'division'"
        ),
        {"bv": bv.id},
    ).scalar()
    if row is None:
        raise AcquisitionError(
            f"boundary version '{boundary_version_code}' has no division geometries to clip against"
        )
    geom = wkb.loads(bytes(row))
    if geom.is_empty:
        raise AcquisitionError(f"clip geometry for '{boundary_version_code}' is empty")
    return bv, geom


def unit_polygon(
    session: Session, boundary_version_code: str, code: str
) -> tuple[BoundaryVersion, BaseGeometry]:
    """Single administrative unit geometry used as a processing clip (pilot districts)."""
    bv = session.scalars(
        select(BoundaryVersion).where(BoundaryVersion.code == boundary_version_code)
    ).one_or_none()
    if bv is None:
        raise AcquisitionError(f"unknown boundary version '{boundary_version_code}'")
    row = session.execute(
        text(
            "SELECT ST_AsBinary(geom) FROM admin_units "
            "WHERE boundary_version_id = :bv AND code = :code"
        ),
        {"bv": bv.id, "code": code},
    ).scalar()
    if row is None:
        raise AcquisitionError(
            f"administrative unit '{code}' is not in boundary version '{boundary_version_code}'"
        )
    geom = wkb.loads(bytes(row))
    if geom.is_empty:
        raise AcquisitionError(f"clip geometry for '{code}' is empty")
    return bv, geom
