"""Archive verification for one Copernicus DEM cell (no mutation of source bytes)."""

from __future__ import annotations

import json
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.etl.dem_source import EXPECTED_SIZE_PX, official_dem_filename
from app.etl.fsutil import AcquisitionError, blake3_file, md5_file, sha256_file
from app.etl.national_catalogue import cell_record
from app.etl.terrain_config import expected_archive_path
from app.etl.terrain_scratch import assert_path_on_data_root
from app.etl.volume import verify_data_root


@dataclass
class ArchiveVerificationReport:
    status: str
    grid_id: str
    product_id: str
    edition: str
    archive_path: str
    exists: bool
    size_bytes: int | None
    expected_size_bytes: int
    size_ok: bool
    md5: str | None
    expected_md5: str
    md5_ok: bool
    blake3: str | None
    expected_blake3: str | None
    blake3_ok: bool | None
    zip_ok: bool
    dem_member: str | None
    dem_payload: dict[str, Any] | None
    reasons: list[str] = field(default_factory=list)
    verified_at: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _find_dem_member(names: list[str], expected: str) -> str | None:
    basename = expected.rsplit("/", maxsplit=1)[-1]
    for name in names:
        if name.rstrip("/").endswith(basename):
            return name
    return None


def _inspect_dem_in_zip(archive: Path, member: str) -> dict[str, Any] | None:
    """Best-effort DEM metadata from the zip member. Never extracts to disk."""
    try:
        import rasterio
    except ImportError:
        return None
    uri = f"zip://{archive}!{member}"
    try:
        with rasterio.open(uri) as dataset:
            crs = dataset.crs
            return {
                "member": member,
                "width": dataset.width,
                "height": dataset.height,
                "dtype": dataset.dtypes[0],
                "crs": f"EPSG:{crs.to_epsg()}" if crs and crs.to_epsg() else str(crs),
                "bounds": [float(v) for v in dataset.bounds],
                "size_ok": dataset.width == EXPECTED_SIZE_PX and dataset.height == EXPECTED_SIZE_PX,
            }
    except Exception as exc:
        return {"member": member, "inspect_error": type(exc).__name__}


def verify_cell_archive(
    data_root: Path,
    grid_id: str,
    *,
    expected_uuid: str | None,
    require_blake3: bool | None = None,
    inspect_dem: bool = True,
) -> ArchiveVerificationReport:
    """Verify a single on-disk zip against the national catalogue. Does not modify it."""
    verify_data_root(data_root, expected_uuid=expected_uuid, create=False)
    row = cell_record(data_root, grid_id)
    product_id = str(row.get("product_id") or "")
    edition = str(row.get("edition") or "")
    expected_size = int(row.get("content_length") or 0)
    checksums = row.get("checksums") or {}
    expected_md5 = str(checksums.get("md5") or "")
    expected_blake3 = checksums.get("blake3")
    expected_blake3_s = str(expected_blake3) if expected_blake3 else None
    dem_name = str(row.get("dem_tif") or official_dem_filename(grid_id))

    if not product_id or not expected_md5 or not expected_size:
        raise AcquisitionError(
            f"catalogue metadata incomplete for {grid_id}; refusing filename-only verification"
        )

    archive = expected_archive_path(data_root, grid_id)
    assert_path_on_data_root(archive, data_root)
    reasons: list[str] = []
    exists = archive.is_file()
    size_bytes: int | None = archive.stat().st_size if exists else None
    size_ok = bool(exists and size_bytes == expected_size)
    if not exists:
        reasons.append(f"archive missing: {archive}")
    elif not size_ok:
        reasons.append(f"size {size_bytes} != expected {expected_size}")

    actual_md5: str | None = None
    md5_ok = False
    actual_blake3: str | None = None
    blake3_ok: bool | None = None
    zip_ok = False
    dem_member: str | None = None
    dem_payload: dict[str, Any] | None = None
    details: dict[str, Any] = {
        "verification_basis": "catalogue product_id + content_length + digests; not filename alone",
        "sha256_of_archive": None,
    }

    if exists and size_ok:
        actual_md5 = md5_file(archive)
        md5_ok = actual_md5 == expected_md5
        if not md5_ok:
            reasons.append(f"MD5 {actual_md5} != catalogue {expected_md5}")
        # Enforce BLAKE3 only when authoritative catalogue metadata exists (or caller forces it).
        must_blake3 = bool(expected_blake3_s) if require_blake3 is None else require_blake3
        if expected_blake3_s:
            actual_blake3 = blake3_file(archive)
            blake3_ok = actual_blake3 == expected_blake3_s
            if not blake3_ok:
                reasons.append(f"BLAKE3 {actual_blake3} != catalogue {expected_blake3_s}")
        elif must_blake3:
            reasons.append(f"catalogue has no BLAKE3 for {grid_id}; refuse incomplete integrity")
            blake3_ok = False
        else:
            blake3_ok = None
            details["blake3"] = "not_in_catalogue"
        details["sha256_of_archive"] = sha256_file(archive)

        try:
            with zipfile.ZipFile(archive) as zf:
                bad = zf.testzip()
                if bad is not None:
                    reasons.append(f"zip CRC failure at member {bad}")
                else:
                    zip_ok = True
                dem_member = _find_dem_member(zf.namelist(), dem_name)
                if dem_member is None:
                    reasons.append(f"expected DEM member {dem_name} not found in archive")
                    zip_ok = False
                elif inspect_dem:
                    dem_payload = _inspect_dem_in_zip(archive, dem_member)
                    if dem_payload and dem_payload.get("size_ok") is False:
                        reasons.append(
                            f"DEM member dimensions "
                            f"{dem_payload.get('width')}x{dem_payload.get('height')} "
                            f"!= {EXPECTED_SIZE_PX}x{EXPECTED_SIZE_PX}"
                        )
                        zip_ok = False
        except zipfile.BadZipFile as exc:
            reasons.append(f"not a valid zip: {exc}")
            zip_ok = False

    if expected_blake3_s is not None or require_blake3 is True:
        blake3_pass = bool(blake3_ok)
    else:
        blake3_pass = True

    dem_dims_ok = True
    if dem_payload is not None and "size_ok" in dem_payload:
        dem_dims_ok = bool(dem_payload.get("size_ok"))

    ok = bool(
        exists and size_ok and md5_ok and blake3_pass and zip_ok and dem_member and dem_dims_ok
    )
    report = ArchiveVerificationReport(
        status="PASS" if ok else "FAIL",
        grid_id=grid_id,
        product_id=product_id,
        edition=edition,
        archive_path=str(archive),
        exists=exists,
        size_bytes=size_bytes,
        expected_size_bytes=expected_size,
        size_ok=size_ok,
        md5=actual_md5,
        expected_md5=expected_md5,
        md5_ok=md5_ok,
        blake3=actual_blake3,
        expected_blake3=expected_blake3_s,
        blake3_ok=blake3_ok,
        zip_ok=zip_ok,
        dem_member=dem_member,
        dem_payload=dem_payload,
        reasons=reasons,
        verified_at=datetime.now(UTC).isoformat(),
        details=details,
    )
    return report


def write_verification_report(report: ArchiveVerificationReport, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report.as_dict(), indent=2) + "\n", encoding="utf-8")
    return dest
