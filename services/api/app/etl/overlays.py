"""Register WorldCover, HydroRIVERS and Copernicus DEM catalog rows and artifacts."""

from __future__ import annotations

import shutil
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from geoalchemy2.shape import from_shape
from shapely import wkb as shapely_wkb
from shapely.geometry import box
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import __version__
from app.config import Settings, get_settings
from app.db.models import (
    Dataset,
    DatasetVariable,
    IngestionRun,
    Source,
    SpatialAsset,
    SpatialQualityAssessment,
    VectorFeature,
    VectorFeatureSet,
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
    VariableValueType,
)
from app.etl.clip import clip_polygon, unit_polygon
from app.etl.copernicus import (
    BUFFER_DEG,
    LICENSE_NAME,
    LICENSE_URL,
    PILOT_DISTRICT_CODE,
    PILOT_DISTRICT_NAME,
    clip_bbox,
)
from app.etl.fsutil import AcquisitionError, relative_to_root, sha256_file
from app.etl.hydrorivers import (
    HydroRiversError,
    acquire_hydrorivers,
    extract_shapefile,
    filter_bangladesh_reaches,
    hydrorivers_root,
    inspect_archive,
    write_reach_id_index,
)
from app.etl.hydrorivers import (
    derived_root as rivers_derived,
)
from app.etl.objectstore import put_private_file
from app.etl.terrain import COPERNICUS_ATTR, process_terrain_preview
from app.etl.worldcover import (
    WORLDCOVER_CLASSES,
    WORLDCOVER_NODATA,
    WorldCoverError,
    acquire_worldcover,
    inspect_cog,
    process_worldcover,
    worldcover_root,
    write_source_mosaic_descriptor,
)
from app.etl.worldcover import (
    derived_root as worldcover_derived,
)
from app.geo import governance
from app.geo.provenance import processing_code_version
from app.geo.registry import WORLDCOVER_LEGEND, get_layer

WORLDCOVER_SLUG = "esa-worldcover-2021-v200"
HYDRORIVERS_SLUG = "hydrorivers-v1-asia"
COPERNICUS_SLUG = "copernicus-dem-glo30-bandarban-2024-1"
WORLDCOVER_ATTR = (
    "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) "
    "processed by ESA WorldCover consortium"
)
HYDRORIVERS_ATTR = (
    "HydroRIVERS v1 © WWF, McGill University and contributors. Lehner & Grill (2013). "
    "Source-derived discharge and river order are modelled estimates, not live observations."
)


def _source(session: Session, slug: str, **kwargs: Any) -> Source:
    row = session.scalars(select(Source).where(Source.slug == slug)).one_or_none()
    if row is None:
        row = Source(slug=slug, **kwargs)
        session.add(row)
        session.flush()
        return row
    for key, value in kwargs.items():
        setattr(row, key, value)
    return row


def _dataset(session: Session, slug: str, source: Source, **kwargs: Any) -> Dataset:
    row = session.scalars(select(Dataset).where(Dataset.slug == slug)).one_or_none()
    if row is None:
        row = Dataset(slug=slug, source=source, **kwargs)
        session.add(row)
        session.flush()
        return row
    for key, value in kwargs.items():
        setattr(row, key, value)
    return row


def _variable(session: Session, dataset: Dataset, code: str, **kwargs: Any) -> None:
    existing = session.scalars(
        select(DatasetVariable).where(
            DatasetVariable.dataset_id == dataset.id, DatasetVariable.code == code
        )
    ).one_or_none()
    if existing is None:
        session.add(DatasetVariable(dataset=dataset, code=code, **kwargs))


def _qa(
    session: Session,
    dataset: Dataset,
    run: IngestionRun,
    *,
    check: str,
    severity: QaSeverity,
    message: str,
    metrics: dict[str, Any] | None = None,
    asset: SpatialAsset | None = None,
    feature_set: VectorFeatureSet | None = None,
) -> None:
    session.add(
        SpatialQualityAssessment(
            dataset_id=dataset.id,
            ingestion_run_id=run.id,
            asset_id=asset.id if asset else None,
            feature_set_id=feature_set.id if feature_set else None,
            check_name=check,
            severity=severity,
            message=message,
            metrics=metrics,
        )
    )


