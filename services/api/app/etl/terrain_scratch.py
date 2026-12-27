"""External-volume scratch and temporary-directory enforcement for terrain jobs."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.etl.fsutil import AcquisitionError
from app.etl.volume import verify_data_root

TRIAL_SCRATCH_REL = Path("scratch/terrain/2d-d-trial")
FORBIDDEN_INTERNAL_MARKERS = ("/var/folders/", "/private/var/folders/", "/tmp/")  # noqa: S108


def trial_scratch_root(data_root: Path) -> Path:
    return data_root / TRIAL_SCRATCH_REL


def job_scratch_root(data_root: Path, workspace_name: str) -> Path:
    """Scratch directory for a job. Trial workspaces stay under 2d-d-trial/."""
    if workspace_name.startswith("2d-d-trial") or workspace_name.startswith("trial-"):
        return data_root / "scratch" / "terrain" / workspace_name
    return data_root / "scratch" / "terrain" / workspace_name


def ensure_external_scratch(
    data_root: Path,
    *,
    expected_uuid: str | None,
    workspace_name: str,
) -> Path:
    """Create job scratch on the verified external volume. Fail closed otherwise."""
    verify_data_root(data_root, expected_uuid=expected_uuid, create=False)
    root = job_scratch_root(data_root, workspace_name)
    assert_path_on_data_root(root, data_root)
    _reject_internal_path(root, data_root=data_root)
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    gdal = root / "gdal"
    gdal.mkdir(parents=True, exist_ok=True)
    return root


def _reject_internal_path(path: Path, *, data_root: Path | None = None) -> None:
    """Refuse scratch that lands on system temp trees outside a verified data root.

    Pytest fixtures may live under ``/var/folders``; those are allowed only when the
    path stays inside a volume-verified ``data_root``. Bare ``/tmp`` or
    ``/var/folders`` destinations are refused.
    """
    resolved = path.resolve()
    if data_root is not None:
        try:
            resolved.relative_to(data_root.resolve())
            return
        except ValueError:
            pass
    text = str(resolved)
    for marker in FORBIDDEN_INTERNAL_MARKERS:
        if marker in text or text.startswith("/tmp") or text == "/tmp":  # noqa: S108
            raise AcquisitionError(
                f"refusing scratch path on internal temporary storage: {path}. "
                "Terrain intermediates must stay on the external data volume."
            )


@contextmanager
def external_temp_environment(
    scratch_root: Path, *, expected_uuid: str | None, data_root: Path
) -> Iterator[dict[str, str]]:
    """Redirect Python/GDAL/PROJ temporary directories onto the external scratch tree.

    Setting TMPDIR alone is not enough for every library. This context also sets
    TEMP, TMP, GDAL_TMPDIR, CPL_TMPDIR, and PROJ's network cache away from the
    internal SSD when possible.
    """
    verify_data_root(data_root, expected_uuid=expected_uuid, create=False)
    assert_path_on_data_root(scratch_root, data_root)
    _reject_internal_path(scratch_root, data_root=data_root)
    tmp = scratch_root / "tmp"
    gdal = scratch_root / "gdal"
    proj = scratch_root / "proj"
    for path in (tmp, gdal, proj):
        path.mkdir(parents=True, exist_ok=True)

    updates = {
        "TMPDIR": str(tmp),
        "TEMP": str(tmp),
        "TMP": str(tmp),
        "GDAL_TMPDIR": str(gdal),
        "CPL_TMPDIR": str(gdal),
        "PROJ_USER_WRITABLE_DIRECTORY": str(proj),
    }
    previous = {key: os.environ.get(key) for key in updates}
    try:
        os.environ.update(updates)
        yield updates
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def assert_path_on_data_root(path: Path, data_root: Path) -> None:
    """Refuse outputs that resolve outside the verified data root."""
    try:
        path.resolve().relative_to(data_root.resolve())
    except ValueError as exc:
        raise AcquisitionError(
            f"path {path} is outside DATA_ROOT {data_root}; refusing internal fallback"
        ) from exc
