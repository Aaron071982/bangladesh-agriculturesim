"""Stage 2D-D nationwide 3D terrain orchestration, coverage tracking, and gated batch acquisition.

Protects the immutable Bandarban pilot release (`bandarban-2024-1-v2`) and enforces every
Stage 2D-D safety gate (verified external volume UUID, >=5 GiB internal & external free,
swap used ratio <=0.75, CDSE credentials configured, and catalogue checksum verification).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import Settings
from app.etl.fsutil import AcquisitionError
from app.etl.national_catalogue import NATIONAL_CATALOGUE_NAME
from app.etl.terrain_acquire import acquire_one_cell
from app.etl.terrain_config import IMMUTABLE_RELEASES, TerrainJobConfig, expected_archive_path
from app.etl.terrain_preflight import credential_status, run_preflight
from app.etl.terrain_verify import verify_cell_archive

NATIONAL_INVENTORY_REL = Path("raw/copernicus-dem-glo30/catalogue") / NATIONAL_CATALOGUE_NAME

NATIONAL_CLIP_BOUNDS: tuple[float, float, float, float] = (
    87.958169,
    20.540608,
    92.730058,
    26.684548,
)
NATIONAL_RELEASE_PREFIX = "trial-national-bgd-2024-1"


def _load_inventory(data_root: Path) -> dict[str, Any] | None:
    inv_path = data_root / NATIONAL_INVENTORY_REL
    if not inv_path.is_file():
        return None
    raw = json.loads(inv_path.read_text(encoding="utf-8"))
    return raw if isinstance(raw, dict) else None


def _cell_acquired_on_disk(data_root: Path, grid_id: str, cell: dict[str, Any]) -> bool:
    if bool(cell.get("acquired_on_disk")):
        return True
    pilot_zip = data_root / "raw" / "copernicus-dem-glo30" / "tiles" / f"{grid_id}.zip"
    if pilot_zip.is_file() and pilot_zip.stat().st_size > 0:
        return True
    trial_zip = expected_archive_path(data_root, grid_id)
    return trial_zip.is_file() and trial_zip.stat().st_size > 0


def national_terrain_coverage(data_root: Path, settings: Settings) -> dict[str, Any]:
    """Compute authoritative Stage 2D-D coverage across all 27 Bangladesh land cells."""
    cred = credential_status(settings)
    inv = _load_inventory(data_root)
    if inv is None:
        return {
            "status": "inventory_unavailable",
            "edition": "2024_1",
            "immutable_pilot_release": "bandarban-2024-1-v2",
            "total_catalogue_cells": 38,
            "total_land_cells": 27,
            "acquired_land_cells": 0,
            "missing_land_cells": 27,
            "total_land_km2": 0.0,
            "acquired_land_km2": 0.0,
            "coverage_pct": 0.0,
            "missing_download_bytes": 0,
            "cdse_credentials_configured": bool(cred["ready_for_authenticated_download"]),
            "blockers": [
                f"National inventory not mounted at {data_root / NATIONAL_INVENTORY_REL}.",
                *(
                    []
                    if cred["ready_for_authenticated_download"]
                    else ["CDSE_USERNAME and CDSE_PASSWORD are not configured in .env."]
                ),
            ],
            "cells": [],
        }

    all_cells = list(inv.get("cells") or [])
    land_cells = [c for c in all_cells if c.get("land_intersecting_bangladesh")]
    total_km2 = sum(float(c.get("land_km2") or 0.0) for c in land_cells)

    cell_rows: list[dict[str, Any]] = []
    acquired_count = 0
    acquired_km2 = 0.0
    missing_bytes = 0

    for c in sorted(land_cells, key=lambda x: str(x.get("grid_id", ""))):
        gid = str(c["grid_id"])
        on_disk = _cell_acquired_on_disk(data_root, gid, c)
        km2 = round(float(c.get("land_km2") or 0.0), 2)
        clen = int(c.get("content_length") or 0)
        if on_disk:
            acquired_count += 1
            acquired_km2 += km2
        else:
            missing_bytes += clen
        cell_rows.append(
            {
                "grid_id": gid,
                "product_id": str(c.get("product_id") or ""),
                "edition": str(c.get("edition") or "2024_1"),
                "land_km2": km2,
                "content_length": clen,
                "acquired_on_disk": on_disk,
                "md5": str((c.get("checksums") or {}).get("md5") or ""),
            }
        )

    blockers: list[str] = []
    if not cred["ready_for_authenticated_download"]:
        blockers.append(
            "CDSE_USERNAME and CDSE_PASSWORD are not configured in .env "
            "(Copernicus Data Space Ecosystem authenticated download required)."
        )
    if acquired_count < len(land_cells):
        blockers.append(
            f"{len(land_cells) - acquired_count}/{len(land_cells)} Bangladesh land cells "
            f"({missing_bytes / (1024**3):.2f} GiB) remain to be downloaded onto the external HDD."
        )
    blockers.append(
        "GOV-01 legal review & independent vertical-accuracy study remain open before "
        "public hosting or engineering/flood-depth use."
    )

    cov_pct = round(100.0 * acquired_km2 / total_km2, 2) if total_km2 > 0 else 0.0
    status = "complete_internal" if acquired_count == len(land_cells) else "partial_pilot_only"

    return {
        "status": status,
        "edition": str(inv.get("edition") or "2024_1"),
        "immutable_pilot_release": "bandarban-2024-1-v2",
        "total_catalogue_cells": len(all_cells),
        "total_land_cells": len(land_cells),
        "acquired_land_cells": acquired_count,
        "missing_land_cells": len(land_cells) - acquired_count,
        "total_land_km2": round(total_km2, 2),
        "acquired_land_km2": round(acquired_km2, 2),
        "coverage_pct": cov_pct,
        "missing_download_bytes": missing_bytes,
        "cdse_credentials_configured": bool(cred["ready_for_authenticated_download"]),
        "blockers": blockers,
        "cells": cell_rows,
    }


def build_national_job_config(data_root: Path) -> TerrainJobConfig:
    """Build and validate the 27-cell Stage 2D-D national Bangladesh DEM job config."""
    inv = _load_inventory(data_root)
    if inv is None:
        raise AcquisitionError(
            f"National terrain inventory missing at {data_root / NATIONAL_INVENTORY_REL}"
        )
    land_cells = sorted(
        [c for c in (inv.get("cells") or []) if c.get("land_intersecting_bangladesh")],
        key=lambda x: str(x["grid_id"]),
    )
    if not land_cells:
        raise AcquisitionError("National terrain inventory contains 0 Bangladesh land cells.")

    cfg = TerrainJobConfig(
        release_prefix=NATIONAL_RELEASE_PREFIX,
        grid_ids=tuple(str(c["grid_id"]) for c in land_cells),
        product_ids=tuple(str(c["product_id"]) for c in land_cells),
        edition="2024_1",
        clip_bounds=NATIONAL_CLIP_BOUNDS,
        processing_mode="trial",
        workspace_name="2d-d-national",
        context_code="BGD",
        context_name="Bangladesh (27 authoritative COD-AB land cells)",
        expected_archive_bytes=tuple(int(c["content_length"]) for c in land_cells),
        expected_md5=tuple(str((c.get("checksums") or {}).get("md5") or "") for c in land_cells),
        expected_blake3=tuple(
            str((c.get("checksums") or {}).get("blake3") or "") for c in land_cells
        ),
        archive_names=tuple(f"{c['grid_id']}.zip" for c in land_cells),
        dem_tif_names=tuple(str(c["dem_tif"]) for c in land_cells),
        auto_publish=False,
        allow_missing_peak_memory=False,
        notes=(
            "Stage 2D-D nationwide 3D terrain job covering all 27 Bangladesh land cells. "
            "Immutable Bandarban release bandarban-2024-1-v2 is never modified."
        ),
    )
    if cfg.release_prefix in IMMUTABLE_RELEASES:
        raise AcquisitionError("Refusing immutable Bandarban release target.")
    cfg.validate()
    return cfg


def acquire_national_batch(
    data_root: Path,
    settings: Settings,
    *,
    batch_size: int = 1,
    cells: list[str] | None = None,
) -> dict[str, Any]:
    """Run gated cell-by-cell CDSE acquisition & verification for missing national land cells."""
    if batch_size < 1 or batch_size > 27:
        raise AcquisitionError("batch_size must be between 1 and 27.")

    coverage = national_terrain_coverage(data_root, settings)
    if coverage["status"] == "inventory_unavailable":
        raise AcquisitionError("National terrain inventory is not available on DATA_ROOT.")

    missing = [c["grid_id"] for c in coverage["cells"] if not c["acquired_on_disk"]]
    if cells:
        missing = [g for g in cells if g in missing]
    targets = missing[:batch_size]
    if not targets:
        return {
            "status": "nothing_to_acquire",
            "acquired": [],
            "skipped_already_on_disk": coverage["acquired_land_cells"],
            "remaining_missing": coverage["missing_land_cells"],
        }

    # Check preflight before attempting any network call
    cred = credential_status(settings)
    if not cred["ready_for_authenticated_download"]:
        raise AcquisitionError(
            "CDSE_USERNAME and CDSE_PASSWORD are not configured in .env; "
            f"cannot acquire {targets}. Add official Copernicus Data Space Ecosystem "
            "credentials to .env and re-run `bdtwin terrain national-acquire`."
        )

    acquired_results: list[dict[str, Any]] = []
    for gid in targets:
        preflight = run_preflight(
            data_root,
            settings,
            build_national_job_config(data_root),
            operation="acquire",
        )
        if preflight.status == "BLOCKED":
            return {
                "status": "halted_by_preflight",
                "halted_before_cell": gid,
                "reasons": preflight.reasons,
                "acquired": acquired_results,
            }
        acq = acquire_one_cell(data_root, settings, gid)
        ver = verify_cell_archive(data_root, gid, expected_uuid=settings.data_volume_uuid)
        acquired_results.append({"grid_id": gid, "acquire": acq, "verify": ver.as_dict()})
        if ver.status != "PASS":
            return {
                "status": "halted_by_verification_failure",
                "failed_cell": gid,
                "acquired": acquired_results,
            }

    updated = national_terrain_coverage(data_root, settings)
    return {
        "status": "batch_complete",
        "acquired": acquired_results,
        "acquired_land_cells": updated["acquired_land_cells"],
        "remaining_missing": updated["missing_land_cells"],
        "coverage_pct": updated["coverage_pct"],
    }
