"""Controlled one-cell Copernicus DEM acquisition (national catalogue authoritative)."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Protocol, Self

import httpx

from app.config import Settings
from app.etl.copernicus import DOWNLOAD_URL, USER_AGENT, request_access_token
from app.etl.fsutil import AcquisitionError, assert_space, blake3_file, md5_file
from app.etl.national_catalogue import cell_record
from app.etl.terrain_config import (
    TerrainJobConfig,
    expected_archive_path,
    trial_config_for_cell,
)
from app.etl.terrain_preflight import credentials_configured, run_preflight
from app.etl.terrain_scratch import (
    assert_path_on_data_root,
    ensure_external_scratch,
    external_temp_environment,
)
from app.etl.terrain_verify import verify_cell_archive
from app.etl.volume import verify_data_root

GRID_ID_RE = re.compile(r"^(?:N|S)\d{2}_(?:E|W)\d{3}$")
PRODUCT_ID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
MAX_DOWNLOAD_ATTEMPTS = 3
DOWNLOAD_TIMEOUT = httpx.Timeout(30.0, read=600.0, write=60.0, connect=30.0)
CHUNK = 1024 * 1024


def _redact(text: str) -> str:
    """Strip credential-like tokens from operator-facing messages."""
    redacted = re.sub(
        r"(?i)(password|passwd|pwd|token|access_token|refresh_token|authorization)"
        r"([\"'=\s:]+)[^\s\"']+",
        r"\1\2[REDACTED]",
        text,
    )
    redacted = re.sub(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", "Bearer [REDACTED]", redacted)
    return redacted


def validate_grid_id(grid_id: str) -> str:
    if not isinstance(grid_id, str) or not GRID_ID_RE.fullmatch(grid_id):
        raise AcquisitionError(f"invalid cell identifier {grid_id!r}; expected e.g. N20_E092")
    if ".." in grid_id or "/" in grid_id or "\\" in grid_id:
        raise AcquisitionError(f"refusing path-like cell identifier {grid_id!r}")
    return grid_id


def resolve_authoritative_cell(
    data_root: Path,
    grid_id: str,
    *,
    expected_product_id: str | None = None,
    expected_edition: str = "2024_1",
) -> dict[str, Any]:
    """Load catalogue row and refuse product-id substitution."""
    grid_id = validate_grid_id(grid_id)
    row = cell_record(data_root, grid_id)
    product_id = str(row.get("product_id") or "")
    edition = str(row.get("edition") or "")
    content_length = int(row.get("content_length") or 0)
    checksums = row.get("checksums") or {}
    md5 = str(checksums.get("md5") or "")
    blake3 = checksums.get("blake3")
    if not product_id or not PRODUCT_ID_RE.fullmatch(product_id):
        raise AcquisitionError(f"catalogue product_id missing or malformed for {grid_id}")
    if edition != expected_edition:
        raise AcquisitionError(
            f"catalogue edition for {grid_id} is {edition!r}, expected {expected_edition!r}"
        )
    if content_length <= 0:
        raise AcquisitionError(f"catalogue content_length missing for {grid_id}")
    if not md5 or not re.fullmatch(r"[0-9a-f]{32}", md5):
        raise AcquisitionError(f"catalogue md5 missing or incomplete for {grid_id}")
    if blake3 is not None and not re.fullmatch(r"[0-9a-f]{64}", str(blake3)):
        raise AcquisitionError(f"catalogue blake3 incomplete for {grid_id}")
    if expected_product_id and product_id != expected_product_id:
        raise AcquisitionError(
            f"refusing product id substitution for {grid_id}: catalogue has {product_id}, "
            f"caller requested {expected_product_id}"
        )
    return dict(row)


def _download_url_for_product(product_id: str) -> str:
    if not PRODUCT_ID_RE.fullmatch(product_id):
        raise AcquisitionError("refusing download for malformed product id")
    # Only the official CDSE download template is allowed — never an arbitrary URL.
    return DOWNLOAD_URL.format(id=product_id)


CONTENT_RANGE_RE = re.compile(
    r"^bytes\s+(?P<start>\d+)-(?P<end>\d+)/(?P<total>\d+|\*)$", re.IGNORECASE
)


def _supports_range(headers: httpx.Headers) -> bool:
    accept = (headers.get("accept-ranges") or "").strip().lower()
    return accept == "bytes"


def parse_content_range(header: str) -> tuple[int, int, int | None]:
    """Parse ``Content-Range: bytes start-end/total``. Total may be ``*`` (unknown)."""
    match = CONTENT_RANGE_RE.fullmatch((header or "").strip())
    if not match:
        raise AcquisitionError(
            f"invalid or missing Content-Range {header!r}; refusing unsafe resume"
        )
    start = int(match.group("start"))
    end = int(match.group("end"))
    total_raw = match.group("total")
    total = None if total_raw == "*" else int(total_raw)
    if end < start:
        raise AcquisitionError(f"Content-Range end {end} < start {start}")
    return start, end, total


def validate_resume_content_range(
    header: str,
    *,
    resume_from: int,
    expected_size: int,
) -> tuple[int, int, int | None]:
    """Ensure a 206 response matches the requested offset and catalogue length."""
    start, end, total = parse_content_range(header)
    if start != resume_from:
        raise AcquisitionError(
            f"Content-Range start {start} != requested offset {resume_from}; "
            "refusing to append incompatible data"
        )
    if total is not None and total != expected_size:
        raise AcquisitionError(
            f"Content-Range total {total} != catalogue size {expected_size}; "
            "remote entity changed or mismatched — refusing resume"
        )
    if total is None:
        # Unknown total is not enough to prove identity against the catalogue length.
        raise AcquisitionError(
            "Content-Range total is unknown (*); refusing resume — restart from byte zero"
        )
    return start, end, total


class _StreamResponseLike(Protocol):
    status_code: int
    headers: httpx.Headers

    def iter_bytes(self, chunk_size: int | None = None) -> Iterator[bytes]: ...


class _DownloadClientLike(Protocol):
    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc_value: BaseException | None = None,
        traceback: TracebackType | None = None,
        /,
    ) -> Any: ...

    def head(self, url: str) -> httpx.Response: ...

    def stream(
        self, method: str, url: str, *, headers: Any = None
    ) -> AbstractContextManager[Any]: ...


def _write_response_body(response: _StreamResponseLike, part: Path, *, start_size: int) -> int:
    mode = "ab" if start_size > 0 else "wb"
    written = start_size
    with part.open(mode) as fh:
        for chunk in response.iter_bytes(CHUNK):
            fh.write(chunk)
            written += len(chunk)
    return written


def _full_download_to_part(
    client: _DownloadClientLike,
    url: str,
    part: Path,
    *,
    expected_size: int,
) -> None:
    part.unlink(missing_ok=True)
    with client.stream("GET", url) as response:
        if response.status_code in {401, 403}:
            raise AcquisitionError(
                f"CDSE refused download (HTTP {response.status_code}); "
                "credentials/CCM may be insufficient. Secrets are not logged."
            )
        if response.status_code != 200:
            if response.status_code >= 400:
                raise AcquisitionError(_redact(f"CDSE download HTTP {response.status_code}"))
            raise AcquisitionError(
                f"CDSE download returned HTTP {response.status_code}; expected 200 for full GET"
            )
        written = _write_response_body(response, part, start_size=0)
        if written != expected_size:
            part.unlink(missing_ok=True)
            raise AcquisitionError(f"download size {written} != expected {expected_size}")


def _stream_to_part(
    client: _DownloadClientLike,
    url: str,
    part: Path,
    *,
    expected_size: int,
    resume_from: int,
) -> None:
    """Download into ``.part``. Resume only on validated HTTP 206; otherwise restart at 0."""
    if resume_from > 0:
        with client.stream("GET", url, headers={"Range": f"bytes={resume_from}-"}) as response:
            if response.status_code == 206:
                try:
                    validate_resume_content_range(
                        response.headers.get("content-range") or "",
                        resume_from=resume_from,
                        expected_size=expected_size,
                    )
                except AcquisitionError:
                    # Unsafe or mismatched resume — discard partial and restart cleanly.
                    part.unlink(missing_ok=True)
                    # Fall through after exiting this with-block.
                else:
                    written = _write_response_body(response, part, start_size=resume_from)
                    if written != expected_size:
                        part.unlink(missing_ok=True)
                        raise AcquisitionError(
                            f"download size {written} != expected {expected_size}"
                        )
                    return
            elif response.status_code == 200:
                # Server ignored Range — do not append; restart from byte zero.
                part.unlink(missing_ok=True)
            elif response.status_code in {401, 403}:
                raise AcquisitionError(
                    f"CDSE refused download (HTTP {response.status_code}); "
                    "credentials/CCM may be insufficient. Secrets are not logged."
                )
            else:
                part.unlink(missing_ok=True)
                if response.status_code >= 400:
                    raise AcquisitionError(
                        _redact(f"CDSE range download HTTP {response.status_code}")
                    )

    _full_download_to_part(client, url, part, expected_size=expected_size)


def _write_provenance(
    data_root: Path,
    *,
    grid_id: str,
    row: dict[str, Any],
    archive: Path,
    reused: bool,
    verification: dict[str, Any],
) -> Path:
    dest = (
        data_root
        / "raw"
        / "copernicus-dem-glo30"
        / "evidence"
        / "acquisitions"
        / f"{grid_id}_{row.get('edition')}.json"
    )
    assert_path_on_data_root(dest, data_root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "bdtwin.terrain_acquisition.v1",
        "recorded_at": datetime.now(UTC).isoformat(),
        "grid_id": grid_id,
        "product_id": row.get("product_id"),
        "edition": row.get("edition"),
        "content_length": row.get("content_length"),
        "checksums": row.get("checksums"),
        "archive": str(archive.relative_to(data_root)),
        "reused_existing_verified": reused,
        "download_url_template": DOWNLOAD_URL,
        "verification": verification,
        "note": "Credentials and access tokens are never stored in provenance.",
    }
    # Fail closed if anything secret-shaped slipped in.
    blob = json.dumps(payload, indent=2)
    if any(k in blob.lower() for k in ("password", "access_token", "bearer ")):
        raise AcquisitionError("refusing to write provenance that appears to contain secrets")
    dest.write_text(blob + "\n", encoding="utf-8")
    return dest


def acquire_one_cell(
    data_root: Path,
    settings: Settings,
    grid_id: str,
    *,
    expected_product_id: str | None = None,
    limited_trial_approved: bool = False,
    http_client_factory: Callable[[str], _DownloadClientLike] | None = None,
    token_provider: Callable[[Settings], str] | None = None,
) -> dict[str, Any]:
    """Download exactly one catalogue cell onto the external volume.

    Never downloads neighboring cells. Never overwrites a verified archive.
    Never accepts an arbitrary download URL.
    """
    grid_id = validate_grid_id(grid_id)
    verify_data_root(data_root, expected_uuid=settings.data_volume_uuid, create=False)
    row = resolve_authoritative_cell(data_root, grid_id, expected_product_id=expected_product_id)
    config = trial_config_for_cell(data_root, grid_id)
    if config.product_ids[0] != row["product_id"]:
        raise AcquisitionError("job config product id diverged from catalogue; refusing")

    if not credentials_configured(settings):
        raise AcquisitionError(
            "CDSE_USERNAME and CDSE_PASSWORD are not configured; acquisition blocked"
        )

    report = run_preflight(
        data_root,
        settings,
        config,
        limited_trial_approved=limited_trial_approved,
        operation="acquire",
    )
    if report.status == "BLOCKED":
        raise AcquisitionError(
            "acquisition preflight BLOCKED: " + "; ".join(report.reasons or ["unknown"])
        )

    archive = expected_archive_path(data_root, grid_id)
    assert_path_on_data_root(archive, data_root)
    tiles = archive.parent
    tiles.mkdir(parents=True, exist_ok=True)
    part = Path(str(archive) + ".part")
    assert_path_on_data_root(part, data_root)

    if archive.is_file():
        existing = verify_cell_archive(data_root, grid_id, expected_uuid=settings.data_volume_uuid)
        if existing.status == "PASS":
            provenance = _write_provenance(
                data_root,
                grid_id=grid_id,
                row=row,
                archive=archive,
                reused=True,
                verification=existing.as_dict(),
            )
            return {
                "status": "reused",
                "grid_id": grid_id,
                "product_id": row["product_id"],
                "archive": str(archive),
                "bytes": archive.stat().st_size,
                "verification": existing.as_dict(),
                "provenance": str(provenance),
                "preflight": report.as_dict(),
            }
        raise AcquisitionError(
            f"existing archive at {archive} failed verification "
            f"({'; '.join(existing.reasons)}); refusing overwrite of non-verified file. "
            "Move it aside manually if a clean re-download is required."
        )

    expected_size = int(row["content_length"])
    assert_space(tiles, expected_size)

    scratch = ensure_external_scratch(
        data_root,
        expected_uuid=settings.data_volume_uuid,
        workspace_name=config.workspace_name,
    )
    product_id = str(row["product_id"])
    url = _download_url_for_product(product_id)
    get_token = token_provider or request_access_token

    last_error: Exception | None = None
    with external_temp_environment(
        scratch, expected_uuid=settings.data_volume_uuid, data_root=data_root
    ):
        for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
            try:
                token = get_token(settings)
                if not isinstance(token, str) or not token:
                    raise AcquisitionError("CDSE token provider returned an empty token")
                # Never log the token.
                factory = http_client_factory or (
                    lambda tok: httpx.Client(
                        follow_redirects=True,
                        timeout=DOWNLOAD_TIMEOUT,
                        headers={
                            "Authorization": f"Bearer {tok}",
                            "User-Agent": USER_AGENT,
                        },
                    )
                )
                resume_from = part.stat().st_size if part.is_file() else 0
                if resume_from > expected_size:
                    part.unlink(missing_ok=True)
                    resume_from = 0
                with factory(token) as client:
                    # Probe range support + remote length only when a partial exists.
                    if resume_from > 0:
                        head = client.head(url)
                        head_len = head.headers.get("content-length")
                        length_ok = True
                        if head_len and head_len.isdigit() and int(head_len) != expected_size:
                            length_ok = False
                        if (
                            head.status_code >= 400
                            or not _supports_range(head.headers)
                            or not length_ok
                        ):
                            # Changed remote entity or no safe resume — restart from zero.
                            part.unlink(missing_ok=True)
                            resume_from = 0
                    _stream_to_part(
                        client,
                        url,
                        part,
                        expected_size=expected_size,
                        resume_from=resume_from,
                    )
                break
            except (AcquisitionError, httpx.HTTPError, OSError) as exc:
                last_error = AcquisitionError(_redact(str(exc)))
                # Corrupt partial: delete and retry from scratch (bounded).
                if attempt >= MAX_DOWNLOAD_ATTEMPTS:
                    raise last_error from exc
                if isinstance(exc, httpx.HTTPError) or "size" in str(exc).lower():
                    part.unlink(missing_ok=True)
                continue
        else:  # pragma: no cover
            raise AcquisitionError(_redact(str(last_error or "download failed")))

        # Integrity before promote.
        actual_size = part.stat().st_size
        if actual_size != expected_size:
            part.unlink(missing_ok=True)
            raise AcquisitionError(
                f"partial size {actual_size} != expected {expected_size}; not finalized"
            )
        actual_md5 = md5_file(part)
        expected_md5 = str((row.get("checksums") or {}).get("md5"))
        if actual_md5 != expected_md5:
            part.unlink(missing_ok=True)
            raise AcquisitionError(
                f"MD5 mismatch before finalize: got {actual_md5}, expected {expected_md5}"
            )
        expected_blake3 = (row.get("checksums") or {}).get("blake3")
        actual_blake3 = None
        if expected_blake3:
            actual_blake3 = blake3_file(part)
            if actual_blake3 != expected_blake3:
                part.unlink(missing_ok=True)
                raise AcquisitionError(
                    f"BLAKE3 mismatch before finalize: got {actual_blake3}, "
                    f"expected {expected_blake3}"
                )

        os.replace(part, archive)

    verification = verify_cell_archive(data_root, grid_id, expected_uuid=settings.data_volume_uuid)
    if verification.status != "PASS":
        # Leave the file for forensics but do not claim success.
        raise AcquisitionError(
            "archive failed post-download verification: " + "; ".join(verification.reasons)
        )
    provenance = _write_provenance(
        data_root,
        grid_id=grid_id,
        row=row,
        archive=archive,
        reused=False,
        verification=verification.as_dict(),
    )
    return {
        "status": "acquired",
        "grid_id": grid_id,
        "product_id": product_id,
        "archive": str(archive),
        "bytes": archive.stat().st_size,
        "md5": verification.md5,
        "blake3": verification.blake3,
        "sha256": verification.details.get("sha256_of_archive"),
        "verification": verification.as_dict(),
        "provenance": str(provenance),
        "preflight": report.as_dict(),
        "job_config": config.as_dict() if isinstance(config, TerrainJobConfig) else None,
    }
