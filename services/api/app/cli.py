"""Operator CLI.

bdtwin import-boundaries <manifest>   stage a boundary release (data steward); never publishes
bdtwin seed-demo                      load and publish the synthetic DEMO grid (development only)
bdtwin export-openapi <path>          write the OpenAPI schema (no database needed)
bdtwin geo status <dataset>           assurance milestones, QA results and publications
bdtwin geo grant|revoke <dataset> <milestone> --actor NAME [--evidence TEXT]
bdtwin geo publish <layer> --boundary-version CODE --audience internal|public --actor NAME
bdtwin geo withdraw <layer> --actor NAME
bdtwin geo rollback <layer> <publication-id> --actor NAME
bdtwin geo sync-layers                create/update the built-in layer registry
bdtwin ingest unit-profiles --actor NAME [--codes CODE ...]   landscape metrics per unit
bdtwin ensure-db-roles                create/update least-privilege login roles (SEC-06)
bdtwin terrain preflight              Stage 2D-D resource / credential gate (no download)
bdtwin terrain credentials            report whether CDSE credentials are configured
bdtwin terrain write-national-catalogue  write national DEM inventory (metadata only)
bdtwin terrain show-config            print prepared Bandarban or N20_E092 job config
bdtwin terrain acquire --cell GRID    download exactly one catalogue DEM cell
bdtwin terrain verify --cell GRID     verify one on-disk DEM archive against the catalogue
bdtwin terrain process --cell GRID    experimental one-cell processing (no auto-publish)
"""

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import (
    BoundaryVersion,
    Dataset,
    LayerPublication,
    SpatialAsset,
    SpatialQualityAssessment,
    VectorFeatureSet,
)
from app.db.roles import ensure_login_roles
from app.db.session import get_engine, get_ingest_sessionmaker, get_sessionmaker
from app.domain import AssuranceMilestone, PublicationAudience
from app.etl.basemap import ingest_pmtiles_basemap
from app.etl.boundaries import BoundaryImportError, import_boundaries
from app.etl.clip import clip_polygon, unit_polygon
from app.etl.copernicus import PILOT_DISTRICT_CODE, acquire_copernicus
from app.etl.crops_climate import ingest_crops_and_climate
from app.etl.economics import ingest_economics
from app.etl.food_balance import ingest_food_balance
from app.etl.forecasts import ingest_forecasts_artifact
from app.etl.fsutil import AcquisitionError
from app.etl.geocode_bn import ingest_bangla_names_and_aliases
from app.etl.hydrorivers import acquire_hydrorivers
from app.etl.manifest import BoundaryManifest
from app.etl.national_catalogue import write_national_catalogue
from app.etl.overlays import ingest_copernicus, ingest_hydrorivers, ingest_worldcover
from app.etl.terrain_acquire import acquire_one_cell
from app.etl.terrain_config import (
    TerrainJobConfig,
    bandarban_job_config,
    n20_e092_trial_config,
    trial_config_for_cell,
)
from app.etl.terrain_national import (
    acquire_national_batch,
    build_national_job_config,
    national_terrain_coverage,
)
from app.etl.terrain_preflight import credential_status, run_preflight
from app.etl.terrain_process_cli import process_one_cell
from app.etl.terrain_verify import verify_cell_archive, write_verification_report
from app.etl.unit_profiles import ingest_unit_profiles
from app.etl.volume import verify_data_root
from app.etl.water_environment import ingest_water_and_environment
from app.etl.worldcover import acquire_worldcover
from app.etl.zonal import ZonalError
from app.geo import governance
from app.geo.demo import load_demo
from app.geo.registry import get_layer, sync_layers
from app.logging_config import configure_logging
from app.main import create_app
from app.services import drift as drift_service
from app.services import freshness as freshness_service
from app.services import object_storage as storage_service
from app.worker.scenarios import run_worker_loop

# The schema does not depend on configuration; any syntactically valid URL is enough.
_SCHEMA_ONLY_DB_URL = "postgresql+psycopg://schema:schema@localhost:5432/schema"
DEFAULT_RUN_MANIFEST_DIR = Path("/data/processed/runs")


