"""Load and publish the synthetic DEMO boundary grid (development and tests only).

The demo goes through the same pipeline and publication gate as real data; its governance
events are attributed to the seeding tool so they are never mistaken for a steward decision.
"""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import BoundaryVersion, Dataset, LayerPublication
from app.domain import AssuranceMilestone, PublicationAudience
from app.etl.boundaries import ImportReport, import_boundaries
from app.etl.manifest import BoundaryManifest
from app.geo import governance
from app.geo.registry import get_layer

DEMO_MANIFEST = Path(__file__).resolve().parents[1] / "etl" / "fixtures" / "demo" / "manifest.json"
DEMO_ACTOR = "bdtwin seed-demo (synthetic project fixture)"


def load_demo(
    session: Session, audience: PublicationAudience = PublicationAudience.PUBLIC
) -> tuple[ImportReport, LayerPublication]:
    manifest = BoundaryManifest.load(DEMO_MANIFEST)
    report = import_boundaries(session, manifest)
    bv = session.scalars(
        select(BoundaryVersion).where(BoundaryVersion.code == report.boundary_version)
    ).one()
    dataset = session.get_one(Dataset, bv.dataset_id)
    milestones = [
        AssuranceMilestone.LICENSE_REVIEWED,
        AssuranceMilestone.TECHNICALLY_VALIDATED,
        AssuranceMilestone.APPROVED_INTERNAL,
    ]
    if audience is PublicationAudience.PUBLIC:
        milestones.append(AssuranceMilestone.APPROVED_PUBLIC)
    for m in milestones:
        governance.record_event(
            session,
            dataset,
            m,
            actor=DEMO_ACTOR,
            notes="Synthetic fixture created by the project; not a real dataset.",
        )
    pub = governance.publish(
        session,
        get_layer(session, governance.ADMIN_BOUNDARIES_LAYER),
        bv,
        version=bv.code,
        audience=audience,
        actor=DEMO_ACTOR,
        notes="Synthetic DEMO grid",
    )
    session.commit()
    return report, pub
