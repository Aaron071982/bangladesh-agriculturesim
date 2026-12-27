"""CLI-facing one-cell experimental terrain processing (gates + isolation)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.config import Settings
from app.etl.fsutil import AcquisitionError
from app.etl.terrain import process_terrain_job
from app.etl.terrain_config import IMMUTABLE_RELEASES, trial_config_for_cell, validate_release_id
from app.etl.terrain_preflight import run_preflight
from app.etl.terrain_scratch import ensure_external_scratch, external_temp_environment
from app.etl.terrain_verify import verify_cell_archive, write_verification_report
from app.etl.volume import verify_data_root


def process_one_cell(
    data_root: Path,
    settings: Settings,
    grid_id: str,
    *,
    limited_trial_approved: bool = False,
    dry_run_gates_only: bool = False,
) -> dict[str, Any]:
    """Process exactly one verified cell into an experimental trial release.

    Refuses automatic publication. Refuses immutable Bandarban release targets.
    Does not bypass resource gates.
    """
    verify_data_root(data_root, expected_uuid=settings.data_volume_uuid, create=False)
    config = trial_config_for_cell(data_root, grid_id)
    if config.auto_publish:
        raise AcquisitionError("refusing process: auto_publish must be false for trials")
    if config.processing_mode != "trial":
        raise AcquisitionError("terrain process CLI only runs experimental trial configs")
    if not config.release_prefix.startswith("trial-"):
        raise AcquisitionError(
            f"refusing non-experimental release prefix {config.release_prefix!r}"
        )
    if config.release_prefix in IMMUTABLE_RELEASES or "bandarban-2024-1-v2" in {
        config.release_prefix,
        *config.grid_ids,
    }:
        raise AcquisitionError("refusing to target immutable Bandarban release")
    # Sample the first version id that would be allocated conceptually.
    probe_id = config.release_id_for_version(1)
    validate_release_id(probe_id)
    if probe_id in IMMUTABLE_RELEASES or not probe_id.startswith("trial-"):
        raise AcquisitionError(f"refusing non-experimental release id {probe_id}")

    verification = verify_cell_archive(data_root, grid_id, expected_uuid=settings.data_volume_uuid)
    report_path = (
        data_root
        / "scratch"
        / "terrain"
        / config.workspace_name
        / "verification"
        / f"{grid_id}.verify.json"
    )
    write_verification_report(verification, report_path)
    if verification.status != "PASS":
        raise AcquisitionError(
            "source archive not verified; processing refused: " + "; ".join(verification.reasons)
        )

    preflight = run_preflight(
        data_root,
        settings,
        config,
        limited_trial_approved=limited_trial_approved,
        operation="process",
    )
    if preflight.status == "BLOCKED":
        raise AcquisitionError(
            "processing preflight BLOCKED: " + "; ".join(preflight.reasons or ["unknown"])
        )

    scratch = ensure_external_scratch(
        data_root,
        expected_uuid=settings.data_volume_uuid,
        workspace_name=config.workspace_name,
    )

    if dry_run_gates_only:
        return {
            "status": "gates_ok",
            "grid_id": grid_id,
            "verification": verification.as_dict(),
            "verification_report": str(report_path),
            "preflight": preflight.as_dict(),
            "scratch": str(scratch),
            "release_prefix": config.release_prefix,
            "auto_publish": False,
            "note": "dry_run_gates_only: process_terrain_job was not executed",
        }

    with external_temp_environment(
        scratch, expected_uuid=settings.data_volume_uuid, data_root=data_root
    ):
        result = process_terrain_job(data_root, config)

    if result.get("auto_publish"):
        raise AcquisitionError("process result claimed auto_publish; refusing")
    version = str(result.get("version") or "")
    if version in IMMUTABLE_RELEASES:
        raise AcquisitionError(f"process wrote immutable release id {version}; refusing")
    if version and not version.startswith("trial-"):
        raise AcquisitionError(f"process wrote non-trial release {version}; refusing")

    return {
        "status": "processed",
        "grid_id": grid_id,
        "verification": verification.as_dict(),
        "verification_report": str(report_path),
        "preflight": preflight.as_dict(),
        "result": result,
        "auto_publish": False,
        "publication": "refused",
    }
