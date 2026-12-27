"""Lightweight resource and credential preflight for Stage 2D-D terrain jobs."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from app.config import Settings
from app.etl.fsutil import free_bytes
from app.etl.terrain_config import TerrainJobConfig, geoid_path
from app.etl.terrain_scratch import job_scratch_root, trial_scratch_root
from app.etl.volume import VolumeError, verify_data_root

PreflightStatus = Literal["PASS", "BLOCKED", "UNKNOWN"]
PreflightOperation = Literal["acquire", "process"]

# Conservative defaults. Peak RAM for a new cell is not measured on this machine, so
# PASS on memory requires an explicit override. Swap nearly full always blocks.
DEFAULT_MIN_EXTERNAL_FREE_BYTES = 5 * 1024**3
DEFAULT_MIN_INTERNAL_FREE_BYTES = 5 * 1024**3
DEFAULT_MAX_SWAP_USED_RATIO = 0.75
# Soft comfort line from STORAGE.md; not an automatic go for DEM processing.
DEFAULT_COMFORT_INTERNAL_FREE_BYTES = 10 * 1024**3

# Acquisition of ~110 MiB does not decode/tile the DEM, so peak-RAM and geoid gates
# apply to process only. Hard volume UUID, disk floors, and swap ratio are shared and
# are never silently lowered for acquire.
ACQUIRE_GATES_RATIONALE = (
    "acquire: require verified external volume, ≥5 GiB external/internal free, "
    "swap used ratio ≤0.75, and configured CDSE credentials. Skip peak-RAM UNKNOWN "
    "and geoid presence (those gate DEM decode/tiling, not a bounded zip download). "
    "Do not treat a PASS here as processing readiness."
)
PROCESS_GATES_RATIONALE = (
    "process: require verified external volume, ≥5 GiB external/internal free, "
    "swap used ratio ≤0.75, geoid grid present, and either a measured peak RAM or "
    "explicit limited_trial_approved. Credentials are not required when a verified "
    "local archive already exists. Do not infer safety from a prior acquire PASS."
)


@dataclass
class PreflightReport:
    status: PreflightStatus
    reasons: list[str]
    volume_uuid_ok: bool | None
    volume_uuid: str | None
    data_root: str
    external_free_bytes: int | None
    internal_free_bytes: int | None
    swap_total_bytes: int | None
    swap_used_bytes: int | None
    ram_available_bytes: int | None
    expected_download_bytes: int
    estimated_scratch_bytes: int
    output_workspace: str
    credentials_configured: bool
    geoid_present: bool
    peak_memory_known: bool
    limited_trial_approved: bool
    details: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def credentials_configured(settings: Settings) -> bool:
    user = (settings.cdse_username or "").strip()
    password = (settings.cdse_password or "").strip()
    return bool(user) and bool(password)


def credential_status(settings: Settings) -> dict[str, Any]:
    """Safe credential report: never includes secret values."""
    user = (settings.cdse_username or "").strip()
    password = (settings.cdse_password or "").strip()
    return {
        "cdse_username_configured": bool(user),
        "cdse_password_configured": bool(password),
        "cdse_username_length": len(user) if user else 0,
        "ready_for_authenticated_download": bool(user and password),
        "note": "Values are not printed. Network token validation is a separate operation.",
    }


def _internal_root() -> Path:
    return Path("/")


def _read_proc_meminfo() -> dict[str, int]:
    """Read Linux ``/proc/meminfo`` values in bytes when available."""
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return {}
    values: dict[str, int] = {}
    try:
        text = meminfo.read_text(encoding="utf-8")
    except OSError:
        return {}
    for line in text.splitlines():
        match = re.match(r"^([A-Za-z0-9_()]+):\s+(\d+)\s*kB", line)
        if match:
            values[match.group(1)] = int(match.group(2)) * 1024
    return values


def _read_swap_bytes() -> tuple[int | None, int | None]:
    try:
        out = subprocess.check_output(["sysctl", "-n", "vm.swapusage"], text=True)
    except (OSError, subprocess.CalledProcessError):
        info = _read_proc_meminfo()
        if "SwapTotal" in info and "SwapFree" in info:
            total = info["SwapTotal"]
            used = max(0, total - info["SwapFree"])
            return total, used
        return None, None
    # total = 9216.00M  used = 8609.38M  free = 606.62M
    total_m = used_m = None
    match_total = re.search(r"total\s*=\s*([\d.]+)M", out)
    match_used = re.search(r"used\s*=\s*([\d.]+)M", out)
    if match_total:
        total_m = float(match_total.group(1))
    if match_used:
        used_m = float(match_used.group(1))
    if total_m is None or used_m is None:
        return None, None
    return int(total_m * 1024**2), int(used_m * 1024**2)


def _read_available_ram_bytes() -> int | None:
    try:
        page = int(subprocess.check_output(["pagesize"], text=True).strip())
        out = subprocess.check_output(["vm_stat"], text=True)
    except (OSError, subprocess.CalledProcessError, ValueError):
        info = _read_proc_meminfo()
        if "MemAvailable" in info:
            return info["MemAvailable"]
        return None
    free = speculative = inactive = purgeable = 0
    for line in out.splitlines():
        if line.startswith("Pages free:"):
            free = int(line.split(":")[1].strip().rstrip("."))
        elif line.startswith("Pages speculative:"):
            speculative = int(line.split(":")[1].strip().rstrip("."))
        elif line.startswith("Pages inactive:"):
            inactive = int(line.split(":")[1].strip().rstrip("."))
        elif line.startswith("Pages purgeable:"):
            purgeable = int(line.split(":")[1].strip().rstrip("."))
    return (free + speculative + inactive + purgeable) * page


def estimate_scratch_bytes(config: TerrainJobConfig) -> int:
    """Conservative scratch guess before a measured trial exists."""
    download = sum(config.expected_archive_bytes) or (110 * 1024**2 * len(config.grid_ids))
    # zip + ~52 MiB GeoTIFF + quality layers + tile staging + geoid window headroom
    return int(download + 52 * 1024**2 + 80 * 1024**2 + 80 * 1024**2)


def run_preflight(
    data_root: Path,
    settings: Settings,
    config: TerrainJobConfig,
    *,
    limited_trial_approved: bool = False,
    operation: PreflightOperation = "process",
    min_external_free_bytes: int = DEFAULT_MIN_EXTERNAL_FREE_BYTES,
    min_internal_free_bytes: int = DEFAULT_MIN_INTERNAL_FREE_BYTES,
    max_swap_used_ratio: float = DEFAULT_MAX_SWAP_USED_RATIO,
) -> PreflightReport:
    reasons: list[str] = []
    status: PreflightStatus = "PASS"
    volume_ok: bool | None = None
    volume_uuid: str | None = settings.data_volume_uuid
    if operation not in {"acquire", "process"}:
        raise ValueError(f"unsupported preflight operation {operation!r}")
    details: dict[str, Any] = {
        "operation": operation,
        "gates_rationale": (
            ACQUIRE_GATES_RATIONALE if operation == "acquire" else PROCESS_GATES_RATIONALE
        ),
        "thresholds": {
            "min_external_free_bytes": min_external_free_bytes,
            "min_internal_free_bytes": min_internal_free_bytes,
            "max_swap_used_ratio": max_swap_used_ratio,
            "comfort_internal_free_bytes": DEFAULT_COMFORT_INTERNAL_FREE_BYTES,
            "basis": (
                "External/internal floors follow STORAGE.md danger line (~5 GiB). "
                "Swap ratio 0.75 is a conservative hard gate and is never lowered per "
                "operation. PASS for processing also requires peak_memory_known or "
                "limited_trial_approved=True. Acquire readiness is not processing readiness."
            ),
        },
    }

    try:
        identity = verify_data_root(data_root, expected_uuid=settings.data_volume_uuid)
        volume_ok = True
        if identity:
            volume_uuid = str(identity.get("volume_uuid") or volume_uuid)
    except VolumeError as exc:
        volume_ok = False
        status = "BLOCKED"
        reasons.append(str(exc))

    external_free = free_bytes(data_root) if data_root.is_dir() else None
    try:
        internal_free = free_bytes(_internal_root())
    except OSError:
        internal_free = None

    swap_total, swap_used = _read_swap_bytes()
    ram_available = _read_available_ram_bytes()
    expected_download = sum(config.expected_archive_bytes)
    estimated_scratch = estimate_scratch_bytes(config)
    workspace = str(job_scratch_root(data_root, config.workspace_name))
    creds = credentials_configured(settings)
    geoid = geoid_path(data_root, config).is_file()
    peak_known = False  # No measured one-cell peak on this machine yet.

    if volume_ok is False:
        status = "BLOCKED"
    if external_free is not None and external_free < min_external_free_bytes:
        status = "BLOCKED"
        reasons.append(f"external free {external_free} bytes below floor {min_external_free_bytes}")
    if internal_free is not None and internal_free < min_internal_free_bytes:
        status = "BLOCKED"
        reasons.append(f"internal free {internal_free} bytes below floor {min_internal_free_bytes}")
    if swap_total and swap_used is not None:
        ratio = swap_used / swap_total
        if ratio > max_swap_used_ratio:
            status = "BLOCKED"
            reasons.append(f"swap used ratio {ratio:.2f} exceeds max {max_swap_used_ratio:.2f}")
    elif swap_total is None:
        if status != "BLOCKED":
            status = "UNKNOWN"
        reasons.append("swap usage could not be read")

    if operation == "process" and not geoid:
        status = "BLOCKED"
        reasons.append(f"missing geoid grid {config.geoid_relative}")
    elif operation == "acquire" and not geoid:
        details["geoid_skipped_for_acquire"] = (
            f"geoid {config.geoid_relative} not required for zip acquisition"
        )

    if operation == "acquire" and not creds:
        status = "BLOCKED"
        reasons.append("CDSE_USERNAME and CDSE_PASSWORD are not configured; acquisition blocked")
        details["acquisition_blocked_without_credentials"] = True
    elif config.processing_mode == "trial" and not creds and expected_download:
        # Credentials block acquisition, not offline processing of an already-local archive.
        details["acquisition_blocked_without_credentials"] = True

    if operation == "process" and not peak_known:
        if limited_trial_approved and status != "BLOCKED":
            details["limited_trial"] = (
                "Operator set limited_trial_approved=True. Hard volume/swap/disk floors "
                "still apply. Peak RAM remains UNKNOWN."
            )
        elif not limited_trial_approved:
            status = "BLOCKED"
            reasons.append(
                "peak memory for this cell is UNKNOWN; refusing automatic authorization. "
                "Re-run with limited_trial_approved=True only after reviewing swap/RAM, "
                "or wait until a measured peak exists."
            )
    elif operation == "acquire":
        details["peak_memory_gate"] = "skipped_for_acquire"

    if internal_free is not None and internal_free < DEFAULT_COMFORT_INTERNAL_FREE_BYTES:
        details["comfort_warning"] = (
            f"internal free {internal_free} bytes is below the 10 GiB comfort line"
        )

    details["credential_status"] = credential_status(settings)
    details["trial_scratch"] = str(trial_scratch_root(data_root))
    details["tmpdir_env"] = os.environ.get("TMPDIR")

    return PreflightReport(
        status=status,
        reasons=reasons,
        volume_uuid_ok=volume_ok,
        volume_uuid=volume_uuid,
        data_root=str(data_root),
        external_free_bytes=external_free,
        internal_free_bytes=internal_free,
        swap_total_bytes=swap_total,
        swap_used_bytes=swap_used,
        ram_available_bytes=ram_available,
        expected_download_bytes=expected_download,
        estimated_scratch_bytes=estimated_scratch,
        output_workspace=workspace,
        credentials_configured=creds,
        geoid_present=geoid,
        peak_memory_known=peak_known,
        limited_trial_approved=limited_trial_approved,
        details=details,
    )
