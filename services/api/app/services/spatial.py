"""Spatial layer registry as seen by a deployment audience."""

from typing import Literal

from sqlalchemy import select
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session, joinedload

from app.db.models import (
    BoundaryVersion,
    Dataset,
    GovernanceEvent,
    LayerPublication,
    SpatialAsset,
    SpatialLayer,
    VectorFeatureSet,
)
from app.domain import (
    AccessClassification,
    AssuranceMilestone,
    GovernanceAction,
    LayerKind,
    PublicationAudience,
    PublicationStatus,
)
from app.errors import NotFoundError
from app.geo.registry import LAYERS, LAYERS_BY_SLUG, LayerDefinition
from app.schemas.spatial import (
    LayerPublicationOut,
    SpatialLayerCoverageOut,
    SpatialLayerLegendOut,
    SpatialLayerMetadataOut,
    SpatialLayerOut,
    SpatialLayerProvenanceOut,
)


def _visible_publication(
    layer: SpatialLayer, audience: PublicationAudience
) -> LayerPublication | None:
    visible = set(audience.visible)
    candidates = [
        p
        for p in layer.publications
        if p.status != PublicationStatus.WITHDRAWN and p.audience in visible
    ]
    active = [p for p in candidates if p.status == PublicationStatus.ACTIVE]
    if active:
        return active[0]
    return candidates[0] if candidates else None


def _tile_template(layer: SpatialLayer, pub: LayerPublication) -> str | None:
    if layer.kind is LayerKind.RASTER and pub.asset_id is not None:
        return f"/spatial/raster/{layer.slug}/{pub.version}/{{z}}/{{x}}/{{y}}.png"
    if layer.kind is LayerKind.BASEMAP and pub.asset_id is not None:
        return f"/spatial/basemap/{pub.version}/tiles.pmtiles"
    if layer.kind.value not in {"vector", "basemap"}:
        return None
    if pub.boundary_version_id is None and pub.feature_set_id is None:
        return None
    return f"/spatial/tiles/{layer.slug}/{pub.version}/{{z}}/{{x}}/{{y}}"


def _to_out(
    session: Session, layer: SpatialLayer, audience: PublicationAudience
) -> SpatialLayerOut:
    dataset = layer.dataset
    if layer.access_classification is not AccessClassification.OPEN:
        availability: Literal["served", "planned", "restricted", "unpublished"] = "restricted"
        pub = None
    else:
        pub = _visible_publication(layer, audience)
        if pub is not None:
            availability = "served"
        elif layer.dataset_id is None:
            availability = "planned"
        else:
            availability = "unpublished"
    available = availability == "served"
    bv_code: str | None = None
    if pub is not None and pub.boundary_version_id is not None:
        bv = session.get(BoundaryVersion, pub.boundary_version_id)
        bv_code = bv.code if bv else None
    publication = (
        LayerPublicationOut(
            version=pub.version,
            audience=pub.audience,
            status=pub.status,
            boundary_version=bv_code,
            tile_template=_tile_template(layer, pub) if available else None,
        )
        if pub is not None and available
        else None
    )
    return SpatialLayerOut(
        slug=layer.slug,
        name=layer.name,
        description=layer.description,
        kind=layer.kind,
        category=layer.category,
        available=available,
        availability=availability,
        visibility_default=layer.default_visible,
        opacity_default=layer.default_opacity,
        legend=layer.legend,
        intended_use=layer.intended_use,
        limitations=layer.limitations,
        attribution=dataset.attribution if dataset else None,
        planned_source=layer.planned_source,
        access_classification=layer.access_classification,
        dataset_slug=dataset.slug if dataset else None,
        is_demo=bool(dataset.is_demo) if dataset else False,
        publication=publication,
        min_zoom=layer.min_zoom,
        max_zoom=layer.max_zoom,
        supports_3d=layer.supports_3d,
        sort_order=layer.sort_order,
        temporal_type=layer.temporal_type,
        reference_date=layer.reference_date,
        observation_start=layer.observation_start,
        observation_end=layer.observation_end,
        update_frequency=layer.update_frequency,
        available_timestamps=layer.available_timestamps,
    )


def _fallback_out(defn: LayerDefinition) -> SpatialLayerOut:
    """Read-only representation of a built-in layer before ``bdtwin geo sync-layers`` runs."""
    availability: Literal["served", "planned", "restricted", "unpublished"] = (
        "restricted" if defn.access_classification is not AccessClassification.OPEN else "planned"
    )
    return SpatialLayerOut(
        slug=defn.slug,
        name=defn.name,
        description=defn.description,
        kind=defn.kind,
        category=defn.category,
        available=False,
        availability=availability,
        visibility_default=defn.default_visible,
        opacity_default=defn.default_opacity,
        legend=defn.legend,
        intended_use=defn.intended_use,
        limitations=defn.limitations,
        attribution=None,
        planned_source=defn.planned_source,
        access_classification=defn.access_classification,
        dataset_slug=None,
        is_demo=False,
        publication=None,
        min_zoom=defn.min_zoom,
        max_zoom=defn.max_zoom,
        supports_3d=defn.supports_3d,
        sort_order=defn.sort_order,
        temporal_type=defn.temporal_type,
        reference_date=defn.reference_date,
        observation_start=defn.observation_start,
        observation_end=defn.observation_end,
        update_frequency=defn.update_frequency,
        available_timestamps=None,
    )


