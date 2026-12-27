"""Publication gate, audience gating and append-only governance."""

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import (
    AdminCode,
    AdminGeometryRepair,
    AdminUnit,
    BoundaryVersion,
    Dataset,
    GovernanceEvent,
    SpatialQualityAssessment,
)
from app.domain import (
    AccessClassification,
    AssuranceMilestone,
    CodeSystem,
    GovernanceAction,
    PublicationAudience,
    PublicationStatus,
    QualityStatus,
)
from app.etl.boundaries import import_boundaries
from app.etl.manifest import BoundaryManifest
from app.geo import governance
from app.geo.demo import DEMO_ACTOR, load_demo
from app.geo.registry import get_layer, sync_layers
from app.main import create_app

from .conftest import DEMO_MANIFEST

pytestmark = pytest.mark.integration


def _settings(
    spatial_audience: PublicationAudience = PublicationAudience.PUBLIC,
) -> Settings:
    return Settings(database_url=os.environ["DATABASE_URL"], spatial_audience=spatial_audience)


def test_demo_import_creates_codes_entities_qa_and_repairs_table(db: Session) -> None:
    report = import_boundaries(db, BoundaryManifest.load(DEMO_MANIFEST), run_manifest_dir=None)
    assert report.quality_status == QualityStatus.PASSED_WITH_WARNINGS.value
    codes = db.scalars(select(AdminCode)).all()
    assert {c.code_system for c in codes} == {CodeSystem.DEMO}
    assert len(codes) == 14
    units = db.scalars(select(AdminUnit)).all()
    assert all(u.entity_id is not None for u in units)
    assert all(u.geom_sha256 and u.label_point is not None for u in units)
    qa = db.scalars(select(SpatialQualityAssessment.check_name)).all()
    assert "bangla_names" in qa
    assert db.scalar(select(AdminGeometryRepair.id).limit(1)) is None
    events = db.scalars(select(GovernanceEvent.milestone)).all()
    assert AssuranceMilestone.ACQUIRED in events
    assert AssuranceMilestone.METADATA_INSPECTED in events


def test_unpublished_demo_is_hidden_from_api(client: TestClient, demo_staged: Session) -> None:
    r = client.get("/api/v1/admin-units", params={"level": "division"})
    assert r.status_code == 404
    assert client.get("/api/v1/boundary-versions").json()["data"] == []


def test_seed_demo_is_visible_to_public_audience(client: TestClient, demo_loaded: Session) -> None:
    r = client.get("/api/v1/admin-units", params={"level": "division"})
    assert r.status_code == 200
    assert r.json()["meta"]["total"] == 2
    versions = client.get("/api/v1/boundary-versions").json()["data"]
    assert versions[0]["is_default"] is True
    assert versions[0]["code"] == "demo-grid-v1"
    actors = demo_loaded.scalars(select(GovernanceEvent.actor)).all()
    assert DEMO_ACTOR in actors


def test_internal_publication_hidden_from_public_deployment(db: Session) -> None:
    load_demo(db, audience=PublicationAudience.INTERNAL)
    public = TestClient(create_app(_settings(spatial_audience=PublicationAudience.PUBLIC)))
    internal = TestClient(create_app(_settings(spatial_audience=PublicationAudience.INTERNAL)))
    assert public.get("/api/v1/admin-units", params={"level": "division"}).status_code == 404
    assert internal.get("/api/v1/admin-units", params={"level": "division"}).status_code == 200


def test_publish_refused_without_milestones(db: Session) -> None:
    import_boundaries(db, BoundaryManifest.load(DEMO_MANIFEST))
    bv = db.scalars(select(BoundaryVersion)).one()
    with pytest.raises(governance.GovernanceError, match="missing assurance milestones"):
        governance.publish(
            db,
            get_layer(db, governance.ADMIN_BOUNDARIES_LAYER),
            bv,
            version=bv.code,
            audience=PublicationAudience.PUBLIC,
            actor="tester",
        )


def test_restricted_layer_is_never_published(db: Session) -> None:
    load_demo(db)
    bv = db.scalars(select(BoundaryVersion)).one()
    layer = get_layer(db, "soil")
    assert layer.access_classification is AccessClassification.RESTRICTED
    with pytest.raises(governance.GovernanceError, match="never published"):
        governance.publish(
            db,
            layer,
            bv,
            version="x",
            audience=PublicationAudience.INTERNAL,
            actor="tester",
        )


def test_withdraw_hides_layer_and_rollback_restores(db: Session) -> None:
    _, first = load_demo(db)
    layer = get_layer(db, governance.ADMIN_BOUNDARIES_LAYER)
    withdrawn = governance.withdraw(db, layer, actor="tester", notes="test")
    db.commit()
    assert withdrawn.status is PublicationStatus.WITHDRAWN
    public = TestClient(create_app(_settings()))
    assert public.get("/api/v1/admin-units", params={"level": "division"}).status_code == 404
    restored = governance.rollback(db, layer, first, actor="tester")
    db.commit()
    assert restored.rollback_of == first.id
    assert restored.status is PublicationStatus.ACTIVE
    assert public.get("/api/v1/admin-units", params={"level": "division"}).status_code == 200


def test_governance_events_are_append_only(db: Session) -> None:
    load_demo(db)
    ev = db.scalars(select(GovernanceEvent)).first()
    assert ev is not None
    with pytest.raises(Exception, match="append-only"):
        db.execute(
            text("UPDATE governance_events SET notes = 'tamper' WHERE id = :id"), {"id": ev.id}
        )
        db.flush()
    db.rollback()
    with pytest.raises(Exception, match="append-only"):
        db.execute(text("DELETE FROM governance_events WHERE id = :id"), {"id": ev.id})
        db.flush()
    db.rollback()


def test_publication_status_cannot_be_rewritten(db: Session) -> None:
    _, pub = load_demo(db)
    with pytest.raises(Exception, match="only the status"):
        db.execute(
            text("UPDATE layer_publications SET published_by = 'forged' WHERE id = :id"),
            {"id": pub.id},
        )
        db.flush()
    db.rollback()


def test_sync_layers_inserts_restricted_placeholders(db: Session) -> None:
    layers = sync_layers(db)
    assert "agro-ecological-zones" in layers
    assert layers["soil"].access_classification is AccessClassification.RESTRICTED
    assert layers["admin-boundaries"].default_visible is True


def test_failed_qa_blocks_technical_validation(db: Session) -> None:
    import_boundaries(db, BoundaryManifest.load(DEMO_MANIFEST))
    ds = db.scalars(select(Dataset).where(Dataset.slug == "demo-admin-boundaries")).one()
    ds.quality_status = QualityStatus.FAILED
    db.flush()
    with pytest.raises(governance.GovernanceError, match="passing QA"):
        governance.grant(db, ds, AssuranceMilestone.TECHNICALLY_VALIDATED, actor="tester")


def test_license_reviewed_requires_evidence_on_non_demo(db: Session) -> None:
    import_boundaries(db, BoundaryManifest.load(DEMO_MANIFEST))
    ds = db.scalars(select(Dataset).where(Dataset.slug == "demo-admin-boundaries")).one()
    ds.is_demo = False
    db.flush()
    with pytest.raises(governance.GovernanceError, match="verified licence"):
        governance.grant(db, ds, AssuranceMilestone.LICENSE_REVIEWED, actor="tester")
    assert (
        db.scalars(
            select(GovernanceEvent).where(
                GovernanceEvent.milestone == AssuranceMilestone.LICENSE_REVIEWED,
                GovernanceEvent.action == GovernanceAction.GRANT,
            )
        ).first()
        is None
    )