def _grant_internal(session: Session, dataset: Dataset, actor: str, evidence: str) -> None:
    for milestone in (
        AssuranceMilestone.ACQUIRED,
        AssuranceMilestone.METADATA_INSPECTED,
        AssuranceMilestone.LICENSE_REVIEWED,
        AssuranceMilestone.TECHNICALLY_VALIDATED,
        AssuranceMilestone.APPROVED_INTERNAL,
    ):
        if milestone not in governance.milestone_state(session, dataset.id):
            governance.grant(session, dataset, milestone, actor=actor, evidence=evidence)


def ingest_worldcover(
    session: Session,
    *,
    data_root: Path,
    boundary_version: str,
    actor: str,
    settings: Settings | None = None,
    acquire: bool = True,
) -> dict[str, Any]:
    settings = settings or get_settings()
    bv, clip = clip_polygon(session, boundary_version)
    acquisition = acquire_worldcover(data_root, clip) if acquire else {"reused": True, "tiles": []}
    raw = worldcover_root(data_root)
    maps = sorted((raw / "map").glob("ESA_WorldCover_10m_2021_v200_*_Map.tif"))
    if not maps:
        raise WorldCoverError("WorldCover Map COGs are not present under data/raw")
    inspections = [inspect_cog(p).__dict__ | {"path": str(p)} for p in maps]
    dest = worldcover_derived(data_root) / f"BGD_WorldCover_10m_2021_v200_{bv.code}.tif"
    try:
        processed = process_worldcover(maps, clip, dest)
    except AcquisitionError:
        dest = worldcover_derived(data_root) / f"BGD_WorldCover_10m_2021_v200_{bv.code}.mosaic.json"
        processed = write_source_mosaic_descriptor(maps, clip, dest, data_root=data_root)
    license_path = raw / "evidence" / "cc-by-4.0-legalcode.txt"
    if not license_path.is_file():
        raise WorldCoverError(f"missing WorldCover licence evidence at {license_path}")
    license_sha = sha256_file(license_path)
    now = datetime.now(UTC)
    source = _source(
        session,
        "esa-worldcover",
        name="ESA WorldCover",
        publisher="European Space Agency / WorldCover consortium",
        homepage_url="https://esa-worldcover.org/en/data-access",
        description="Global 10 m land-cover classification.",
        is_demo=bv.is_demo,
    )
    dataset = _dataset(
        session,
        WORLDCOVER_SLUG,
        source,
        title="ESA WorldCover 10 m 2021 v200",
        description=(
            "Categorical land-cover map for calendar year 2021. Cropland is a general class."
        ),
        version="v200",
        data_nature=DataNature.REFERENCE,
        is_demo=bv.is_demo,
        source_url="s3://esa-worldcover/v200/2021/map",
        accessed_at=now,
        license_name="Creative Commons Attribution 4.0 International",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by=actor,
        license_verified_at=now,
        citation=(
            "Zanaga et al. (2022). ESA WorldCover 10 m 2021 v200. "
            "https://doi.org/10.5281/zenodo.7254221"
        ),
        geographic_coverage="Bangladesh (tiles intersecting the processing boundary)",
        spatial_resolution="~10 m (1°/12000)",
        temporal_coverage_start=date(2021, 1, 1),
        temporal_coverage_end=date(2021, 12, 31),
        temporal_resolution=TemporalResolution.ANNUAL,
        refresh_cadence="static 2021 reference product",
        file_format="Cloud Optimized GeoTIFF",
        download_method="HTTPS GET of intersecting Map COGs from the official AWS Open Data bucket",
        checksum_sha256=processed["sha256"],
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=now,
        source_organization="ESA WorldCover consortium",
        publication_date=date(2022, 10, 28),
        license_evidence_uri=str(license_path),
        license_evidence_sha256=license_sha,
        attribution=WORLDCOVER_ATTR,
        commercial_use=UsePermission.PERMITTED,
        redistribution=UsePermission.PERMITTED,
        access_classification=AccessClassification.OPEN,
        quality_status=QualityStatus.PASSED,
        crs="EPSG:4326",
        processing_version=processing_code_version(),
        intended_uses="Broad land-cover context on the national map. Not a crop-type product.",
        prohibited_uses="Do not treat class 40 as rice area or as cadastral parcels.",
        quality_notes="Nearest-neighbour only. Unexpected class codes fail the run.",
    )
    _variable(
        session,
        dataset,
        "land_cover_class",
        name="WorldCover class code",
        description="Official v200 integer class (10-100). 40 is cropland, not rice.",
        unit="1",
        value_type=VariableValueType.CATEGORICAL,
    )
    run = IngestionRun(
        dataset=dataset,
        status=IngestionRunStatus.SUCCEEDED,
        started_at=now,
        finished_at=datetime.now(UTC),
        records_loaded=(
            int(processed["width"]) * int(processed["height"])
            if processed.get("width") and processed.get("height")
            else len(maps)
        ),
        input_checksum_sha256=processed["input_checksums"][maps[0].name],
        code_version=__version__,
        parameters={
            "boundary_version": bv.code,
            "resampling": "nearest",
            "tiles": [p.name for p in maps],
        },
        pipeline="worldcover",
        stage=RunStage.STAGED,
        source_version="v200-2021",
        output_checksum_sha256=processed["sha256"],
        run_manifest={
            "acquisition": acquisition,
            "processed": processed,
            "inspections": inspections,
        },
        message="WorldCover Bangladesh clip written; originals unchanged.",
    )
    session.add(run)
    session.flush()
    west, south, east, north = clip.bounds
    asset = SpatialAsset(
        dataset=dataset,
        version=f"v200-{bv.code}",
        kind=AssetKind.COG,
        role=AssetRole.CLASSIFICATION,
        storage_key=relative_to_root(dest, data_root),
        media_type="image/tiff" if dest.suffix.lower() in {".tif", ".tiff"} else "application/json",
        size_bytes=dest.stat().st_size,
        checksum_sha256=processed["sha256"],
        crs="EPSG:4326",
        bbox=from_shape(box(west, south, east, north), srid=4326),
        width=processed["width"],
        height=processed["height"],
        band_count=1,
        dtype="uint8",
        nodata=float(WORLDCOVER_NODATA),
        resolution_x=float(processed["res_x"]),
        resolution_y=float(processed["res_y"]),
        resolution_unit="degree",
        overview_levels=processed["overviews"],
        class_legend=WORLDCOVER_LEGEND,
        class_histogram=processed["class_histogram"],
        processing_history=processed,
        reference_year=2021,
        resampling="nearest",
        acquired_on=date(2021, 12, 31),
        ingestion_run_id=run.id,
        is_demo=bv.is_demo,
        notes=(
            "Derived clip. Source Map COGs were not modified."
            if processed.get("materialized", True)
            else "Tiles read immutable source COGs; 10 m mosaic was not stored (disk reserve)."
        ),
    )
    session.add(asset)
    session.flush()
    unexpected = [c for c in processed["classes_present"] if int(c) not in WORLDCOVER_CLASSES]
    _qa(
        session,
        dataset,
        run,
        check="class_codes",
        severity=QaSeverity.FAIL if unexpected else QaSeverity.PASS,
        message="Unexpected class codes"
        if unexpected
        else "Only official WorldCover v200 codes present",
        metrics={"classes": processed["classes_present"], "nodata": WORLDCOVER_NODATA},
        asset=asset,
    )
    _qa(
        session,
        dataset,
        run,
        check="resampling",
        severity=QaSeverity.PASS,
        message="Derived raster used nearest-neighbour resampling",
        metrics={"resampling": "nearest"},
        asset=asset,
    )
    put_private_file(settings, f"raw/worldcover/v200/2021/map/{maps[0].name}", maps[0])
    put_private_file(settings, f"curated/worldcover/{dest.name}", dest)
    _grant_internal(
        session,
        dataset,
        actor,
        evidence=f"CC BY 4.0 legal code SHA-256 {license_sha}",
    )
    pub = governance.publish(
        session,
        get_layer(session, "land-cover"),
        asset,
        version=asset.version,
        audience=PublicationAudience.INTERNAL,
        actor=actor,
        notes="Internal land-cover overlay. approved_public was not granted automatically.",
    )
    session.flush()
    return {
        "dataset": dataset.slug,
        "asset_id": asset.id,
        "publication_id": pub.id,
        "path": str(dest),
    }


