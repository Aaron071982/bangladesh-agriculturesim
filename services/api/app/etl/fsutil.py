"""Filesystem helpers for reproducible spatial acquisition.

Never deletes unrelated files. Large downloads are refused when free space cannot cover
the request plus a 2 GiB operating reserve.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import httpx

RESERVE_BYTES = 2 * 1024**3
CHUNK = 1024 * 1024


class AcquisitionError(Exception):
    """A download, checksum or storage check failed."""


class PathContainmentError(AcquisitionError):
    """A dataset key or path does not stay inside the approved data root."""


_DRIVE_PREFIX = re.compile(r"^[A-Za-z]:")
# Compose bind-mounts the external data root at this container path. A stored key
# may use that prefix; every other absolute path is rejected.
_CONTAINER_DATA_PREFIX = ("/", "data")


def relative_to_root(path: Path, root: Path) -> str:
    """Return `path` relative to `root`. Fail closed when the file is outside."""
    if not root.is_dir():
        raise PathContainmentError(f"data root is not available: {root}")
    resolved = path.resolve()
    root_resolved = root.resolve()
    try:
        return str(resolved.relative_to(root_resolved))
    except ValueError as exc:
        raise PathContainmentError(f"{path} is outside the data root") from exc


def _relative_key(key: str) -> PurePosixPath:
    """Normalize a stored dataset key to a relative POSIX path, or reject it."""
    if not isinstance(key, str) or key.strip() == "":
        raise PathContainmentError("dataset key is empty")
    if key != key.strip() or "\x00" in key or "\\" in key or _DRIVE_PREFIX.match(key):
        raise PathContainmentError("dataset key is malformed")
    posix = PurePosixPath(key)
    if posix.is_absolute():
        parts = posix.parts
        if parts[:2] != _CONTAINER_DATA_PREFIX:
            raise PathContainmentError("absolute dataset key is not under the data root")
        posix = PurePosixPath(*parts[2:]) if len(parts) > 2 else PurePosixPath(".")
    if any(part == ".." for part in posix.parts):
        raise PathContainmentError("dataset key contains a parent-directory component")
    return posix


def _within(path: Path, root_real: Path) -> bool:
    """True when `path` is `root_real` or a child of it. Not a string-prefix test."""
    try:
        path.relative_to(root_real)
    except ValueError:
        return False
    return True


def _root_real(root: Path) -> Path:
    if not root.is_dir():
        raise PathContainmentError(f"data root is not available: {root}")
    try:
        return root.resolve(strict=True)
    except OSError as exc:
        raise PathContainmentError(f"data root is not available: {root}") from exc


def resolve_data_path(key: str, root: Path) -> Path:
    """Resolve a stored dataset key to a canonical path inside `root`.

    Relative keys and container keys under `/data/` are accepted. Absolute paths,
    Windows separators, drive prefixes, NUL bytes, and `..` components are rejected.
    A symlink is followed only when its target exists and stays inside `root`.
    Broken symlinks and links that leave the root are rejected. A missing ordinary
    file is returned so the caller can treat it as absent; this function does not
    create directories and does not fall back to another disk.

    The check and a later open are not atomic. `read_contained_bytes` refuses to
    follow a symlink at the moment of open (`O_NOFOLLOW`). Replacing a parent
    directory between the check and the open is a remaining local TOCTOU risk.
    """
    relative = _relative_key(key)
    root_real = _root_real(root)
    current = root_real
    parts = [part for part in relative.parts if part not in ("", ".")]
    for index, part in enumerate(parts):
        nxt = current / part
        last = index == len(parts) - 1
        if nxt.is_symlink():
            try:
                target = nxt.resolve(strict=True)
            except OSError as exc:
                raise PathContainmentError("broken symlink in dataset key") from exc
            if not _within(target, root_real):
                raise PathContainmentError("symlink escapes the data root")
            if not last and not target.is_dir():
                raise PathContainmentError("dataset key traverses a file")
            current = target
            continue
        if not nxt.exists():
            candidate = nxt.joinpath(*parts[index + 1 :])
            if not _within(candidate, root_real):
                raise PathContainmentError("dataset key escapes the data root")
            return candidate
        if not last and not nxt.is_dir():
            raise PathContainmentError("dataset key traverses a file")
        current = nxt
    if not _within(current, root_real):
        raise PathContainmentError("dataset key escapes the data root")
    return current


def contain_path(path: Path, root: Path) -> Path:
    """Contain an already-built filesystem path. Rejects symlink escapes."""
    root_real = _root_real(root)
    absolute = path if path.is_absolute() else root_real / path
    try:
        relative = absolute.resolve(strict=False).relative_to(root_real)
    except ValueError as exc:
        raise PathContainmentError("path escapes the data root") from exc
    return resolve_data_path(relative.as_posix(), root_real)


def read_contained_bytes(path: Path, root: Path) -> bytes:
    """Read a regular file inside `root`. The final open does not follow a symlink."""
    resolved = contain_path(path, root)
    if not resolved.is_file() or resolved.is_symlink():
        raise PathContainmentError("dataset file is missing")
    flags = os.O_RDONLY
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(resolved, flags | nofollow)
    except OSError as exc:
        raise PathContainmentError("refusing to follow a symlink") from exc
    try:
        opened = os.fstat(fd)
        current = resolved.stat()
        if opened.st_ino != current.st_ino or opened.st_dev != current.st_dev:
            raise PathContainmentError("dataset file changed while opening")
        chunks: list[bytes] = []
        while True:
            block = os.read(fd, CHUNK)
            if not block:
                break
            chunks.append(block)
        return b"".join(chunks)
    finally:
        os.close(fd)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            digest.update(chunk)
    return str(digest.hexdigest())


def md5_file(path: Path) -> str:
    """Catalogue MD5 for Copernicus zip packages. Not used as a security primitive."""
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            digest.update(chunk)
    return str(digest.hexdigest())


def blake3_file(path: Path) -> str:
    """Catalogue BLAKE3 for Copernicus zip packages when authoritative metadata exists."""
    try:
        from blake3 import blake3
    except ImportError as exc:  # pragma: no cover - dependency gate
        raise AcquisitionError(
            "blake3 package is required to verify catalogue BLAKE3 digests"
        ) from exc
    digest = blake3()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            digest.update(chunk)
    return str(digest.hexdigest())


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def existing_ancestor(path: Path) -> Path:
    """Nearest existing ancestor used for disk-usage probes. Does not create directories."""
    probe = path
    seen: set[Path] = set()
    while probe not in seen:
        seen.add(probe)
        if probe.exists():
            return probe
        if probe.parent == probe:
            break
        probe = probe.parent
    raise AcquisitionError(f"no existing filesystem ancestor for {path}")


def free_bytes(path: Path) -> int:
    """Free bytes on the filesystem that already contains `path` or its ancestor.

    Does not create `path`. Callers that require an external volume must verify that
    volume before using this function so a missing mount cannot resolve to the
    internal disk via `/Volumes`.
    """
    return shutil.disk_usage(existing_ancestor(path)).free


def assert_space(path: Path, needed: int, *, reserve: int = RESERVE_BYTES) -> None:
    free = free_bytes(path)
    if free < needed + reserve:
        raise AcquisitionError(
            f"insufficient disk at {path}: {free} bytes free, need {needed} plus "
            f"{reserve} reserve. Stopped without deleting other files."
        )


def write_checksums(directory: Path, files: list[Path]) -> Path:
    lines = [f"{sha256_file(p)}  {p.name}\n" for p in files]
    target = directory / "SHA256SUMS"
    target.write_text("".join(lines), encoding="utf-8")
    return target


def download_file(
    url: str,
    dest: Path,
    *,
    expected_sha256: str | None = None,
    timeout: float = 120.0,
) -> dict[str, object]:
    """Download `url` to `dest` unless a verified copy already exists.

    Originals are never overwritten when the existing file matches size or checksum.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0 and expected_sha256:
        actual = sha256_file(dest)
        if actual == expected_sha256:
            return {
                "path": str(dest),
                "reused": True,
                "bytes": dest.stat().st_size,
                "sha256": actual,
                "url": url,
            }
        raise AcquisitionError(
            f"{dest} exists but SHA-256 {actual} != {expected_sha256}; not overwritten"
        )
    with httpx.Client(follow_redirects=True, timeout=timeout) as client:
        head = client.head(url)
        if head.status_code >= 400:
            raise AcquisitionError(f"HEAD {url} failed with HTTP {head.status_code}")
        size_header = head.headers.get("content-length")
        expected_size = int(size_header) if size_header and size_header.isdigit() else None
        if (
            dest.exists()
            and dest.stat().st_size > 0
            and expected_size is not None
            and dest.stat().st_size == expected_size
        ):
            return {
                "path": str(dest),
                "reused": True,
                "bytes": dest.stat().st_size,
                "sha256": sha256_file(dest),
                "url": url,
            }
        if expected_size is not None:
            assert_space(dest.parent, expected_size)
        partial = dest.with_suffix(dest.suffix + ".partial")
        with client.stream("GET", url) as response:
            if response.status_code >= 400:
                raise AcquisitionError(f"GET {url} failed with HTTP {response.status_code}")
            with partial.open("wb") as fh:
                for chunk in response.iter_bytes(CHUNK):
                    fh.write(chunk)
        partial.replace(dest)
    actual = sha256_file(dest)
    if expected_sha256 and actual != expected_sha256:
        dest.unlink(missing_ok=True)
        raise AcquisitionError(f"checksum mismatch for {url}: got {actual}")
    return {
        "path": str(dest),
        "reused": False,
        "bytes": dest.stat().st_size,
        "sha256": actual,
        "url": url,
    }


def iter_lines(path: Path) -> Iterator[str]:
    yield from path.read_text(encoding="utf-8").splitlines()
