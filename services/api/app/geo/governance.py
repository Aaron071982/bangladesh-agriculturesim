"""Assurance milestones, the publication gate, and publish / withdraw / rollback.

Governance events are append-only; the current state of a milestone is its latest event.
Publications are never deleted or edited: publishing supersedes the active publication, and a
rollback publishes an earlier artifact again as a new publication that points at the old one.

`government_certified` is a separate milestone that no code path grants automatically; nothing
in this module treats operational validation as government certification.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models import (
    BoundaryVersion,
    Dataset,
    GovernanceEvent,
    LayerPublication,
    SpatialAsset,
    SpatialLayer,
    SpatialQualityAssessment,
    VectorFeatureSet,
)
from app.domain import (
    AccessClassification,
    AssuranceMilestone,
    GovernanceAction,
    LicenseStatus,
    PublicationAudience,
    PublicationStatus,
    QaSeverity,
    QualityStatus,
    UsePermission,
)

ADMIN_BOUNDARIES_LAYER = "admin-boundaries"

REQUIRED_MILESTONES: dict[PublicationAudience, tuple[AssuranceMilestone, ...]] = {
    PublicationAudience.INTERNAL: (
        AssuranceMilestone.LICENSE_REVIEWED,
        AssuranceMilestone.TECHNICALLY_VALIDATED,
        AssuranceMilestone.APPROVED_INTERNAL,
    ),
    PublicationAudience.PUBLIC: (
        AssuranceMilestone.LICENSE_REVIEWED,
        AssuranceMilestone.TECHNICALLY_VALIDATED,
        AssuranceMilestone.APPROVED_INTERNAL,
        AssuranceMilestone.APPROVED_PUBLIC,
    ),
}


class GovernanceError(Exception):
    """A governance rule refused the requested action."""


Artifact = BoundaryVersion | VectorFeatureSet | SpatialAsset


def _actor(actor: str) -> str:
    actor = actor.strip()
    if not actor:
        raise GovernanceError("an accountable actor name is required")
    return actor


def record_event(
    session: Session,
    dataset: Dataset,
    milestone: AssuranceMilestone,
    *,
    actor: str,
    action: GovernanceAction = GovernanceAction.GRANT,
    evidence: str | None = None,
    notes: str | None = None,
) -> GovernanceEvent:
    event = GovernanceEvent(
        dataset=dataset,
        milestone=milestone,
        action=action,
        actor=_actor(actor),
        occurred_at=datetime.now(UTC),
        evidence=evidence,
        notes=notes,
    )
    session.add(event)
    session.flush()
    return event


def milestone_state(session: Session, dataset_id: int) -> dict[AssuranceMilestone, GovernanceEvent]:
    """Latest *granted* event per milestone (revoked milestones are absent)."""
    events = session.scalars(
        select(GovernanceEvent)
        .where(GovernanceEvent.dataset_id == dataset_id)
        .order_by(GovernanceEvent.id)
    ).all()
    latest: dict[AssuranceMilestone, GovernanceEvent] = {}
    for e in events:
        latest[e.milestone] = e
    return {m: e for m, e in latest.items() if e.action is GovernanceAction.GRANT}


def grant(
    session: Session,
    dataset: Dataset,
    milestone: AssuranceMilestone,
    *,
    actor: str,
    evidence: str | None = None,
    notes: str | None = None,
) -> GovernanceEvent:
    """Grant a milestone after checking its preconditions."""
    if milestone is AssuranceMilestone.LICENSE_REVIEWED and not dataset.is_demo:
        if dataset.license_status is not LicenseStatus.VERIFIED or not dataset.license_name:
            raise GovernanceError(
                "license_reviewed requires a verified licence (name, verifier, date) on the dataset"
            )
        if not dataset.license_evidence_sha256:
            raise GovernanceError("license_reviewed requires an archived licence evidence file")
    if milestone is AssuranceMilestone.TECHNICALLY_VALIDATED and dataset.quality_status in (
        QualityStatus.NOT_ASSESSED,
        QualityStatus.FAILED,
    ):
        raise GovernanceError(
            f"technically_validated requires passing QA (current: {dataset.quality_status.value})"
        )
    if milestone is AssuranceMilestone.APPROVED_PUBLIC and dataset.redistribution in (
        UsePermission.NOT_PERMITTED,
        UsePermission.UNKNOWN,
    ):
        raise GovernanceError(
            "approved_public requires redistribution to be permitted or conditional by the licence"
        )
    if milestone is AssuranceMilestone.GOVERNMENT_CERTIFIED and not evidence:
        raise GovernanceError("government_certified requires evidence of the certifying authority")
    return record_event(session, dataset, milestone, actor=actor, evidence=evidence, notes=notes)


def revoke(
    session: Session,
    dataset: Dataset,
    milestone: AssuranceMilestone,
    *,
    actor: str,
    notes: str | None = None,
) -> GovernanceEvent:
    return record_event(
        session, dataset, milestone, actor=actor, action=GovernanceAction.REVOKE, notes=notes
    )


def _artifact_qa_failures(session: Session, artifact: Artifact) -> int:
    col = {
        BoundaryVersion: SpatialQualityAssessment.boundary_version_id,
        VectorFeatureSet: SpatialQualityAssessment.feature_set_id,
        SpatialAsset: SpatialQualityAssessment.asset_id,
    }[type(artifact)]
    return len(
        session.scalars(
            select(SpatialQualityAssessment.id).where(
                col == artifact.id, SpatialQualityAssessment.severity == QaSeverity.FAIL
            )
        ).all()
    )


@dataclass
class GateResult:
    allowed: bool
    reasons: list[str]


def publication_gate(
    session: Session, dataset: Dataset, artifact: Artifact, audience: PublicationAudience
) -> GateResult:
    reasons: list[str] = []
    if dataset.access_classification is not AccessClassification.OPEN:
        reasons.append(
            f"dataset access classification is '{dataset.access_classification.value}'; "
            "restricted data are never published through tile services"
        )
    if not dataset.is_demo and dataset.license_status is not LicenseStatus.VERIFIED:
        reasons.append("licence is not verified")
    state = milestone_state(session, dataset.id)
    missing = [m.value for m in REQUIRED_MILESTONES[audience] if m not in state]
    if missing:
        reasons.append(f"missing assurance milestones: {', '.join(missing)}")
    if dataset.quality_status in (QualityStatus.FAILED, QualityStatus.NOT_ASSESSED):
        reasons.append(f"quality status is '{dataset.quality_status.value}'")
    failures = _artifact_qa_failures(session, artifact)
    if failures:
        reasons.append(f"{failures} QA checks failed for this artifact")
    return GateResult(allowed=not reasons, reasons=reasons)


def _artifact_kwargs(artifact: Artifact) -> dict[str, int]:
    if isinstance(artifact, BoundaryVersion):
        return {"boundary_version_id": artifact.id}
    if isinstance(artifact, VectorFeatureSet):
        return {"feature_set_id": artifact.id}
    return {"asset_id": artifact.id}


def active_publication(session: Session, layer: SpatialLayer) -> LayerPublication | None:
    return session.scalars(
        select(LayerPublication).where(
            LayerPublication.layer_id == layer.id,
            LayerPublication.status == PublicationStatus.ACTIVE,
        )
    ).one_or_none()


def _end_active(
    session: Session, layer: SpatialLayer, actor: str, status: PublicationStatus
) -> None:
    current = active_publication(session, layer)
    if current is not None:
        current.status = status
        current.ended_at = datetime.now(UTC)
        current.ended_by = actor
        session.flush()


def _sync_default_boundary(
    session: Session, layer: SpatialLayer, artifact: Artifact | None
) -> None:
    """Keep the Phase 1 `is_default` flag in step with the active admin-boundaries publication."""
    if layer.slug != ADMIN_BOUNDARIES_LAYER:
        return
    session.execute(update(BoundaryVersion).values(is_default=False))
    if isinstance(artifact, BoundaryVersion):
        artifact.is_default = True
    session.flush()


def publish(
    session: Session,
    layer: SpatialLayer,
    artifact: Artifact,
    *,
    version: str,
    audience: PublicationAudience,
    actor: str,
    notes: str | None = None,
    rollback_of: LayerPublication | None = None,
) -> LayerPublication:
    actor = _actor(actor)
    if layer.access_classification is not AccessClassification.OPEN:
        raise GovernanceError(
            f"layer '{layer.slug}' is {layer.access_classification.value}; it is never published"
        )
    dataset = session.get_one(Dataset, artifact.dataset_id)
    gate = publication_gate(session, dataset, artifact, audience)
    if not gate.allowed:
        raise GovernanceError("publication refused: " + "; ".join(gate.reasons))
    _end_active(session, layer, actor, PublicationStatus.SUPERSEDED)
    layer.dataset_id = dataset.id
    pub = LayerPublication(
        layer=layer,
        version=version,
        audience=audience,
        status=PublicationStatus.ACTIVE,
        published_at=datetime.now(UTC),
        published_by=actor,
        rollback_of=rollback_of.id if rollback_of else None,
        notes=notes,
        **_artifact_kwargs(artifact),
    )
    session.add(pub)
    session.flush()
    _sync_default_boundary(session, layer, artifact)
    return pub


def withdraw(
    session: Session, layer: SpatialLayer, *, actor: str, notes: str | None = None
) -> LayerPublication:
    actor = _actor(actor)
    current = active_publication(session, layer)
    if current is None:
        raise GovernanceError(f"layer '{layer.slug}' has no active publication")
    if notes:
        current.notes = (current.notes + "\n" if current.notes else "") + f"Withdrawn: {notes}"
    _end_active(session, layer, actor, PublicationStatus.WITHDRAWN)
    _sync_default_boundary(session, layer, None)
    return current


def artifact_of(session: Session, pub: LayerPublication) -> Artifact:
    if pub.boundary_version_id is not None:
        return session.get_one(BoundaryVersion, pub.boundary_version_id)
    if pub.feature_set_id is not None:
        return session.get_one(VectorFeatureSet, pub.feature_set_id)
    if pub.asset_id is None:
        raise GovernanceError(f"publication {pub.id} has no artifact")
    return session.get_one(SpatialAsset, pub.asset_id)


def rollback(
    session: Session,
    layer: SpatialLayer,
    target: LayerPublication,
    *,
    actor: str,
    notes: str | None = None,
) -> LayerPublication:
    """Re-publish the artifact of an earlier publication (the gate is re-evaluated)."""
    if target.layer_id != layer.id:
        raise GovernanceError("target publication belongs to a different layer")
    if target.status is PublicationStatus.ACTIVE:
        raise GovernanceError("target publication is already active")
    return publish(
        session,
        layer,
        artifact_of(session, target),
        version=target.version,
        audience=target.audience,
        actor=actor,
        notes=notes or f"Rollback to publication {target.id}",
        rollback_of=target,
    )