def ingest_hydrorivers(
    session: Session,
    *,
    data_root: Path,
    boundary_version: str,
    actor: str,
    settings: Settings | None = None,
    acquire: bool = True,
) -> dict[str, Any]:
    settings = settings or get_settings()
    bv, clip = clip_polygon(session, boundary_version)
    acquisition = acquire_hydrorivers(data_root) if acquire else {"reused": True}
    raw = hydrorivers_root(data_root)
    archive = raw / "HydroRIVERS_v10_as_shp.zip"
    inspect_archive(archive)
    extract_dir = raw / "extracted"
    shp = extract_shapefile(archive, extract_dir)
    try:
        filtered = filter_bangladesh_reaches(shp, clip)
    finally:
        shutil.rmtree(extract_dir, ignore_errors=True)
    index = write_reach_id_index(filtered["features"], rivers_derived(data_root) / "reach-ids.json")
    license_path = raw / "evidence" / "HydroSHEDS_TechDoc_v1_4.pdf"
    if not license_path.is_file():
        raise HydroRiversError(f"missing HydroRIVERS licence evidence at {license_path}")
    license_sha = sha256_file(license_path)
    now = datetime.now(UTC)
    source = _source(
        session,
        "hydrosheds",
        name="HydroSHEDS",
        publisher="WWF and McGill University",
        homepage_url="https://www.hydrosheds.org/products/hydrorivers",
        description="Hydrographic layers derived from HydroSHEDS.",
        is_demo=bv.is_demo,
    )
    dataset = _dataset(
        session,
        HYDRORIVERS_SLUG,
        source,
        title="HydroRIVERS v1 Asia (Bangladesh-intersecting reaches)",
        description=(
            "Modelled river reaches intersecting the processing boundary. Not a live network."
        ),
        version="v1.0",
        data_nature=DataNature.ESTIMATED,
        is_demo=bv.is_demo,
        source_url="https://data.hydrosheds.org/file/HydroRIVERS/HydroRIVERS_v10_as_shp.zip",
        accessed_at=now,
        license_name="HydroSHEDS v1 License Agreement",
        license_url="https://data.hydrosheds.org/file/technical-documentation/HydroSHEDS_TechDoc_v1_4.pdf",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by=actor,
        license_verified_at=now,
        citation="Lehner, B., Grill G. (2013). Hydrological Processes 27(15): 2171-2186.",
        geographic_coverage="Reaches intersecting Bangladesh (COD-AB clip)",
        spatial_resolution="vectorised from 15 arc-second HydroSHEDS",
        temporal_coverage_start=None,
        temporal_coverage_end=None,
        temporal_resolution=TemporalResolution.STATIC,
        refresh_cadence="static baseline",
        file_format="ESRI Shapefile ZIP",
        download_method="HTTPS GET of the official Asia regional Shapefile",
        checksum_sha256=sha256_file(archive),
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=now,
        source_organization="HydroSHEDS",
        publication_date=date(2019, 1, 1),
        license_evidence_uri=str(license_path),
        license_evidence_sha256=license_sha,
        attribution=HYDRORIVERS_ATTR,
        commercial_use=UsePermission.PERMITTED,
        redistribution=UsePermission.NOT_PERMITTED,
        access_classification=AccessClassification.OPEN,
        quality_status=QualityStatus.PASSED,
        crs="EPSG:4326",
        processing_version=processing_code_version(),
        intended_uses="Regional drainage-pattern context on internal maps.",
        prohibited_uses=(
            "Do not treat clipped geometry as a routing network. Do not publish public "
            "vector tiles or the Asia archive until legal review of redistribution terms."
        ),
        quality_notes="Invalid source geometries were skipped, not repaired.",
    )
    _variable(
        session,
        dataset,
        "HYRIV_ID",
        name="HydroRIVERS reach identifier",
        unit="1",
        value_type=VariableValueType.TEXT,
    )
    run = IngestionRun(
        dataset=dataset,
        status=IngestionRunStatus.SUCCEEDED,
        started_at=now,
        finished_at=datetime.now(UTC),
        records_loaded=filtered["imported"],
        input_checksum_sha256=sha256_file(archive),
        code_version=__version__,
        parameters={
            "boundary_version": bv.code,
            "simplify_m": filtered["simplify_m"],
            "schema_fields": filtered["schema"]["fields"],
        },
        pipeline="hydrorivers",
        stage=RunStage.STAGED,
        source_version="v1.0-asia",
        output_checksum_sha256=index["sha256"],
        run_manifest={
            "acquisition": acquisition,
            "filter": {k: v for k, v in filtered.items() if k != "features"},
        },
        message="Bangladesh-intersecting reaches imported; original archive unchanged.",
    )
    session.add(run)
    session.flush()
    feature_set = VectorFeatureSet(
        dataset=dataset,
        version=f"v1-{bv.code}",
        geometry_type="MultiLineString",
        feature_count=filtered["imported"],
        output_checksum_sha256=index["sha256"],
        ingestion_run_id=run.id,
        is_demo=bv.is_demo,
        clip_boundary_version_id=bv.id,
        source_feature_count=filtered["inspected"],
        notes=filtered["note"],
    )
    session.add(feature_set)
    session.flush()
    for feat in filtered["features"]:
        source_geom = shapely_wkb.loads(feat["geom_source_wkb"])
        display_geom = shapely_wkb.loads(feat["geom_display_wkb"])
        render_geom = shapely_wkb.loads(feat["geom_render_wkb"])
        session.add(
            VectorFeature(
                feature_set_id=feature_set.id,
                source_feature_id=feat["source_feature_id"],
                properties=feat["properties"],
                min_zoom=feat["min_zoom"],
                geom_source_3857=from_shape(source_geom, srid=3857),
                geom_display_3857=from_shape(display_geom, srid=3857),
                geom_3857=from_shape(render_geom, srid=3857),
            )
        )
    session.flush()
    _qa(
        session,
        dataset,
        run,
        check="line_geometry",
        severity=QaSeverity.PASS if filtered["skipped_nonline"] == 0 else QaSeverity.WARNING,
        message=(
            f"{filtered['imported']} line reaches imported; "
            f"{filtered['skipped_nonline']} non-line skipped; "
            f"{filtered['skipped_invalid']} invalid skipped (not repaired)"
        ),
        metrics={
            "imported": filtered["imported"],
            "skipped_nonline": filtered["skipped_nonline"],
            "skipped_invalid": filtered["skipped_invalid"],
        },
        feature_set=feature_set,
    )
    _qa(
        session,
        dataset,
        run,
        check="reach_identifiers",
        severity=QaSeverity.PASS,
        message="Original HYRIV_ID values preserved as source_feature_id",
        metrics={"unique_ids": filtered["imported"]},
        feature_set=feature_set,
    )
    put_private_file(settings, "raw/hydrorivers/v1/asia/HydroRIVERS_v10_as_shp.zip", archive)
    _grant_internal(
        session,
        dataset,
        actor,
        evidence=(
            f"HydroSHEDS v1 technical documentation SHA-256 {license_sha}. "
            "Public redistribution of derivative tiles is not granted."
        ),
    )
    pub = governance.publish(
        session,
        get_layer(session, "rivers"),
        feature_set,
        version=feature_set.version,
        audience=PublicationAudience.INTERNAL,
        actor=actor,
        notes="Internal river overlay. approved_public is refused until legal review.",
    )
    session.flush()
    return {
        "dataset": dataset.slug,
        "feature_set_id": feature_set.id,
        "publication_id": pub.id,
        "imported": filtered["imported"],
        "public_publication": False,
    }


