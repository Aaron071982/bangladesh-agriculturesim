"""Quality checks for a staged boundary version, computed in PostGIS.

Results are stored in `spatial_quality_assessments`. A `fail` blocks publication; a `warning`
is reported to the steward with the measured values; `pass` records that a check was run.
Areas use the WGS 84 spheroid (`geography`), in square metres.
"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models import BoundaryVersion, IngestionRun, SpatialQualityAssessment
from app.domain import QaSeverity, QualityStatus
from app.etl.manifest import BoundaryManifest


@dataclass
class QaResult:
    check_name: str
    severity: str
    message: str
    metrics: dict[str, Any]
    tolerance: float | None = None


def _scalar_row(session: Session, sql: str, bv: int) -> Any:
    return session.execute(text(sql), {"bv": bv}).one()


def _geometry_integrity(session: Session, bv: int) -> list[QaResult]:
    row = _scalar_row(
        session,
        "SELECT count(*) AS n, count(*) FILTER (WHERE geom IS NULL) AS missing, "
        "count(*) FILTER (WHERE ST_IsEmpty(geom)) AS empty, "
        "count(*) FILTER (WHERE NOT ST_IsValid(geom)) AS invalid, "
        "count(*) FILTER (WHERE ST_SRID(geom) <> 4326) AS wrong_srid, "
        "count(*) FILTER (WHERE GeometryType(geom) <> 'MULTIPOLYGON') AS wrong_type "
        "FROM admin_units WHERE boundary_version_id = :bv",
        bv,
    )
    m = dict(row._mapping)
    bad = m["empty"] + m["invalid"] + m["wrong_srid"] + m["wrong_type"]
    return [
        QaResult(
            "geometry_integrity",
            QaSeverity.FAIL.value if bad else QaSeverity.PASS.value,
            (
                f"{bad} stored geometries are empty, invalid, not EPSG:4326 or not MultiPolygon"
                if bad
                else "All stored geometries are valid EPSG:4326 MultiPolygons"
            ),
            m,
        )
    ]


def _repairs(repaired: int) -> QaResult:
    return QaResult(
        "geometry_repairs",
        QaSeverity.WARNING.value if repaired else QaSeverity.PASS.value,
        (
            f"{repaired} source geometries were invalid and repaired with make_valid; "
            "originals preserved"
            if repaired
            else "No source geometry needed repair"
        ),
        {"repaired": repaired},
    )


def _counts(session: Session, bv: int, m: BoundaryManifest) -> QaResult:
    rows = session.execute(
        text(
            "SELECT level, count(*) FROM admin_units WHERE boundary_version_id = :bv GROUP BY level"
        ),
        {"bv": bv},
    ).all()
    counts = {str(level): int(n) for level, n in rows}
    expected = {
        layer.level.value: layer.expected_count for layer in m.layers if layer.expected_count
    }
    mismatched = {k: v for k, v in expected.items() if counts.get(k) != v}
    return QaResult(
        "feature_counts",
        QaSeverity.FAIL.value if mismatched else QaSeverity.PASS.value,
        (
            f"Counts differ from the source-stated counts: {mismatched}"
            if mismatched
            else (
                "Counts match the source-stated counts"
                if expected
                else "No source-stated counts to compare against"
            )
        ),
        {"counts": counts, "expected": expected},
    )


def _hierarchy(session: Session, bv: int) -> QaResult:
    row = _scalar_row(
        session,
        "SELECT count(*) FILTER (WHERE u.level <> 'division' AND u.parent_id IS NULL) AS orphans, "
        "count(*) FILTER (WHERE u.parent_id IS NOT NULL AND "
        "p.boundary_version_id <> u.boundary_version_id) AS cross_version "
        "FROM admin_units u LEFT JOIN admin_units p ON p.id = u.parent_id "
        "WHERE u.boundary_version_id = :bv",
        bv,
    )
    m = dict(row._mapping)
    bad = m["orphans"] + m["cross_version"]
    return QaResult(
        "hierarchy_codes",
        QaSeverity.FAIL.value if bad else QaSeverity.PASS.value,
        f"{bad} units have a missing or cross-version parent" if bad else "Every unit has a parent",
        m,
    )


def _child_outside_parent(session: Session, bv: int, tol: float) -> QaResult:
    rows = session.execute(
        text(
            "SELECT c.code, 1 - ST_Area(ST_Intersection(c.geom, p.geom)::geography) "
            "/ nullif(ST_Area(c.geom::geography), 0) AS outside "
            "FROM admin_units c JOIN admin_units p ON p.id = c.parent_id "
            "WHERE c.boundary_version_id = :bv AND c.geom IS NOT NULL AND p.geom IS NOT NULL "
            "ORDER BY outside DESC NULLS LAST"
        ),
        {"bv": bv},
    ).all()
    exceeding = [(code, float(r)) for code, r in rows if r is not None and r > tol]
    worst = float(rows[0][1]) if rows and rows[0][1] is not None else 0.0
    return QaResult(
        "child_within_parent",
        QaSeverity.WARNING.value if exceeding else QaSeverity.PASS.value,
        (
            f"{len(exceeding)} units extend outside their parent by more than {tol:.2%} of area"
            if exceeding
            else f"All units lie within their parent (worst {worst:.4%} outside)"
        ),
        {"checked": len(rows), "exceeding": exceeding[:20], "worst_ratio": worst},
        tol,
    )


def _sibling_overlaps(session: Session, bv: int, tol_m2: float) -> QaResult:
    rows = session.execute(
        text(
            "SELECT a.code, b.code, ST_Area(ST_Intersection(a.geom, b.geom)::geography) AS m2 "
            "FROM admin_units a "
            "JOIN admin_units b ON a.boundary_version_id = b.boundary_version_id "
            "AND a.level = b.level AND a.id < b.id AND a.geom && b.geom "
            "AND ST_Intersects(a.geom, b.geom) "
            "WHERE a.boundary_version_id = :bv"
        ),
        {"bv": bv},
    ).all()
    overlaps = sorted(
        ((x, y, float(m2)) for x, y, m2 in rows if m2 and m2 > tol_m2),
        key=lambda t: -t[2],
    )
    total = sum(float(m2 or 0) for _, _, m2 in rows)
    return QaResult(
        "sibling_overlap",
        QaSeverity.WARNING.value if overlaps else QaSeverity.PASS.value,
        (
            f"{len(overlaps)} sibling pairs overlap by more than {tol_m2:,.0f} m²"
            if overlaps
            else f"No sibling pair overlaps by more than {tol_m2:,.0f} m²"
        ),
        {
            "touching_pairs": len(rows),
            "pairs_exceeding": [list(o) for o in overlaps[:20]],
            "total_overlap_m2": total,
        },
        tol_m2,
    )


def _parent_gaps(session: Session, bv: int, tol: float) -> QaResult:
    rows = session.execute(
        text(
            "SELECT p.code, 1 - ST_Area(ST_Intersection(p.geom, ST_Union(c.geom))::geography) "
            "/ nullif(ST_Area(p.geom::geography), 0) AS gap "
            "FROM admin_units p JOIN admin_units c ON c.parent_id = p.id "
            "WHERE p.boundary_version_id = :bv AND p.geom IS NOT NULL AND c.geom IS NOT NULL "
            "GROUP BY p.id, p.code, p.geom ORDER BY gap DESC NULLS LAST"
        ),
        {"bv": bv},
    ).all()
    exceeding = [(code, float(g)) for code, g in rows if g is not None and g > tol]
    worst = float(rows[0][1]) if rows and rows[0][1] is not None else 0.0
    return QaResult(
        "parent_coverage",
        QaSeverity.WARNING.value if exceeding else QaSeverity.PASS.value,
        (
            f"{len(exceeding)} parents are not covered by their children within {tol:.2%}"
            if exceeding
            else f"Children cover every parent (worst gap {worst:.4%})"
        ),
        {"checked": len(rows), "exceeding": exceeding[:20], "worst_ratio": worst},
        tol,
    )


def _area_vs_source(session: Session, bv: int, tol: float) -> QaResult:
    rows = session.execute(
        text(
            "SELECT code, abs(ST_Area(geom::geography) / 1e6 - source_area_sqkm) "
            "/ source_area_sqkm AS diff FROM admin_units "
            "WHERE boundary_version_id = :bv AND geom IS NOT NULL AND source_area_sqkm > 0 "
            "ORDER BY diff DESC"
        ),
        {"bv": bv},
    ).all()
    if not rows:
        return QaResult(
            "area_vs_source",
            QaSeverity.PASS.value,
            "Source does not report areas; not compared",
            {"checked": 0},
            tol,
        )
    exceeding = [(code, float(d)) for code, d in rows if d > tol]
    return QaResult(
        "area_vs_source",
        QaSeverity.WARNING.value if exceeding else QaSeverity.PASS.value,
        (
            f"{len(exceeding)} units differ from the source-reported area by more than {tol:.1%}"
            if exceeding
            else f"Computed areas match source-reported areas within {tol:.1%}"
        ),
        {"checked": len(rows), "exceeding": exceeding[:20], "worst_ratio": float(rows[0][1])},
        tol,
    )


def _names(session: Session, bv: int) -> list[QaResult]:
    row = _scalar_row(
        session,
        "SELECT count(*) FILTER (WHERE name_bn IS NULL) AS missing_bn, count(*) AS n "
        "FROM admin_units WHERE boundary_version_id = :bv",
        bv,
    )
    dups = session.execute(
        text(
            "SELECT level, name_en, count(*) FROM admin_units WHERE boundary_version_id = :bv "
            "GROUP BY level, name_en HAVING count(*) > 1 ORDER BY level, name_en"
        ),
        {"bv": bv},
    ).all()
    results = [
        QaResult(
            "bangla_names",
            QaSeverity.WARNING.value if row.missing_bn else QaSeverity.PASS.value,
            (
                f"{row.missing_bn} of {row.n} units have no Bangla name in the source; none are "
                "generated"
                if row.missing_bn
                else "Every unit has a source-provided Bangla name"
            ),
            {"missing": row.missing_bn, "units": row.n},
        ),
        QaResult(
            "duplicate_names",
            QaSeverity.PASS.value,
            (
                f"{len(dups)} names are shared by more than one unit at the same level; "
                "search and display must disambiguate by parent"
                if dups
                else "No duplicate names within a level"
            ),
            {"duplicates": [[str(lv), n, int(c)] for lv, n, c in dups]},
        ),
    ]
    return results


def run_boundary_checks(
    session: Session,
    bv: BoundaryVersion,
    manifest: BoundaryManifest,
    run: IngestionRun,
    repaired: int,
) -> list[QaResult]:
    q = manifest.qa
    results: list[QaResult] = [
        *_geometry_integrity(session, bv.id),
        _repairs(repaired),
        _counts(session, bv.id, manifest),
        _hierarchy(session, bv.id),
        _child_outside_parent(session, bv.id, q.child_outside_parent_ratio),
        _sibling_overlaps(session, bv.id, q.sibling_overlap_m2),
        _parent_gaps(session, bv.id, q.parent_gap_ratio),
        _area_vs_source(session, bv.id, q.area_mismatch_ratio),
        *_names(session, bv.id),
    ]
    for r in results:
        session.add(
            SpatialQualityAssessment(
                dataset_id=bv.dataset_id,
                ingestion_run_id=run.id,
                boundary_version_id=bv.id,
                check_name=r.check_name,
                severity=QaSeverity(r.severity),
                message=r.message,
                metrics=r.metrics,
                tolerance=r.tolerance,
            )
        )
    session.flush()
    return results


def summarise(results: list[QaResult]) -> QualityStatus:
    severities = {r.severity for r in results}
    if QaSeverity.FAIL.value in severities:
        return QualityStatus.FAILED
    if QaSeverity.WARNING.value in severities:
        return QualityStatus.PASSED_WITH_WARNINGS
    return QualityStatus.PASSED