def _run_import(manifest_path: Path, allow_unverified_default: bool, run_dir: Path | None) -> int:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    try:
        manifest = BoundaryManifest.load(manifest_path)
    except (OSError, ValidationError) as exc:
        print(f"Invalid manifest {manifest_path}:\n{exc}", file=sys.stderr)
        return 2
    with get_ingest_sessionmaker()() as session:
        try:
            report = import_boundaries(
                session,
                manifest,
                allow_unverified_default=allow_unverified_default,
                run_manifest_dir=run_dir,
            )
        except BoundaryImportError as exc:
            print(f"Import FAILED: {exc}", file=sys.stderr)
            return 1
    print(json.dumps(asdict(report), indent=2))
    for w in report.warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    print(
        "Staged only. Review QA with `bdtwin geo status`, record milestones with `bdtwin geo "
        "grant`, then `bdtwin geo publish`.",
        file=sys.stderr,
    )
    return 0


def _seed_demo() -> int:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    with get_ingest_sessionmaker()() as session:
        try:
            report, pub = load_demo(session)
        except (BoundaryImportError, governance.GovernanceError) as exc:
            print(f"Demo seed FAILED: {exc}", file=sys.stderr)
            return 1
    print(json.dumps({**asdict(report), "publication_id": pub.id}, indent=2))
    return 0


def export_openapi(path: Path) -> None:
    schema = create_app(Settings(database_url=_SCHEMA_ONLY_DB_URL)).openapi()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _dataset(session: Session, slug: str) -> Dataset:
    ds = session.scalars(select(Dataset).where(Dataset.slug == slug)).one_or_none()
    if ds is None:
        raise governance.GovernanceError(f"unknown dataset '{slug}'")
    return ds


def _status(session: Session, slug: str) -> dict[str, object]:
    ds = _dataset(session, slug)
    state = governance.milestone_state(session, ds.id)
    qa_rows = session.scalars(
        select(SpatialQualityAssessment)
        .where(SpatialQualityAssessment.dataset_id == ds.id)
        .order_by(SpatialQualityAssessment.id)
    ).all()
    versions = session.scalars(
        select(BoundaryVersion).where(BoundaryVersion.dataset_id == ds.id)
    ).all()
    pubs = session.scalars(
        select(LayerPublication)
        .where(LayerPublication.boundary_version_id.in_([v.id for v in versions]))
        .order_by(LayerPublication.id)
    ).all()
    return {
        "dataset": ds.slug,
        "license": {"name": ds.license_name, "status": ds.license_status.value},
        "access_classification": ds.access_classification.value,
        "quality_status": ds.quality_status.value,
        "milestones": {
            m.value: (
                {"actor": state[m].actor, "at": state[m].occurred_at.isoformat()}
                if m in state
                else None
            )
            for m in AssuranceMilestone
        },
        "qa": [
            {"check": q.check_name, "severity": q.severity.value, "message": q.message}
            for q in qa_rows
        ],
        "boundary_versions": [v.code for v in versions],
        "publications": [
            {
                "id": p.id,
                "version": p.version,
                "audience": p.audience.value,
                "status": p.status.value,
                "published_by": p.published_by,
                "rollback_of": p.rollback_of,
            }
            for p in pubs
        ],
    }