def list_layers(session: Session, audience: PublicationAudience) -> list[SpatialLayerOut]:
    rows = list(
        session.scalars(
            select(SpatialLayer)
            .options(joinedload(SpatialLayer.publications), joinedload(SpatialLayer.dataset))
            .order_by(SpatialLayer.sort_order, SpatialLayer.slug)
        ).unique()
    )
    by_slug = {layer.slug: _to_out(session, layer, audience) for layer in rows}
    for defn in LAYERS:
        if defn.slug not in by_slug:
            by_slug[defn.slug] = _fallback_out(defn)
    return sorted(by_slug.values(), key=lambda item: (item.sort_order, item.slug))


def get_layer(session: Session, slug: str, audience: PublicationAudience) -> SpatialLayerOut:
    layer = (
        session.scalars(
            select(SpatialLayer)
            .options(joinedload(SpatialLayer.publications), joinedload(SpatialLayer.dataset))
            .where(SpatialLayer.slug == slug)
        )
        .unique()
        .one_or_none()
    )
    if layer is None:
        defn = LAYERS_BY_SLUG.get(slug)
        if defn is None:
            raise NotFoundError(f"Spatial layer '{slug}' is not defined.")
        return _fallback_out(defn)
    return _to_out(session, layer, audience)


def _government_certified(session: Session, dataset_id: int | None) -> bool:
    if dataset_id is None:
        return False
    events = session.scalars(
        select(GovernanceEvent)
        .where(
            GovernanceEvent.dataset_id == dataset_id,
            GovernanceEvent.milestone == AssuranceMilestone.GOVERNMENT_CERTIFIED,
        )
        .order_by(GovernanceEvent.id.desc())
    ).all()
    return bool(events) and events[0].action is GovernanceAction.GRANT


def get_layer_metadata(
    session: Session, slug: str, audience: PublicationAudience
) -> SpatialLayerMetadataOut:
    base = get_layer(session, slug, audience)
    layer = (
        session.scalars(
            select(SpatialLayer)
            .options(joinedload(SpatialLayer.dataset).joinedload(Dataset.source))
            .where(SpatialLayer.slug == slug)
        )
        .unique()
        .one()
    )
    ds = layer.dataset
    served_open = (
        layer.access_classification is AccessClassification.OPEN and base.availability == "served"
    )
    # Public callers only receive provenance for openly served layers. Restricted or
    # unpublished datasets must not leak checksums, download URLs or internal notes.
    show_operational = audience is PublicationAudience.INTERNAL or served_open
    return SpatialLayerMetadataOut(
        **base.model_dump(),
        source_publisher=ds.source.publisher if ds and show_operational else None,
        source_organization=ds.source_organization if ds and show_operational else None,
        source_url=ds.source_url if ds and show_operational else None,
        license_name=ds.license_name if ds and (show_operational or served_open) else None,
        license_url=ds.license_url if ds and (show_operational or served_open) else None,
        license_status=ds.license_status.value if ds and show_operational else None,
        retrieved_at=(
            ds.accessed_at.isoformat() if ds and ds.accessed_at and show_operational else None
        ),
        publication_date=ds.publication_date if ds and show_operational else None,
        checksum_sha256=ds.checksum_sha256 if ds and show_operational else None,
        crs=ds.crs if ds and show_operational else None,
        processing_version=ds.processing_version if ds and show_operational else None,
        geographic_coverage=ds.geographic_coverage if ds and show_operational else None,
        temporal_start=ds.temporal_coverage_start if ds and show_operational else None,
        temporal_end=ds.temporal_coverage_end if ds and show_operational else None,
        commercial_use=ds.commercial_use.value if ds and show_operational else None,
        redistribution=ds.redistribution.value if ds and show_operational else None,
        quality_status=ds.quality_status.value if ds and show_operational else None,
        government_certified=_government_certified(
            session, ds.id if ds and show_operational else None
        ),
        processing_history=_processing_history(session, layer, show_operational),
        class_histogram=_class_histogram(session, layer, show_operational),
        raster_resolution=ds.spatial_resolution if ds and show_operational else None,
        feature_count=_feature_count(session, layer, show_operational),
        clip_boundary_version=_clip_boundary(session, layer, show_operational),
    )


