#!/usr/bin/env python3
"""Copy large geospatial datasets onto a verified external volume.

Does not delete source files. Does not overwrite unrelated destination files.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC_DATA = REPO / "data"
DEST_ROOT = Path("/Volumes/2TB/Bangladesh-Digital-Twin")
EXPECTED_VOLUME_UUID = "EEE2F25F-3236-361A-B097-6FFF7AF72E97"
EXPECTED_PARTITION_UUID = "7FE43FA5-D37A-438F-8D39-07C37B3EAC4D"
EXPECTED_DEVICE = "/dev/disk6s2"
STAGING = DEST_ROOT / "backups" / "staging"
TREES = ("raw", "processed", "manifests")


def diskutil_info(path: Path) -> dict[str, str]:
    proc = subprocess.run(
        ["diskutil", "info", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    info: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        info[key.strip()] = value.strip()
    return info


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_volume() -> dict[str, str]:
    mount = Path("/Volumes/2TB")
    if not mount.is_dir():
        raise SystemExit("BLOCKED: /Volumes/2TB is not mounted")
    info = diskutil_info(mount)
    volume_uuid = info.get("Volume UUID", "")
    partition_uuid = info.get("Disk / Partition UUID", "")
    device = info.get("Device Node", "")
    filesystem = info.get("File System Personality", "")
    if volume_uuid.casefold() != EXPECTED_VOLUME_UUID.casefold():
        raise SystemExit(
            f"BLOCKED: volume UUID {volume_uuid!r} is not {EXPECTED_VOLUME_UUID}"
        )
    if partition_uuid and partition_uuid.casefold() != EXPECTED_PARTITION_UUID.casefold():
        raise SystemExit(
            f"BLOCKED: partition UUID {partition_uuid!r} is not {EXPECTED_PARTITION_UUID}"
        )
    if device and device != EXPECTED_DEVICE:
        print(f"warning: device node is {device}, recorded {EXPECTED_DEVICE}", file=sys.stderr)
    if "HFS" not in filesystem and "Journaled HFS" not in filesystem:
        raise SystemExit(f"BLOCKED: unexpected filesystem {filesystem!r}")
    return {
        "volume_uuid": volume_uuid,
        "partition_uuid": partition_uuid,
        "device_node": device,
        "filesystem": filesystem,
        "mount_point": info.get("Mount Point", str(mount)),
        "volume_name": info.get("Volume Name", ""),
        "disk_size": info.get("Disk Size", ""),
        "volume_free_space": info.get("Volume Free Space", ""),
        "protocol": info.get("Protocol", ""),
        "device_model": info.get("Device / Media Name", ""),
    }


def ensure_layout() -> None:
    for relative in (
        "raw/copernicus-dem-glo30",
        "raw/esa-worldcover",
        "raw/worldcover",
        "raw/hydrorivers",
        "raw/cod-ab-bgd",
        "processed/terrain",
        "scratch/gdal",
        "scratch/terrain",
        "manifests",
        "migration-reports",
        "backups/staging",
    ):
        (DEST_ROOT / relative).mkdir(parents=True, exist_ok=True)


def rsync_tree(name: str) -> None:
    source = SRC_DATA / name
    dest = DEST_ROOT / name
    staging = STAGING / name
    staging.mkdir(parents=True, exist_ok=True)
    if not source.is_dir():
        raise SystemExit(f"missing source tree {source}")
    cmd = [
        "rsync",
        "-a",
        "--partial",
        "--stats",
        "--exclude",
        ".DS_Store",
        f"{source}/",
        f"{dest}/",
    ]
    print(" ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def classify(relative: str) -> str:
    if relative.startswith("raw/"):
        return "immutable_source"
    if relative.startswith("manifests/"):
        return "immutable_source"
    if relative.startswith("processed/"):
        return "derived"
    return "other"


def inventory_files() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for tree in TREES:
        source_root = SRC_DATA / tree
        for path in sorted(p for p in source_root.rglob("*") if p.is_file()):
            if path.name == ".DS_Store":
                continue
            rel = path.relative_to(SRC_DATA).as_posix()
            dest = DEST_ROOT / rel
            size = path.stat().st_size
            row: dict[str, object] = {
                "source_path": str(path),
                "destination_path": str(dest),
                "relative_path": rel,
                "size_bytes": size,
                "classification": classify(rel),
                "copy_status": "copied" if dest.is_file() else "missing",
                "verification_status": "pending",
            }
            if dest.is_file() and dest.stat().st_size != size:
                row["verification_status"] = "size_mismatch"
                row["destination_size_bytes"] = dest.stat().st_size
            rows.append(row)
    return rows


def verify_checksums(rows: list[dict[str, object]]) -> None:
    for row in rows:
        rel = str(row["relative_path"])
        if row["classification"] != "immutable_source":
            if row["copy_status"] == "copied" and row["verification_status"] == "pending":
                row["verification_status"] = "size_matched"
            continue
        source = Path(str(row["source_path"]))
        dest = Path(str(row["destination_path"]))
        if not dest.is_file():
            row["verification_status"] = "missing"
            continue
        source_digest = sha256_file(source)
        dest_digest = sha256_file(dest)
        row["sha256_source"] = source_digest
        row["sha256_destination"] = dest_digest
        row["verification_status"] = "sha256_matched" if source_digest == dest_digest else "sha256_mismatch"


def write_identity(volume: dict[str, str]) -> Path:
    payload = {
        "volume_uuid": volume["volume_uuid"],
        "partition_uuid": volume["partition_uuid"],
        "device_node": volume["device_node"],
        "filesystem": volume["filesystem"],
        "mount_point": volume["mount_point"],
        "volume_name": volume["volume_name"],
        "protocol": volume["protocol"],
        "device_model": volume["device_model"],
        "data_root": str(DEST_ROOT),
        "created_at": datetime.now(UTC).isoformat(),
        "project": "Bangladesh National Agricultural Digital Twin",
        "note": "Fail closed if this file is missing or the UUID does not match DATA_VOLUME_UUID.",
    }
    dest = DEST_ROOT / ".volume-identity.json"
    dest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return dest


def main() -> int:
    started = time.perf_counter()
    volume = verify_volume()
    print(json.dumps({"volume": volume}, indent=2), flush=True)
    DEST_ROOT.mkdir(parents=True, exist_ok=True)
    ensure_layout()
    write_identity(volume)
    for tree in TREES:
        rsync_tree(tree)
    rows = inventory_files()
    verify_checksums(rows)
    mismatches = [r for r in rows if str(r["verification_status"]).endswith("mismatch") or r["copy_status"] != "copied"]
    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "repository": str(REPO),
        "source_data": str(SRC_DATA),
        "destination_root": str(DEST_ROOT),
        "volume": volume,
        "files": len(rows),
        "bytes_source": sum(int(r["size_bytes"]) for r in rows),
        "bytes_destination": sum(
            Path(str(r["destination_path"])).stat().st_size
            for r in rows
            if Path(str(r["destination_path"])).is_file()
        ),
        "sha256_matched": sum(1 for r in rows if r["verification_status"] == "sha256_matched"),
        "size_matched": sum(1 for r in rows if r["verification_status"] == "size_matched"),
        "failures": mismatches,
        "elapsed_s": round(time.perf_counter() - started, 3),
        "inventory": rows,
        "originals_deleted": False,
    }
    dest = DEST_ROOT / "migration-reports" / "phase-a-d-inventory.json"
    dest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    repo_copy = REPO / "data" / "migration-reports"
    repo_copy.mkdir(parents=True, exist_ok=True)
    (repo_copy / "phase-a-d-inventory.json").write_text(dest.read_text(encoding="utf-8"), encoding="utf-8")
    print(json.dumps({k: report[k] for k in report if k != "inventory"}, indent=2))
    if mismatches:
        print(f"BLOCKED: {len(mismatches)} files failed copy or verification", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