def _geo(args: argparse.Namespace) -> int:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    session_factory = (
        get_sessionmaker() if args.geo_command == "status" else get_ingest_sessionmaker()
    )
    with session_factory() as session:
        try:
            result: object
            if args.geo_command == "status":
                result = _status(session, args.dataset)
            elif args.geo_command == "sync-layers":
                result = sorted(sync_layers(session))
            elif args.geo_command in {"grant", "revoke"}:
                ds = _dataset(session, args.dataset)
                milestone = AssuranceMilestone(args.milestone)
                if args.geo_command == "grant":
                    ev = governance.grant(
                        session,
                        ds,
                        milestone,
                        actor=args.actor,
                        evidence=args.evidence,
                        notes=args.notes,
                    )
                else:
                    ev = governance.revoke(
                        session, ds, milestone, actor=args.actor, notes=args.notes
                    )
                result = {
                    "event_id": ev.id,
                    "milestone": milestone.value,
                    "action": ev.action.value,
                }
            elif args.geo_command == "publish":
                artifact: BoundaryVersion | VectorFeatureSet | SpatialAsset | None = None
                default_version: str | None = args.version
                specified = [
                    bool(args.boundary_version),
                    args.feature_set_id is not None,
                    args.asset_id is not None,
                ]
                if sum(specified) != 1:
                    raise governance.GovernanceError(
                        "publish requires exactly one of "
                        "--boundary-version, --feature-set-id or --asset-id"
                    )
                if args.boundary_version:
                    artifact = session.scalars(
                        select(BoundaryVersion).where(BoundaryVersion.code == args.boundary_version)
                    ).one_or_none()
                    if artifact is None:
                        raise governance.GovernanceError(
                            f"unknown boundary version '{args.boundary_version}'"
                        )
                    default_version = default_version or artifact.code
                elif args.feature_set_id is not None:
                    artifact = session.get(VectorFeatureSet, args.feature_set_id)
                    if artifact is None:
                        raise governance.GovernanceError(
                            f"unknown feature set {args.feature_set_id}"
                        )
                    default_version = default_version or artifact.version
                else:
                    artifact = session.get(SpatialAsset, args.asset_id)
                    if artifact is None:
                        raise governance.GovernanceError(f"unknown spatial asset {args.asset_id}")
                    default_version = default_version or artifact.version
                pub = governance.publish(
                    session,
                    get_layer(session, args.layer),
                    artifact,
                    version=default_version or "v1",
                    audience=PublicationAudience(args.audience),
                    actor=args.actor,
                    notes=args.notes,
                )
                result = {"publication_id": pub.id, "version": pub.version}
            elif args.geo_command == "withdraw":
                pub = governance.withdraw(
                    session, get_layer(session, args.layer), actor=args.actor, notes=args.notes
                )
                result = {"withdrawn_publication_id": pub.id}
            elif args.geo_command == "rollback":
                target = session.get(LayerPublication, args.publication_id)
                if target is None:
                    raise governance.GovernanceError(f"unknown publication {args.publication_id}")
                pub = governance.rollback(
                    session,
                    get_layer(session, args.layer),
                    target,
                    actor=args.actor,
                    notes=args.notes,
                )
                result = {"publication_id": pub.id, "rollback_of": pub.rollback_of}
            else:
                raise governance.GovernanceError(f"unknown geo command {args.geo_command}")
            session.commit()
        except governance.GovernanceError as exc:
            session.rollback()
            print(f"Refused: {exc}", file=sys.stderr)
            return 1
    print(json.dumps(result, indent=2, default=str))
    return 0