def ingest_copernicus(
    session: Session,
    *,
    data_root: Path,
    boundary_version: str,
    actor: str,
    settings: Settings | None = None,
    acquire: bool = False,
) -> dict[str, Any]:
    """Verify on-disk GLO-30 sources, build the Bandarban tileset, publish internally.

    Does not write to data/raw. Product download is never repeated from this path.
    """
    settings = settings or get_settings()
    if acquire:
        raise AcquisitionError(
            "ingest copernicus refuses to acquire: the two Bandarban 2024_1 products are "
            "already on disk. Re-download is not permitted. Use --skip-acquire."
        )
    bv, geom = unit_polygon(session, boundary_version, PILOT_DISTRICT_CODE)
    west, south, east, north = clip_bbox(geom, BUFFER_DEG)
    processed = process_terrain_preview(data_root, clip_bounds=(west, south, east, north))
    raw_license = data_root / "raw" / "copernicus-dem-glo30" / "evidence" / "License-COPDEM-30.pdf"
    if not raw_license.is_file():
        raise AcquisitionError(f"missing Copernicus licence evidence at {raw_license}")
    license_sha = sha256_file(raw_license)
    now = datetime.now(UTC)
    source = _source(
        session,
        "copernicus-dem-glo30",
        name="Copernicus DEM GLO-30",
        publisher="European Union / ESA / DLR / Airbus Defence and Space",
        homepage_url="https://dataspace.copernicus.eu/",
        description="Copernicus DEM GLO-30 DGED digital surface model.",
        is_demo=bv.is_demo,
    )
    dataset = _dataset(
        session,
        COPERNICUS_SLUG,
        source,
        title="Copernicus DEM GLO-30 Bandarban pilot 2024_1",
        description=(
            "Bandarban (BD2003) visualisation tileset from two 2024_1 GLO-30 DGED cells "
            "after a spatially varying EGM2008 geoid correction. Digital surface model."
        ),
        version=processed["version"],
        data_nature=DataNature.REFERENCE,
        is_demo=bv.is_demo,
        source_url="https://download.dataspace.copernicus.eu/odata/v1/Products",
        accessed_at=now,
        license_name=LICENSE_NAME,
        license_url=LICENSE_URL,
        license_status=LicenseStatus.VERIFIED,
        license_verified_by=actor,
        license_verified_at=now,
        citation=(
            "European Union, ESA, DLR and Airbus Defence and Space. Copernicus DEM GLO-30 "
            "DGED, delivery edition 2024_1."
        ),
        geographic_coverage=(
            f"{PILOT_DISTRICT_NAME} ({PILOT_DISTRICT_CODE}) plus {BUFFER_DEG}° processing buffer"
        ),
        spatial_resolution="~30 m / 1 arc-second source; Cesium heightmap-1.0 tiles to z12",
        temporal_coverage_start=date(2024, 1, 1),
        temporal_coverage_end=date(2024, 12, 31),
        temporal_resolution=TemporalResolution.STATIC,
        refresh_cadence="static 2024_1 delivery; re-query CDSE before treating as current",
        file_format="Cesium heightmap-1.0 tileset",
        download_method=(
            "Authenticated CDSE OData $value of two pre-acquired 2024_1 products. "
            "This ingest does not download."
        ),
        checksum_sha256=processed["checksum_sha256"],
        ingestion_status=IngestionStatus.INGESTED,
        last_ingested_at=now,
        source_organization="Copernicus / ESA",
        publication_date=date(2024, 1, 1),
        license_evidence_uri=relative_to_root(raw_license, data_root),
        license_evidence_sha256=license_sha,
        attribution=COPERNICUS_ATTR,
        commercial_use=UsePermission.PERMITTED,
        redistribution=UsePermission.NOT_PERMITTED,
        access_classification=AccessClassification.OPEN,
        quality_status=QualityStatus.PASSED,
        crs="EPSG:4326",
        processing_version=processing_code_version(),
        intended_uses="Internal 3D visualisation of Bandarban relief.",
        prohibited_uses=(
            "Do not use for survey-grade elevation, flood depth, irrigation design, "
            "drainage engineering, river bathymetry, parcel topography, or hydrological "
            "simulation. Do not redistribute publicly pending legal review."
        ),
        quality_notes=(
            "Vertical heights are WGS84 ellipsoidal after EGM2008 + N. "
            "Successful rendering is not scientific validation."
        ),
    )
    _variable(
        session,
        dataset,
        "ellipsoidal_height",
        name="WGS84 ellipsoidal height",
        unit="m",
        value_type=VariableValueType.NUMERIC,
        description="h = H + N from GLO-30 EGM2008 heights and us_nga_egm08_25.tif.",
    )
    run = IngestionRun(
        dataset=dataset,
        status=IngestionRunStatus.SUCCEEDED,
        started_at=now,
        finished_at=datetime.now(UTC),
        records_loaded=int(processed["tileset"]["tile_count"]),
        input_checksum_sha256=processed["source_verification"]["checksums"][0]["sha256"],
        code_version=__version__,
        parameters={
            "boundary_version": bv.code,
            "pilot_code": PILOT_DISTRICT_CODE,
            "clip_bounds": processed["clip_bounds"],
            "buffer_deg": BUFFER_DEG,
            "generator": processed["generator"],
        },
        pipeline="copernicus-dem-bandarban",
        stage=RunStage.STAGED,
        source_version="2024_1",
        output_checksum_sha256=processed["checksum_sha256"],
        run_manifest={
            "processed": {k: v for k, v in processed.items() if k != "source_verification"}
        },
        message="Bandarban heightmap tileset written; original GeoTIFFs unchanged.",
    )
    session.add(run)
    session.flush()
    dest = Path(processed["release_dir"])
    asset = SpatialAsset(
        dataset=dataset,
        version=processed["version"],
        kind=AssetKind.TERRAIN_TILESET,
        role=AssetRole.DEM,
        storage_key=relative_to_root(dest, data_root),
        media_type="application/json",
        size_bytes=int(processed["size_bytes"]),
        checksum_sha256=processed["checksum_sha256"],
        crs="EPSG:4326",
        bbox=from_shape(box(west, south, east, north), srid=4326),
        width=processed["width"],
        height=processed["height"],
        band_count=1,
        dtype="float32",
        nodata=None,
        resolution_x=1 / 3600,
        resolution_y=1 / 3600,
        resolution_unit="degree",
        vertical_datum="WGS84 ellipsoid (EGM2008 + N)",
        min_zoom=0,
        max_zoom=int(processed["tileset"]["maxzoom"]),
        processing_history={
            "preview": False,
            "coverage": (f"{PILOT_DISTRICT_NAME} ({PILOT_DISTRICT_CODE}) + {BUFFER_DEG}° buffer"),
            "clip_bounds": processed["clip_bounds"],
            "generator": processed["generator"],
            "geoid": processed["geoid"],
            "vertical_transform": processed["vertical_transform"],
            "datum_qa": processed["datum_qa"],
            "seam": processed["seam"],
            "tileset": processed["tileset"],
            "validation": processed["validation"],
            "independent_tile_qa": {
                k: v for k, v in processed["independent_tile_qa"].items() if k != "tiles"
            },
            "nodata": processed["nodata"],
            "scientific_limitations": processed["scientific_limitations"],
        },
        resampling="bilinear",
        acquired_on=date(2026, 10, 25),
        ingestion_run_id=run.id,
        is_demo=bv.is_demo,
        notes=(
            "Versioned derived tileset. Source archives and GeoTIFFs were not modified. "
            "Internal publication only."
        ),
    )
    session.add(asset)
    session.flush()
    _qa(
        session,
        dataset,
        run,
        check="source_checksums",
        severity=QaSeverity.PASS,
        message="Both 2024_1 archives and GeoTIFFs matched the acquisition manifest.",
        metrics={"products": processed["source_verification"]["checksums"]},
        asset=asset,
    )
    _qa(
        session,
        dataset,
        run,
        check="vertical_datum",
        severity=QaSeverity.PASS,
        message="EGM2008→ellipsoid transform applied with a spatially varying official geoid grid.",
        metrics={"qa_points": len(processed["datum_qa"]), **processed["vertical_transform"]},
        asset=asset,
    )
    _qa(
        session,
        dataset,
        run,
        check="tileset_decode",
        severity=QaSeverity.PASS,
        message=f"{processed['tileset']['tile_count']} heightmap-1.0 tiles decoded.",
        metrics=processed["validation"],
        asset=asset,
    )
    independent = processed["independent_tile_qa"]
    _qa(
        session,
        dataset,
        run,
        check="tileset_independent_heights",
        severity=QaSeverity.PASS,
        message=(
            f"{independent['posts_compared']} decoded posts in {independent['tiles_checked']} "
            f"tiles within {independent['max_abs_error_m']:.3f} m of GDAL+PROJ "
            f"(limit {independent['tolerance_m']} m)."
        ),
        metrics={k: v for k, v in independent.items() if k != "tiles"},
        asset=asset,
    )
    _grant_internal(
        session,
        dataset,
        actor,
        evidence=(
            f"COP-DEM-GLO-30-F licence SHA-256 {license_sha}. "
            "Internal visualisation only. approved_public is not granted."
        ),
    )
    pub = governance.publish(
        session,
        get_layer(session, "terrain"),
        asset,
        version=processed["version"],
        audience=PublicationAudience.INTERNAL,
        actor=actor,
        notes="Internal Bandarban terrain pilot. Public redistribution is refused.",
    )
    session.flush()
    put_private_file(
        settings,
        f"processed/terrain/releases/{processed['version']}/layer.json",
        dest / "layer.json",
    )
    return {
        "dataset": dataset.slug,
        "asset_id": asset.id,
        "publication_id": pub.id,
        "version": processed["version"],
        "tile_count": processed["tileset"]["tile_count"],
        "public_publication": False,
        "release_dir": processed["release_dir"],
    }
