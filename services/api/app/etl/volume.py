"""Fail-closed external volume identity for DATA_ROOT.

When DATA_VOLUME_UUID is set, processing and publication must use the recorded volume.
A missing mount must not recreate the data root on the internal disk.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.etl.fsutil import AcquisitionError

IDENTITY_NAME = ".volume-identity.json"


class VolumeError(AcquisitionError):
    """The configured geospatial volume is missing, different, or unverified."""


def identity_path(data_root: Path) -> Path:
    return data_root / IDENTITY_NAME


def read_identity(data_root: Path) -> dict[str, Any]:
    path = identity_path(data_root)
    if not path.is_file():
        raise VolumeError(
            f"data root {data_root} has no {IDENTITY_NAME}. Refusing to treat an unverified "
            "directory as the geospatial volume."
        )
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not payload.get("volume_uuid"):
        raise VolumeError(f"{path} is not a valid volume identity document")
    return payload


def write_identity(data_root: Path, payload: dict[str, Any]) -> Path:
    dest = identity_path(data_root)
    dest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return dest


def verify_data_root(
    data_root: Path, *, expected_uuid: str | None, create: bool = False
) -> dict[str, Any] | None:
    """Confirm DATA_ROOT exists on the expected volume. Never invent a replacement tree."""
    uuid = (expected_uuid or "").strip()
    if not uuid:
        if not data_root.exists() and create:
            data_root.mkdir(parents=True, exist_ok=True)
        return None
    if not data_root.is_dir():
        raise VolumeError(
            f"configured DATA_ROOT {data_root} is not mounted. Expected volume UUID {uuid}. "
            "Refusing to create a replacement directory on another disk."
        )
    identity = read_identity(data_root)
    actual = str(identity["volume_uuid"])
    if actual.casefold() != uuid.casefold():
        raise VolumeError(
            f"DATA_ROOT {data_root} is volume {actual}, expected {uuid}. "
            "Refusing to write geospatial data to a different device."
        )
    return identity
