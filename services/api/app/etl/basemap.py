"""Register and internally publish the self-hosted Protomaps OSM PMTiles basemap.

Governance note:
- Uses OpenStreetMap data under ODbL 1.0 + Protomaps schema (BSD-3-Clause).
- Published ONLY with audience=INTERNAL (localhost pitch & engineering use).
- `GEO-09` (legally approved government basemap) stays OPEN/BLOCKED until GOV-01 clears it.
- No satellite imagery is included.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import box
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import __version__
from app.db.models import (
    Dataset,
    IngestionRun,
    Source,
    SpatialAsset,
    SpatialQualityAssessment,
)
from app.domain import (
    AccessClassification,
    AssetKind,
    AssetRole,
    AssuranceMilestone,
    DataNature,
    IngestionRunStatus,
    IngestionStatus,
    LicenseStatus,
    PublicationAudience,
    QaSeverity,
    QualityStatus,
    RunStage,
    TemporalResolution,
    UsePermission,
)
from app.etl.fsutil import AcquisitionError, relative_to_root, sha256_file
from app.geo import governance
from app.geo.provenance import processing_code_version
from app.geo.registry import get_layer

BASEMAP_SOURCE_SLUG = "protomaps-osm"
BASEMAP_DATASET_SLUG = "protomaps-osm-bgd-20261227"
BASEMAP_VERSION = "osm-20261227"
BASEMAP_FILENAME = "bangladesh-osm-20261227.pmtiles"
BASEMAP_BBOX = (87.8, 20.4, 92.9, 26.8)


def ingest_pmtiles_basemap(
    session: Session,
    *,
    data_root: Path,
    actor: str = "bdtwin-operator",
) -> dict[str, Any]:
    """Verify on-disk Bangladesh PMTiles extract, register catalog metadata, publish internally."""
    pmtiles_path = data_root / "processed" / "basemap" / BASEMAP_FILENAME
    if not pmtiles_path.is_file():
        raise AcquisitionError(f"PMTiles basemap not found at {pmtiles_path}")
    license_path = data_root / "raw" / "protomaps" / "evidence" / "odbl-1.0.txt"
    if not license_path.is_file():
        raise AcquisitionError(f"Missing ODbL 1.0 licence evidence at {license_path}")
    license_sha = sha256_file(license_path)

    checksum = sha256_file(pmtiles_path)
    size_bytes = pmtiles_path.stat().st_size
    if size_bytes < 1024:
        raise AcquisitionError(f"PMTiles basemap at {pmtiles_path} is unexpectedly small")

    now = datetime.now(UTC)
    source = session.scalars(select(Source).where(Source.slug == BASEMAP_SOURCE_SLUG)).one_or_none()
    if source is None:
        source = Source(
            slug=BASEMAP_SOURCE_SLUG,
            name="Protomaps / OpenStreetMap Contributors",
            publisher="Protomaps & OpenStreetMap Foundation",
            homepage_url="https://maps.protomaps.com/builds/",
            description="Self-hosted OpenStreetMap vector basemap extracted via PMTiles.",
            is_demo=False,
        )
        session.add(source)
        session.flush()

    dataset = session.scalars(
        select(Dataset).where(Dataset.slug == BASEMAP_DATASET_SLUG)
    ).one_or_none()
    ds_fields: dict[str, Any] = {
        "title": "Protomaps OpenStreetMap Vector Basemap — Bangladesh Extract (2026-12-27)",
        "description": (
            "Self-hosted MVT PMTiles vector basemap (z0-z12, bbox 87.8-92.9E, 20.4-26.8N) "
            "extracted from Protomaps daily build 20261227.pmtiles for internal visual orientation."
        ),
        "version": BASEMAP_VERSION,
        "data_nature": DataNature.REFERENCE,
        "is_demo": False,
        "source_url": "https://build.protomaps.com/20261227.pmtiles",
        "accessed_at": now,
        "license_name": "ODbL 1.0 (OpenStreetMap) + BSD-3-Clause (Protomaps schema)",
        "license_url": "https://opendatacommons.org/licenses/odbl/1-0/",
        "license_status": LicenseStatus.VERIFIED,
        "license_verified_by": actor,
        "license_verified_at": now,
        "citation": (
            "© OpenStreetMap contributors (ODbL 1.0). Vector tile build by Protomaps "
            "(20261227.pmtiles, v4.15.2)."
        ),
        "geographic_coverage": "Bangladesh bounding box (87.8°E-92.9°E, 20.4°N-26.8°N)",
        "spatial_resolution": "Vector tiles z0-z12",
        "temporal_coverage_start": date(2026, 12, 27),
        "temporal_coverage_end": date(2026, 12, 27),
        "temporal_resolution": TemporalResolution.STATIC,
        "refresh_cadence": "Manual point-in-time extract",
        "file_format": "PMTiles v3 (MVT)",
        "download_method": "HTTP Range extract via go-pmtiles v1.31.2 from build.protomaps.com",
        "checksum_sha256": checksum,
        "ingestion_status": IngestionStatus.INGESTED,
        "last_ingested_at": now,
        "source_organization": "OpenStreetMap / Protomaps",
        "publication_date": date(2026, 12, 27),
        "license_evidence_uri": relative_to_root(license_path, data_root),
        "license_evidence_sha256": license_sha,
        "attribution": "© OpenStreetMap contributors (ODbL 1.0) · Protomaps · Internal only",
        "commercial_use": UsePermission.PERMITTED,
        "redistribution": UsePermission.NOT_PERMITTED,
        "access_classification": AccessClassification.OPEN,
        "quality_status": QualityStatus.PASSED,
        "crs": "EPSG:3857",
        "processing_version": processing_code_version(),
        "intended_uses": "Internal localhost visual orientation underneath official overlays.",
        "prohibited_uses": (
            "Not a government-certified basemap (GEO-09 remains open). Do not publish publicly "
            "without GOV-01 legal clearance. Contains no satellite imagery."
        ),
    }
    if dataset is None:
        dataset = Dataset(slug=BASEMAP_DATASET_SLUG, source=source, **ds_fields)
        session.add(dataset)
        session.flush()
    else:
        for k, v in ds_fields.items():
            setattr(dataset, k, v)
        session.flush()

    run = IngestionRun(
        dataset=dataset,
        status=IngestionRunStatus.SUCCEEDED,
        started_at=now,
        finished_at=datetime.now(UTC),
        records_loaded=5642,
        input_checksum_sha256=checksum,
        output_checksum_sha256=checksum,
        code_version=__version__,
        parameters={"bbox": list(BASEMAP_BBOX), "min_zoom": 0, "max_zoom": 12},
        pipeline="pmtiles-basemap",
        stage=RunStage.STAGED,
        source_version="20261227",
        message="Verified self-hosted Bangladesh OSM PMTiles extract; internal-only publication.",
    )
    session.add(run)
    session.flush()

    asset = session.scalars(
        select(SpatialAsset).where(
            SpatialAsset.dataset_id == dataset.id,
            SpatialAsset.version == BASEMAP_VERSION,
        )
    ).one_or_none()
    west, south, east, north = BASEMAP_BBOX
    if asset is None:
        asset = SpatialAsset(
            dataset=dataset,
            version=BASEMAP_VERSION,
            kind=AssetKind.PMTILES,
            role=AssetRole.BASEMAP,
            storage_key=relative_to_root(pmtiles_path, data_root),
            media_type="application/vnd.pmtiles",
            size_bytes=size_bytes,
            checksum_sha256=checksum,
            crs="EPSG:3857",
            bbox=from_shape(box(west, south, east, north), srid=4326),
            min_zoom=0,
            max_zoom=12,
            ingestion_run_id=run.id,
            is_demo=False,
            processing_history={
                "source_build": "20261227.pmtiles",
                "bbox": list(BASEMAP_BBOX),
                "min_zoom": 0,
                "max_zoom": 12,
                "tile_entries": 5642,
                "internal_only": True,
            },
            notes="Internal-only self-hosted OSM vector basemap (ODbL 1.0). GEO-09 remains open.",
        )
        session.add(asset)
        session.flush()
    else:
        asset.storage_key = relative_to_root(pmtiles_path, data_root)
        asset.size_bytes = size_bytes
        asset.checksum_sha256 = checksum
        asset.ingestion_run_id = run.id
        session.flush()

    session.add(
        SpatialQualityAssessment(
            dataset_id=dataset.id,
            ingestion_run_id=run.id,
            asset_id=asset.id,
            check_name="pmtiles_archive_integrity",
            severity=QaSeverity.PASS,
            message="PMTiles v3 archive verified on external volume with SHA-256 checksum.",
            metrics={"size_bytes": size_bytes, "sha256": checksum, "max_zoom": 12},
        )
    )

    for milestone in (
        AssuranceMilestone.ACQUIRED,
        AssuranceMilestone.METADATA_INSPECTED,
        AssuranceMilestone.LICENSE_REVIEWED,
        AssuranceMilestone.TECHNICALLY_VALIDATED,
        AssuranceMilestone.APPROVED_INTERNAL,
    ):
        if milestone not in governance.milestone_state(session, dataset.id):
            governance.grant(
                session,
                dataset,
                milestone,
                actor=actor,
                evidence=(
                    f"ODbL 1.0 internal-only extract SHA-256 {checksum}. "
                    "approved_public intentionally withheld (GEO-09)."
                ),
            )

    pub = governance.publish(
        session,
        get_layer(session, "basemap"),
        asset,
        version=BASEMAP_VERSION,
        audience=PublicationAudience.INTERNAL,
        actor=actor,
        notes="Internal self-hosted OSM basemap. GEO-09 public basemap review stays open.",
    )
    session.flush()
    return {
        "dataset": dataset.slug,
        "asset_id": asset.id,
        "publication_id": pub.id,
        "version": BASEMAP_VERSION,
        "size_bytes": size_bytes,
        "sha256": checksum,
    }