def _add_geo_parser(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    geo = sub.add_parser("geo", help="Geospatial governance and publication")
    gsub = geo.add_subparsers(dest="geo_command", required=True)
    st = gsub.add_parser("status", help="Show milestones, QA and publications for a dataset")
    st.add_argument("dataset")
    gsub.add_parser("sync-layers", help="Create/update built-in layers")
    for name in ("grant", "revoke"):
        p = gsub.add_parser(name, help=f"{name.capitalize()} an assurance milestone")
        p.add_argument("dataset")
        p.add_argument("milestone", choices=[m.value for m in AssuranceMilestone])
        p.add_argument("--actor", required=True, help="Accountable person")
        p.add_argument("--notes")
        if name == "grant":
            p.add_argument("--evidence", help="What the decision is based on")
    pub = gsub.add_parser("publish", help="Publish a staged artifact to a layer")
    pub.add_argument("layer")
    pub.add_argument("--boundary-version", help="Boundary version code")
    pub.add_argument("--feature-set-id", type=int, help="Vector feature set id (rivers)")
    pub.add_argument("--asset-id", type=int, help="Spatial asset id (rasters)")
    pub.add_argument("--version", help="Publication version string (default: artifact version)")
    pub.add_argument("--audience", required=True, choices=[a.value for a in PublicationAudience])
    pub.add_argument("--actor", required=True)
    pub.add_argument("--notes")
    wd = gsub.add_parser("withdraw", help="Withdraw a layer's active publication")
    wd.add_argument("layer")
    wd.add_argument("--actor", required=True)
    wd.add_argument("--notes")
    rb = gsub.add_parser("rollback", help="Re-publish an earlier publication")
    rb.add_argument("layer")
    rb.add_argument("publication_id", type=int)
    rb.add_argument("--actor", required=True)
    rb.add_argument("--notes")


def _overlays(args: argparse.Namespace) -> int:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    data_root = args.data_root or settings.resolved_data_root()
    verify_data_root(Path(data_root), expected_uuid=settings.data_volume_uuid)
    try:
        if args.command == "acquire":
            with get_sessionmaker()() as session:
                if args.dataset == "worldcover":
                    _, clip = clip_polygon(session, args.clip_boundary_version)
                    result = acquire_worldcover(data_root, clip)
                elif args.dataset == "hydrorivers":
                    result = acquire_hydrorivers(data_root)
                else:
                    _, clip = unit_polygon(session, args.clip_boundary_version, PILOT_DISTRICT_CODE)
                    result = acquire_copernicus(data_root, clip, settings)
                    result["scope"] = "pilot"
                    result["pilot_code"] = PILOT_DISTRICT_CODE
            print(json.dumps(result, indent=2, default=str))
            return 0
        with get_ingest_sessionmaker()() as session:
            if args.dataset == "worldcover":
                result = ingest_worldcover(
                    session,
                    data_root=data_root,
                    boundary_version=args.clip_boundary_version,
                    actor=args.actor,
                    settings=settings,
                    acquire=not args.skip_acquire,
                )
            elif args.dataset == "hydrorivers":
                result = ingest_hydrorivers(
                    session,
                    data_root=data_root,
                    boundary_version=args.clip_boundary_version,
                    actor=args.actor,
                    settings=settings,
                    acquire=not args.skip_acquire,
                )
            elif args.dataset == "unit-profiles":
                result = ingest_unit_profiles(
                    session,
                    data_root=Path(data_root),
                    boundary_version_code=args.clip_boundary_version,
                    actor=args.actor,
                    codes=args.codes,
                )
            else:
                result = ingest_copernicus(
                    session,
                    data_root=data_root,
                    boundary_version=args.clip_boundary_version,
                    actor=args.actor,
                    settings=settings,
                    acquire=not args.skip_acquire,
                )
            session.commit()
        print(json.dumps(result, indent=2, default=str))
        return 0
    except (AcquisitionError, ZonalError, governance.GovernanceError) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1


def _ensure_db_roles() -> int:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    api_user = os.environ.get("POSTGRES_API_USER", "bdtwin_api_user")
    api_password = os.environ.get("POSTGRES_API_PASSWORD", "").strip() or None
    ingest_user = os.environ.get("POSTGRES_INGEST_USER", "bdtwin_ingest_user")
    ingest_password = os.environ.get("POSTGRES_INGEST_PASSWORD", "").strip() or None
    if not api_password and not ingest_password:
        print(json.dumps({"status": "skipped", "reason": "no role passwords configured"}))
        return 0
    try:
        results = ensure_login_roles(
            get_engine(),
            api_user=api_user,
            api_password=api_password,
            ingest_user=ingest_user,
            ingest_password=ingest_password,
        )
    except (ValueError, RuntimeError) as exc:
        print(f"Role provisioning FAILED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"status": "ok", "roles": results}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bdtwin")
    sub = parser.add_subparsers(dest="command", required=True)

    imp = sub.add_parser("import-boundaries", help="Stage administrative boundaries")
    imp.add_argument("manifest", type=Path, help="Path to a boundary import manifest (JSON)")
    imp.add_argument(
        "--allow-unverified-default",
        action="store_true",
        help="Permit a non-demo version with an unverified licence to become the default",
    )
    imp.add_argument(
        "--run-manifest-dir",
        type=Path,
        default=DEFAULT_RUN_MANIFEST_DIR,
        help="Directory for the machine-readable run manifest (default: %(default)s)",
    )
    sub.add_parser(
        "seed-demo",
        help="Load and publish the synthetic DEMO boundary fixture (never official)",
    )
    exp = sub.add_parser("export-openapi", help="Write the OpenAPI schema as JSON")
    exp.add_argument("path", type=Path)
    sub.add_parser(
        "ensure-db-roles",
        help="Idempotently create/update least-privilege PostgreSQL login roles (SEC-06)",
    )
    _add_geo_parser(sub)
    acq = sub.add_parser("acquire", help="Download official overlay sources into data/raw")
    acq.add_argument("dataset", choices=["worldcover", "hydrorivers", "copernicus"])
    acq.add_argument("--clip-boundary-version", default="cod-ab-bgd-v03")
    acq.add_argument("--data-root", type=Path, default=None)
    ing = sub.add_parser("ingest", help="Process and internally publish an overlay dataset")
    ing.add_argument(
        "dataset", choices=["worldcover", "hydrorivers", "copernicus", "unit-profiles"]
    )
    ing.add_argument("--clip-boundary-version", default="cod-ab-bgd-v03")
    ing.add_argument("--actor", required=True)
    ing.add_argument("--data-root", type=Path, default=None)
    ing.add_argument("--skip-acquire", action="store_true")
    ing.add_argument(
        "--codes", nargs="+", default=None, help="unit-profiles only: limit to these unit codes"
    )

    ibn = sub.add_parser(
        "ingest-bangla-names",
        help="Load verified Bangla division/district names and PROV-08 aliases",
    )
    ibn.add_argument("--boundary-version", default="cod-ab-bgd-v03")
    ibn.add_argument("--actor", default="bdtwin-operator")
    ibn.add_argument("--data-root", type=Path, default=None)

    icc = sub.add_parser(
        "ingest-crops-climate",
        help="Ingest BRRI/BBS rice panel, NASA POWER climate (ENV-01), and FAOSTAT CROP-05",
    )
    icc.add_argument("--boundary-version", default="cod-ab-bgd-v03")
    icc.add_argument("--actor", default="bdtwin-operator")
    icc.add_argument("--data-root", type=Path, default=None)

    ibm = sub.add_parser(
        "ingest-basemap",
        help="Register and internally publish self-hosted OSM PMTiles basemap",
    )
    ibm.add_argument("--actor", default="bdtwin-operator")
    ibm.add_argument("--data-root", type=Path, default=None)

    ifc = sub.add_parser(
        "ingest-forecasts",
        help="Load validated ModelVersion and Forecast rows from bdtwin_models artifact",
    )
    ifc.add_argument("artifact", type=Path, help="Path to forecasts JSON artifact")
    ifc.add_argument("--boundary-version", default="cod-ab-bgd-v03")

    iecon = sub.add_parser(
        "ingest-economics",
        help="Ingest WFP retail/wholesale food prices and FAOSTAT national producer prices",
    )
    iecon.add_argument("--boundary-version", default="cod-ab-bgd-v03")
    iecon.add_argument("--actor", default="bdtwin-operator")
    iecon.add_argument("--data-root", type=Path, default=None)

    iwe = sub.add_parser(
        "ingest-water-env",
        help="Ingest FAO-56 water/drought, FAO EVE flood exposure, and ISRIC SoilGrids 2.0 topsoil",
    )
    iwe.add_argument("--boundary-version", default="cod-ab-bgd-v03")
    iwe.add_argument("--actor", default="bdtwin-operator")
    iwe.add_argument("--data-root", type=Path, default=None)

    ifb = sub.add_parser(
        "ingest-food-balance",
        help="Ingest FAOSTAT Bangladesh National Food Balance Sheets (FOOD-01/02/03)",
    )
    ifb.add_argument("--actor", default="bdtwin-operator")
    ifb.add_argument("--data-root", type=Path, default=None)

    rw = sub.add_parser(
        "run-worker",
        help="Run the Redis-backed async scenario simulation worker (PLAT-13)",
    )
    rw.add_argument("--once", action="store_true", help="Process at most one job and exit")

    sub.add_parser(
        "check-drift",
        help="Evaluate forecast model accuracy & calibration drift across active models (FCST-08)",
    )

    ops = sub.add_parser("ops", help="Operational readiness checks (PLAT-17)")
    osub = ops.add_subparsers(dest="ops_command", required=True)
    osub.add_parser("freshness-check", help="Evaluate dataset ages against refresh SLAs (PLAT-17)")

    stor = sub.add_parser("storage", help="Private MinIO object storage management (PLAT-12)")
    ssub = stor.add_subparsers(dest="storage_command", required=True)
    ssub.add_parser("status", help="Inspect artifact bucket status and recent objects")
    ssub.add_parser(
        "sync-artifacts",
        help="Archive model cards and simulation run manifests to private object storage",
    )

    terr = sub.add_parser("terrain", help="Stage 2D-D terrain preparation (no bulk download)")
    tsub = terr.add_subparsers(dest="terrain_command", required=True)
    tp = tsub.add_parser("preflight", help="Resource and credential preflight (no download)")
    tp.add_argument("--data-root", type=Path, default=None)
    tp.add_argument(
        "--cell",
        default="N20_E092",
        help="Job configuration to evaluate (bandarban or a catalogue grid id)",
    )
    tp.add_argument(
        "--operation",
        choices=["acquire", "process"],
        default="process",
        help="Which gate set to apply (default: process). Acquire skips peak-RAM/geoid.",
    )
    tp.add_argument(
        "--limited-trial-approved",
        action="store_true",
        help=(
            "Acknowledge that peak RAM is UNKNOWN but hard volume/swap/disk floors still apply "
            "(process operation only)"
        ),
    )
    tsub.add_parser(
        "credentials", help="Report whether CDSE credentials are configured (never prints secrets)"
    )
    tw = tsub.add_parser(
        "write-national-catalogue",
        help="Write national_inventory_2024_1.json (preserves pilot products.json)",
    )
    tw.add_argument("--data-root", type=Path, default=None)
    tw.add_argument("--overwrite", action="store_true")
    ts = tsub.add_parser("show-config", help="Print a prepared TerrainJobConfig as JSON")
    ts.add_argument("--cell", default="N20_E092")
    ta = tsub.add_parser(
        "acquire",
        help="Download exactly one national-catalogue DEM cell onto the external volume",
    )
    ta.add_argument("--cell", required=True, help="Catalogue grid id (e.g. N20_E092)")
    ta.add_argument("--data-root", type=Path, default=None)
    ta.add_argument(
        "--expected-product-id",
        default=None,
        help="Optional hard pin; must match the catalogue product id",
    )
    tv = tsub.add_parser(
        "verify",
        help="Verify one on-disk DEM archive against the national catalogue",
    )
    tv.add_argument("--cell", required=True, help="Catalogue grid id (e.g. N20_E092)")
    tv.add_argument("--data-root", type=Path, default=None)
    tv.add_argument(
        "--report",
        type=Path,
        default=None,
        help="Optional path under DATA_ROOT for the JSON verification report",
    )
    tproc = tsub.add_parser(
        "process",
        help="Experimental one-cell terrain processing (refuses auto-publish)",
    )
    tproc.add_argument("--cell", required=True, help="Catalogue grid id (e.g. N20_E092)")
    tproc.add_argument("--data-root", type=Path, default=None)
    tproc.add_argument(
        "--limited-trial-approved",
        action="store_true",
        help="Required while peak DEM RAM is UNKNOWN; does not bypass swap/disk/volume floors",
    )
    tproc.add_argument(
        "--gates-only",
        action="store_true",
        help="Run verification + preflight only; do not process DEM bytes",
    )
    tns = tsub.add_parser(
        "national-status",
        help="Report Stage 2D-D 27-cell Bangladesh national 3D terrain coverage & blockers",
    )
    tns.add_argument("--data-root", type=Path, default=None)
    tnp = tsub.add_parser(
        "national-plan",
        help="Validate and print the 27-cell Stage 2D-D national TerrainJobConfig JSON",
    )
    tnp.add_argument("--data-root", type=Path, default=None)
    tna = tsub.add_parser(
        "national-acquire",
        help="Run gated cell-by-cell CDSE acquisition & verification for missing national cells",
    )
    tna.add_argument("--data-root", type=Path, default=None)
    tna.add_argument("--batch-size", type=int, default=1, help="Max cells to acquire (1..27)")
    tna.add_argument("--cells", nargs="*", default=None, help="Optional explicit grid ids")
    args = parser.parse_args(argv)

    if args.command in {"acquire", "ingest"}:
        return _overlays(args)
    if args.command == "ingest-bangla-names":
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        data_root = Path(args.data_root or settings.resolved_data_root())
        verify_data_root(data_root, expected_uuid=settings.data_volume_uuid)
        with get_ingest_sessionmaker()() as session:
            result = ingest_bangla_names_and_aliases(
                session,
                data_root=data_root,
                boundary_version_code=args.boundary_version,
                actor=args.actor,
            )
            session.commit()
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "ingest-crops-climate":
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        data_root = Path(args.data_root or settings.resolved_data_root())
        verify_data_root(data_root, expected_uuid=settings.data_volume_uuid)
        with get_ingest_sessionmaker()() as session:
            result = ingest_crops_and_climate(
                session,
                data_root=data_root,
                boundary_version_code=args.boundary_version,
                actor=args.actor,
            )
            session.commit()
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "ingest-basemap":
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        data_root = Path(args.data_root or settings.resolved_data_root())
        verify_data_root(data_root, expected_uuid=settings.data_volume_uuid)
        with get_ingest_sessionmaker()() as session:
            result = ingest_pmtiles_basemap(session, data_root=data_root, actor=args.actor)
            session.commit()
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "ingest-forecasts":
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        with get_ingest_sessionmaker()() as session:
            result = ingest_forecasts_artifact(
                session,
                artifact_path=args.artifact,
                boundary_version_code=args.boundary_version,
            )
            session.commit()
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "ingest-economics":
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        data_root = Path(args.data_root or settings.resolved_data_root())
        verify_data_root(data_root, expected_uuid=settings.data_volume_uuid)
        with get_ingest_sessionmaker()() as session:
            result = ingest_economics(
                session,
                data_root=data_root,
                boundary_version_code=args.boundary_version,
                actor=args.actor,
            )
            session.commit()
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "ingest-water-env":
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        data_root = Path(args.data_root or settings.resolved_data_root())
        verify_data_root(data_root, expected_uuid=settings.data_volume_uuid)
        with get_ingest_sessionmaker()() as session:
            result = ingest_water_and_environment(
                session,
                data_root=data_root,
                boundary_version_code=args.boundary_version,
                actor=args.actor,
            )
            session.commit()
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "ingest-food-balance":
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        data_root = Path(args.data_root or settings.resolved_data_root())
        verify_data_root(data_root, expected_uuid=settings.data_volume_uuid)
        with get_ingest_sessionmaker()() as session:
            result = ingest_food_balance(session, data_root=data_root, actor=args.actor)
            session.commit()
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "run-worker":
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        processed = run_worker_loop(settings=settings, once=bool(args.once))
        print(json.dumps({"processed": processed}, indent=2))
        return 0
    if args.command == "check-drift":
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        with get_sessionmaker()() as session:
            drift_report = drift_service.evaluate_all_models_drift(session)
        print(drift_report.model_dump_json(indent=2))
        return 1 if drift_report.overall_status == "drift_detected" else 0
    if args.command == "ops":
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        if args.ops_command == "freshness-check":
            with get_sessionmaker()() as session:
                freshness_report = freshness_service.evaluate_dataset_freshness(session)
            print(freshness_report.model_dump_json(indent=2))
            return 1 if freshness_report.stale_count > 0 else 0
        return 2
    if args.command == "storage":
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        if args.storage_command == "status":
            status_out = storage_service.get_storage_status(settings)
            print(status_out.model_dump_json(indent=2))
            return 0 if status_out.status != "error" else 1
        if args.storage_command == "sync-artifacts":
            with get_ingest_sessionmaker()() as session:
                sync_res = storage_service.sync_system_artifacts(session, settings)
            print(json.dumps(sync_res, indent=2))
            return 0 if sync_res.get("status") != "error" else 1
        return 2
    if args.command == "import-boundaries":
        return _run_import(args.manifest, args.allow_unverified_default, args.run_manifest_dir)
    if args.command == "seed-demo":
        return _seed_demo()
    if args.command == "export-openapi":
        export_openapi(args.path)
        return 0
    if args.command == "ensure-db-roles":
        return _ensure_db_roles()
    if args.command == "geo":
        return _geo(args)
    if args.command == "terrain":
        return _terrain(args)
    parser.error(f"unknown command {args.command}")
    return 2


def _terrain_job_config(cell: str, data_root: Path) -> TerrainJobConfig:
    if cell == "bandarban":
        return bandarban_job_config(clip_bounds=(92.0, 21.4, 92.6, 22.3))
    if cell == "N20_E092":
        # Prepared config is self-contained; catalogue required for acquire/verify.
        return n20_e092_trial_config()
    return trial_config_for_cell(data_root, cell)


def _terrain(args: argparse.Namespace) -> int:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    if args.terrain_command == "credentials":
        print(json.dumps(credential_status(settings), indent=2))
        return 0
    data_root = Path(getattr(args, "data_root", None) or settings.resolved_data_root())
    if args.terrain_command == "show-config":
        try:
            if args.cell not in {"bandarban", "N20_E092"}:
                verify_data_root(data_root, expected_uuid=settings.data_volume_uuid)
            cfg = _terrain_job_config(args.cell, data_root)
        except AcquisitionError as exc:
            print(f"FAILED: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(cfg.as_dict(), indent=2))
        return 0
    if args.terrain_command == "write-national-catalogue":
        try:
            verify_data_root(data_root, expected_uuid=settings.data_volume_uuid)
            path = write_national_catalogue(data_root, overwrite=bool(args.overwrite))
        except AcquisitionError as exc:
            print(f"FAILED: {exc}", file=sys.stderr)
            return 1
        print(json.dumps({"wrote": str(path)}, indent=2))
        return 0
    if args.terrain_command == "preflight":
        try:
            if args.cell not in {"bandarban", "N20_E092"}:
                verify_data_root(data_root, expected_uuid=settings.data_volume_uuid)
            cfg = _terrain_job_config(args.cell, data_root)
        except AcquisitionError as exc:
            print(f"FAILED: {exc}", file=sys.stderr)
            return 1
        report = run_preflight(
            data_root,
            settings,
            cfg,
            limited_trial_approved=bool(args.limited_trial_approved),
            operation=args.operation,
        )
        print(json.dumps(report.as_dict(), indent=2))
        return 0 if report.status != "BLOCKED" else 2
    if args.terrain_command == "acquire":
        try:
            result = acquire_one_cell(
                data_root,
                settings,
                args.cell,
                expected_product_id=args.expected_product_id,
            )
        except AcquisitionError as exc:
            print(f"FAILED: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2, default=str))
        return 0
    if args.terrain_command == "verify":
        try:
            verify_report = verify_cell_archive(
                data_root, args.cell, expected_uuid=settings.data_volume_uuid
            )
            if args.report is not None:
                write_verification_report(verify_report, Path(args.report))
            else:
                default_report = (
                    data_root
                    / "scratch"
                    / "terrain"
                    / "2d-d-trial"
                    / args.cell
                    / "verification"
                    / f"{args.cell}.verify.json"
                )
                write_verification_report(verify_report, default_report)
                verify_report.details["report_path"] = str(default_report)
        except AcquisitionError as exc:
            print(f"FAILED: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(verify_report.as_dict(), indent=2, default=str))
        return 0 if verify_report.status == "PASS" else 1
    if args.terrain_command == "process":
        try:
            result = process_one_cell(
                data_root,
                settings,
                args.cell,
                limited_trial_approved=bool(args.limited_trial_approved),
                dry_run_gates_only=bool(args.gates_only),
            )
        except AcquisitionError as exc:
            print(f"FAILED: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2, default=str))
        return 0
    if args.terrain_command == "national-status":
        print(json.dumps(national_terrain_coverage(data_root, settings), indent=2, default=str))
        return 0
    if args.terrain_command == "national-plan":
        try:
            cfg = build_national_job_config(data_root)
        except AcquisitionError as exc:
            print(f"FAILED: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(cfg.as_dict(), indent=2, default=str))
        return 0
    if args.terrain_command == "national-acquire":
        try:
            batch_res = acquire_national_batch(
                data_root, settings, batch_size=int(args.batch_size), cells=args.cells
            )
        except AcquisitionError as exc:
            print(f"FAILED: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(batch_res, indent=2, default=str))
        return 0 if batch_res.get("status") in {"batch_complete", "nothing_to_acquire"} else 1
    print(f"unknown terrain command {args.terrain_command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
