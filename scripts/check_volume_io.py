#!/usr/bin/env python3
"""Bounded read/write and latency checks on the geospatial volume.

Writes only under scratch/gdal/io-probe. Does not modify raw or processed datasets.
Stops if any operation exceeds the latency budget (likely a stalled USB disk).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

EXPECTED_VOLUME_UUID = "EEE2F25F-3236-361A-B097-6FFF7AF72E97"
DATA_ROOT = Path("/Volumes/2TB/Bangladesh-Digital-Twin")
PROBE_DIR = DATA_ROOT / "scratch" / "gdal" / "io-probe"
PROBE_FILE = PROBE_DIR / "bounded-write.bin"
READ_SAMPLE = DATA_ROOT / "raw" / "copernicus-dem-glo30" / "tiles" / "SHA256SUMS"
WRITE_BYTES = 32 * 1024 * 1024
OP_BUDGET_S = 30.0
LIST_BUDGET_S = 45.0


class IoStall(Exception):
    pass


def timed(name: str, budget: float, fn):
    started = time.perf_counter()
    try:
        result = fn()
    except Exception:
        elapsed = time.perf_counter() - started
        raise IoStall(f"{name} failed after {elapsed:.3f}s") from None
    elapsed = time.perf_counter() - started
    if elapsed > budget:
        raise IoStall(f"{name} took {elapsed:.3f}s (budget {budget:.1f}s)")
    return elapsed, result


def diskutil_uuid() -> str:
    proc = subprocess.run(
        ["diskutil", "info", "/Volumes/2TB"],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    for line in proc.stdout.splitlines():
        if line.strip().startswith("Volume UUID:"):
            return line.split(":", 1)[1].strip()
    raise IoStall("diskutil did not report a Volume UUID")


def kernel_disk_errors() -> list[str]:
    proc = subprocess.run(
        [
            "log",
            "show",
            "--last",
            "2h",
            "--style",
            "compact",
            "--predicate",
            'eventMessage CONTAINS[c] "disk6" OR eventMessage CONTAINS[c] "I/O error" OR eventMessage CONTAINS[c] "USBMSC"',
        ],
        capture_output=True,
        text=True,
        timeout=25,
    )
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    interesting = [
        ln
        for ln in lines
        if any(
            token in ln.lower()
            for token in ("i/o error", "medium error", "reset", "stalled", "not responding")
        )
    ]
    return interesting[-20:]


def main() -> int:
    report: dict[str, object] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "data_root": str(DATA_ROOT),
        "write_bytes": WRITE_BYTES,
        "op_budget_s": OP_BUDGET_S,
        "dataset_files_modified": False,
    }
    try:
        elapsed, uuid = timed("diskutil_info", 20, diskutil_uuid)
        report["diskutil_s"] = round(elapsed, 3)
        report["volume_uuid"] = uuid
        if uuid.casefold() != EXPECTED_VOLUME_UUID.casefold():
            raise IoStall(f"volume UUID {uuid} is not {EXPECTED_VOLUME_UUID}")

        identity = json.loads((DATA_ROOT / ".volume-identity.json").read_text(encoding="utf-8"))
        report["identity_uuid"] = identity.get("volume_uuid")
        if str(identity.get("volume_uuid", "")).casefold() != EXPECTED_VOLUME_UUID.casefold():
            raise IoStall("identity file does not match the expected volume")

        def mkdir_probe() -> None:
            PROBE_DIR.mkdir(parents=True, exist_ok=True)

        elapsed, _ = timed("mkdir_probe", OP_BUDGET_S, mkdir_probe)
        report["mkdir_s"] = round(elapsed, 3)

        payload = hashlib.sha256(b"bdtwin-io-probe").digest() * (WRITE_BYTES // 32)
        payload = payload[:WRITE_BYTES]
        expected = hashlib.sha256(payload).hexdigest()

        def write_probe() -> None:
            PROBE_FILE.write_bytes(payload)

        elapsed, _ = timed("write_32mib", OP_BUDGET_S, write_probe)
        report["write_s"] = round(elapsed, 3)
        report["write_mib_s"] = round((WRITE_BYTES / 1024**2) / elapsed, 2)

        def read_probe() -> str:
            return hashlib.sha256(PROBE_FILE.read_bytes()).hexdigest()

        elapsed, digest = timed("read_32mib", OP_BUDGET_S, read_probe)
        report["read_s"] = round(elapsed, 3)
        report["read_mib_s"] = round((WRITE_BYTES / 1024**2) / elapsed, 2)
        report["probe_sha256_ok"] = digest == expected
        if digest != expected:
            raise IoStall("probe file SHA-256 mismatch")

        def read_dataset_sample() -> int:
            return READ_SAMPLE.stat().st_size + len(READ_SAMPLE.read_bytes())

        elapsed, _ = timed("read_dataset_sample", OP_BUDGET_S, read_dataset_sample)
        report["dataset_sample_read_s"] = round(elapsed, 3)

        def list_scratch() -> int:
            return len(list(PROBE_DIR.iterdir()))

        elapsed, count = timed("list_probe_dir", LIST_BUDGET_S, list_scratch)
        report["list_probe_s"] = round(elapsed, 3)
        report["probe_entries"] = count

        PROBE_FILE.unlink(missing_ok=True)
        report["probe_removed"] = True
        report["kernel_io_errors"] = kernel_disk_errors()
        report["status"] = "ok"
    except (IoStall, OSError, TimeoutError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        report["status"] = "stalled"
        report["error"] = str(exc)
        print(json.dumps(report, indent=2), flush=True)
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2

    dest = DATA_ROOT / "migration-reports" / "volume-io-check.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
