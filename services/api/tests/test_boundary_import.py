import json
import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AdminUnit, BoundaryVersion, Dataset, IngestionRun
from app.domain import IngestionRunStatus, IngestionStatus
from app.etl.boundaries import BoundaryImportError, import_boundaries
from app.etl.manifest import BoundaryManifest

from .conftest import DEMO_MANIFEST

pytestmark = pytest.mark.integration


def _copy_demo(tmp_path: Path) -> Path:
    for f in DEMO_MANIFEST.parent.iterdir():
        shutil.copy(f, tmp_path / f.name)
    return tmp_path / "manifest.json"


def _edit(path: Path, fn) -> None:  # type: ignore[no-untyped-def]
    data = json.loads(path.read_text())
    fn(data)
    path.write_text(json.dumps(data))


def test_demo_import_loads_hierarchy_and_records_provenance(db: Session) -> None:
    report = import_boundaries(db, BoundaryManifest.load(DEMO_MANIFEST))
    assert report.counts == {"division": 2, "district": 4, "upazila": 8}
    assert len(report.input_checksum_sha256) == 64

    bv = db.scalars(select(BoundaryVersion)).one()
    assert bv.is_default and bv.is_demo
    assert all(u.is_demo for u in db.scalars(select(AdminUnit)))

    ds = db.scalars(select(Dataset).where(Dataset.slug == "demo-admin-boundaries")).one()
    assert ds.ingestion_status is IngestionStatus.INGESTED
    assert ds.checksum_sha256 == report.input_checksum_sha256
    assert [v.unit for v in ds.variables] == ["n/a"]
    run = db.scalars(select(IngestionRun)).one()
    assert run.status is IngestionRunStatus.SUCCEEDED
    assert run.records_loaded == 14


def test_reimport_same_version_is_rejected_and_logged(db: Session) -> None:
    m = BoundaryManifest.load(DEMO_MANIFEST)
    import_boundaries(db, m)
    with pytest.raises(BoundaryImportError, match="immutable"):
        import_boundaries(db, m)
    runs = db.scalars(select(IngestionRun).order_by(IngestionRun.id)).all()
    assert [r.status for r in runs] == [IngestionRunStatus.SUCCEEDED, IngestionRunStatus.FAILED]
    assert db.scalar(select(func.count()).select_from(AdminUnit)) == 14


def test_missing_parent_aborts_whole_import(db: Session, tmp_path: Path) -> None:
    manifest = _copy_demo(tmp_path)

    def orphan(d: dict) -> None:  # type: ignore[type-arg]
        d["features"][0]["properties"]["parent"] = "NOPE"

    _edit(tmp_path / "upazilas.geojson", orphan)
    with pytest.raises(BoundaryImportError, match="parent code 'NOPE'"):
        import_boundaries(db, BoundaryManifest.load(manifest))
    assert db.scalar(select(func.count()).select_from(AdminUnit)) == 0
    assert db.scalar(select(func.count()).select_from(BoundaryVersion)) == 0
    ds = db.scalars(select(Dataset)).one()
    assert ds.ingestion_status is IngestionStatus.FAILED
    assert "NOPE" in (ds.ingestion_status_message or "")


def test_duplicate_code_is_rejected(db: Session, tmp_path: Path) -> None:
    manifest = _copy_demo(tmp_path)

    def dup(d: dict) -> None:  # type: ignore[type-arg]
        d["features"][1]["properties"]["code"] = d["features"][0]["properties"]["code"]

    _edit(tmp_path / "districts.geojson", dup)
    with pytest.raises(BoundaryImportError, match="duplicate code"):
        import_boundaries(db, BoundaryManifest.load(manifest))


def test_non_wgs84_crs_is_rejected(db: Session, tmp_path: Path) -> None:
    manifest = _copy_demo(tmp_path)
    _edit(
        tmp_path / "divisions.geojson",
        lambda d: d.update({"crs": {"type": "name", "properties": {"name": "EPSG:32646"}}}),
    )
    with pytest.raises(BoundaryImportError, match="not WGS 84"):
        import_boundaries(db, BoundaryManifest.load(manifest))


def test_invalid_geometry_is_repaired_and_reported(db: Session, tmp_path: Path) -> None:
    manifest = _copy_demo(tmp_path)
    bowtie = {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]}
    _edit(tmp_path / "upazilas.geojson", lambda d: d["features"][0].update({"geometry": bowtie}))
    report = import_boundaries(db, BoundaryManifest.load(manifest))
    assert report.repaired_geometries == 1
    assert any("repaired" in w for w in report.warnings)


def test_non_demo_unverified_default_is_refused(db: Session, tmp_path: Path) -> None:
    manifest = _copy_demo(tmp_path)
    _edit(
        manifest,
        lambda d: d.update({"is_demo": False, "code_system": "source_native"}),
    )
    with pytest.raises(BoundaryImportError, match="licence is not verified"):
        import_boundaries(db, BoundaryManifest.load(manifest))
    report = import_boundaries(db, BoundaryManifest.load(manifest), allow_unverified_default=True)
    assert any("UNVERIFIED" in w for w in report.warnings)


def test_new_default_version_replaces_previous(db: Session, tmp_path: Path) -> None:
    import_boundaries(db, BoundaryManifest.load(DEMO_MANIFEST))
    manifest = _copy_demo(tmp_path)
    _edit(manifest, lambda d: d["boundary_version"].update({"code": "demo-grid-v2"}))
    import_boundaries(db, BoundaryManifest.load(manifest))
    defaults = db.scalars(select(BoundaryVersion.code).where(BoundaryVersion.is_default)).all()
    assert defaults == ["demo-grid-v2"]