def _active_artifact(
    session: Session, layer: SpatialLayer, audience: PublicationAudience
) -> SpatialAsset | VectorFeatureSet | None:
    pub = _visible_publication(layer, audience)
    if pub is None:
        return None
    if pub.asset_id is not None:
        return session.get(SpatialAsset, pub.asset_id)
    if pub.feature_set_id is not None:
        return session.get(VectorFeatureSet, pub.feature_set_id)
    return None


def _processing_history(
    session: Session, layer: SpatialLayer, show: bool
) -> dict[str, object] | None:
    if not show:
        return None
    artifact = _active_artifact(session, layer, PublicationAudience.INTERNAL)
    if isinstance(artifact, SpatialAsset):
        return artifact.processing_history
    return None


def _class_histogram(session: Session, layer: SpatialLayer, show: bool) -> dict[str, int] | None:
    if not show:
        return None
    artifact = _active_artifact(session, layer, PublicationAudience.INTERNAL)
    if isinstance(artifact, SpatialAsset):
        return artifact.class_histogram
    return None


def _feature_count(session: Session, layer: SpatialLayer, show: bool) -> int | None:
    if not show:
        return None
    artifact = _active_artifact(session, layer, PublicationAudience.INTERNAL)
    if isinstance(artifact, VectorFeatureSet):
        return artifact.feature_count
    return None


def _clip_boundary(session: Session, layer: SpatialLayer, show: bool) -> str | None:
    if not show:
        return None
    artifact = _active_artifact(session, layer, PublicationAudience.INTERNAL)
    if isinstance(artifact, VectorFeatureSet) and artifact.clip_boundary_version_id:
        bv = session.get(BoundaryVersion, artifact.clip_boundary_version_id)
        return bv.code if bv else None
    return None


def get_layer_legend(
    session: Session, slug: str, audience: PublicationAudience
) -> SpatialLayerLegendOut:
    layer_out = get_layer(session, slug, audience)
    notice = None
    scheme = None
    if slug == "land-cover":
        scheme = "ESA WorldCover v200 official class codes"
        notice = (
            "2021 reference classification. Cropland (40) is not rice. This is not a cadastral map."
        )
    return SpatialLayerLegendOut(
        slug=slug, items=layer_out.legend or [], classification_scheme=scheme, notice=notice
    )


def get_layer_coverage(
    session: Session, slug: str, audience: PublicationAudience
) -> SpatialLayerCoverageOut:
    base = get_layer(session, slug, audience)
    meta = get_layer_metadata(session, slug, audience)
    bbox = None
    crs = meta.crs
    if base.availability == "served":
        layer = session.scalars(select(SpatialLayer).where(SpatialLayer.slug == slug)).one()
        pub = _visible_publication(layer, audience)
        if pub and pub.asset_id:
            ext = session.execute(
                sql_text(
                    "SELECT ST_XMin(bbox), ST_YMin(bbox), ST_XMax(bbox), ST_YMax(bbox) "
                    "FROM spatial_assets WHERE id = :id"
                ),
                {"id": pub.asset_id},
            ).one()
            bbox = [float(ext[0]), float(ext[1]), float(ext[2]), float(ext[3])]
        elif pub and pub.feature_set_id:
            # ST_Extent returns box2d with SRID 0; stamp 3857 before transforming.
            ext = session.execute(
                sql_text(
                    "SELECT ST_XMin(g), ST_YMin(g), ST_XMax(g), ST_YMax(g) FROM ("
                    "SELECT ST_Transform("
                    "ST_SetSRID(ST_Extent(geom_display_3857), 3857), 4326) AS g "
                    "FROM vector_features WHERE feature_set_id = :id"
                    ") extent"
                ),
                {"id": pub.feature_set_id},
            ).one()
            if ext[0] is not None:
                bbox = [float(ext[0]), float(ext[1]), float(ext[2]), float(ext[3])]
    return SpatialLayerCoverageOut(
        slug=slug,
        bbox=bbox,
        crs=crs,
        geographic_coverage=meta.geographic_coverage,
        clip_boundary_version=meta.clip_boundary_version,
    )


def get_layer_provenance(
    session: Session, slug: str, audience: PublicationAudience
) -> SpatialLayerProvenanceOut:
    meta = get_layer_metadata(session, slug, audience)
    layer = session.scalars(select(SpatialLayer).where(SpatialLayer.slug == slug)).one()
    ds = layer.dataset
    return SpatialLayerProvenanceOut(
        slug=slug,
        dataset_slug=meta.dataset_slug,
        source_url=meta.source_url,
        license_name=meta.license_name,
        license_url=meta.license_url,
        attribution=meta.attribution,
        checksum_sha256=meta.checksum_sha256,
        processing_version=meta.processing_version,
        processing_history=meta.processing_history,
        government_certified=meta.government_certified,
        redistribution=meta.redistribution,
        commercial_use=meta.commercial_use,
        intended_use=ds.intended_uses if ds else layer.intended_use,
        prohibited_use=ds.prohibited_uses if ds else None,
        limitations=layer.limitations,
    )
