#!/usr/bin/env python3
"""Confirm the live data root is the verified external volume, not ./data."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
COMPOSE = REPO / "docker-compose.yml"
EXPECTED_UUID = "EEE2F25F-3236-361A-B097-6FFF7AF72E97"
INTERNAL_DATA = (REPO / "data").resolve()


def load_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def volume_dev(path: Path) -> int:
    return path.stat().st_dev


def main() -> int:
    env = {**load_dotenv(REPO / ".env"), **os.environ}
    host_root = Path(env.get("HOST_DATA_ROOT", "")).expanduser()
    data_root = Path(env.get("DATA_ROOT", "")).expanduser() if env.get("DATA_ROOT") else host_root
    uuid = env.get("DATA_VOLUME_UUID", "")
    report: dict[str, object] = {
        "host_data_root": str(host_root),
        "data_root": str(data_root),
        "data_volume_uuid": uuid,
        "internal_data": str(INTERNAL_DATA),
    }
    errors: list[str] = []

    if not host_root.is_dir():
        errors.append(f"HOST_DATA_ROOT {host_root} is not a directory")
    if host_root.resolve() == INTERNAL_DATA:
        errors.append("HOST_DATA_ROOT still points at the internal repository data/ directory")
    if uuid.casefold() != EXPECTED_UUID.casefold():
        errors.append(f"DATA_VOLUME_UUID {uuid!r} is not {EXPECTED_UUID}")

    identity_path = host_root / ".volume-identity.json"
    if identity_path.is_file():
        identity = json.loads(identity_path.read_text(encoding="utf-8"))
        report["identity"] = identity
        if str(identity.get("volume_uuid", "")).casefold() != EXPECTED_UUID.casefold():
            errors.append("identity volume_uuid does not match the expected disk")
    else:
        errors.append(f"missing {identity_path}")

    compose_text = COMPOSE.read_text(encoding="utf-8")
    report["compose_uses_host_data_root"] = "${HOST_DATA_ROOT:-./data}:/data" in compose_text
    report["compose_raw_readonly"] = "${HOST_DATA_ROOT:-./data}/raw:/data/raw:ro" in compose_text
    if not report["compose_uses_host_data_root"]:
        errors.append("docker-compose.yml does not bind-mount HOST_DATA_ROOT at /data")
    if not report["compose_raw_readonly"]:
        errors.append("docker-compose.yml does not remount raw read-only")

    two_tb = Path("/Volumes/2TB")
    boot = Path("/")
    if host_root.is_dir() and two_tb.exists():
        report["host_root_same_device_as_2tb"] = volume_dev(host_root) == volume_dev(two_tb)
        report["host_root_same_device_as_repo_data"] = volume_dev(host_root) == volume_dev(
            INTERNAL_DATA
        )
        report["repo_on_boot_volume"] = volume_dev(REPO) == volume_dev(boot)
        report["host_root_on_boot_volume"] = volume_dev(host_root) == volume_dev(boot)
        if not report["host_root_same_device_as_2tb"]:
            errors.append("HOST_DATA_ROOT is not on the 2TB volume device")
        if report["host_root_on_boot_volume"]:
            errors.append("HOST_DATA_ROOT is on the internal boot volume")
        # The repository may live on /Volumes/2TB beside the data root. Same-device
        # is a failure only when that device is the internal boot volume.
        if report["host_root_same_device_as_repo_data"] and report["repo_on_boot_volume"]:
            errors.append(
                "HOST_DATA_ROOT is on the same internal device as the repository data directory"
            )

    for rel in ("raw/copernicus-dem-glo30", "processed", "scratch", "manifests"):
        path = host_root / rel
        report[f"exists_{rel}"] = path.exists()
        if not path.exists():
            errors.append(f"missing {path}")

    interpolated = None
    try:
        proc = subprocess.run(
            ["docker", "compose", "config"],
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=20,
        )
        report["compose_config_exit"] = proc.returncode
        if proc.returncode == 0:
            interpolated = proc.stdout
        else:
            report["compose_config_stderr"] = (proc.stderr or "")[:400]
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        report["compose_config_error"] = str(exc)

    if interpolated:
        report["compose_config_binds_external"] = str(host_root) in interpolated
        report["compose_config_binds_internal_data"] = (
            f"{INTERNAL_DATA}:" in interpolated or f"{REPO}/data:" in interpolated
        )
        if not report["compose_config_binds_external"]:
            errors.append("docker compose config does not mention the external HOST_DATA_ROOT")
        if report["compose_config_binds_internal_data"]:
            errors.append("docker compose config still bind-mounts the internal ./data tree")

    report["errors"] = errors
    report["status"] = "ok" if not errors else "blocked"
    print(json.dumps(report, indent=2, default=str))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
