"""Checksums and processing-code identity for reproducible run manifests."""

import hashlib
from functools import lru_cache
from pathlib import Path

_PROCESSING_MODULES = (
    "etl/boundaries.py",
    "etl/manifest.py",
    "etl/worldcover.py",
    "etl/hydrorivers.py",
    "etl/overlays.py",
    "geo/qa.py",
)
_APP_ROOT = Path(__file__).resolve().parents[1]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(chunk):
            digest.update(block)
    return digest.hexdigest()


@lru_cache
def processing_code_version(modules: tuple[str, ...] = _PROCESSING_MODULES) -> str:
    """Identity of the processing code: a hash of the pipeline source files.

    The repository has no commits yet, so a git SHA is not available; hashing the modules that
    determine the output gives the same guarantee (same code ⇒ same identifier).
    """
    digest = hashlib.sha256()
    for rel in modules:
        path = _APP_ROOT / rel
        if path.is_file():
            digest.update(rel.encode())
            digest.update(path.read_bytes())
    return f"src-sha256:{digest.hexdigest()[:16]}"
