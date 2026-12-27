"""Stage 2D-D Step 1D: one-cell acquire / verify / process CLI (mocked; no real DEM)."""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Literal, Self
from unittest.mock import MagicMock

import httpx
import pytest
from blake3 import blake3

from app.cli import main
from app.config import Settings
from app.etl.fsutil import AcquisitionError
from app.etl.national_catalogue import (
    build_national_catalogue_document,
    national_catalogue_path,
    write_national_catalogue,
)
from app.etl.terrain_acquire import (
    _redact,
    _stream_to_part,
    acquire_one_cell,
    parse_content_range,
    resolve_authoritative_cell,
    validate_grid_id,
    validate_resume_content_range,
)
from app.etl.terrain_config import n20_e092_trial_config
from app.etl.terrain_preflight import run_preflight
from app.etl.terrain_process_cli import process_one_cell
from app.etl.terrain_verify import verify_cell_archive
from app.etl.volume import write_identity

VOLUME_UUID = "EEE2F25F-3236-361A-B097-6FFF7AF72E97"
N20_PRODUCT = "a5862ed5-2d5b-4b6a-bb80-b0520473c012"
DEM_NAME = "Copernicus_DSM_10_N20_00_E092_00_DEM.tif"


def _settings(**kwargs: object) -> Settings:
    base: dict[str, object] = {
        "database_url": "postgresql+psycopg://x:x@localhost:1/x",
        "data_volume_uuid": VOLUME_UUID,
        "cdse_username": None,
        "cdse_password": None,
    }
    base.update(kwargs)
    return Settings(**base)  # type: ignore[arg-type]


def _volume(tmp_path: Path, uuid: str = VOLUME_UUID) -> Path:
    root = tmp_path / "data"
    root.mkdir()
    write_identity(root, {"volume_uuid": uuid, "data_root": str(root), "note": "fixture"})
    return root


def _write_catalogue_with_digests(
    root: Path, *, grid_id: str, size: int, md5: str, blake3_hex: str
) -> None:
    path = national_catalogue_path(root)
    if path.is_file():
        document = json.loads(path.read_text(encoding="utf-8"))
    else:
        write_national_catalogue(root)
        document = json.loads(path.read_text(encoding="utf-8"))
    for cell in document["cells"]:
        if cell["grid_id"] == grid_id:
            cell["content_length"] = size
            cell["checksums"]["md5"] = md5
            cell["checksums"]["blake3"] = blake3_hex
            cell["dem_tif"] = DEM_NAME if grid_id == "N20_E092" else cell.get("dem_tif")
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


def _fixture_zip_bytes(dem_name: str = DEM_NAME, payload: bytes = b"fake-dem-bytes") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"PKG/{dem_name}", payload)
        zf.writestr("PKG/readme.txt", "fixture")
    return buf.getvalue()


def _install_n20_fixture(root: Path) -> tuple[Path, bytes]:
    raw = _fixture_zip_bytes()
    md5 = __import__("hashlib").md5(raw, usedforsecurity=False).hexdigest()
    b3 = blake3(raw).hexdigest()
    _write_catalogue_with_digests(root, grid_id="N20_E092", size=len(raw), md5=md5, blake3_hex=b3)
    geoid = root / "processed" / "terrain" / "geoid" / "us_nga_egm08_25.tif"
    geoid.parent.mkdir(parents=True)
    geoid.write_bytes(b"fake-geoid")
    return root / "raw" / "copernicus-dem-glo30" / "tiles" / "N20_E092.zip", raw


class _FakeStreamResponse:
    def __init__(self, status_code: int, body: bytes, headers: dict[str, str] | None = None):
        self.status_code = status_code
        self.headers = httpx.Headers(headers or {})
        self._body = body
        self._raised = False

    def iter_bytes(self, chunk_size: int | None = 1024) -> Iterator[bytes]:
        if self._raised:
            raise RuntimeError("already consumed")
        step = chunk_size or 1024
        view = memoryview(self._body)
        for i in range(0, len(view), step):
            yield bytes(view[i : i + step])

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> Literal[False]:
        return False


class _FakeClient:
    def __init__(
        self,
        *,
        body: bytes,
        fail_times: int = 0,
        accept_ranges: bool = True,
        auth_status: int = 200,
        interrupt_after: int | None = None,
        range_status: int = 206,
        content_range: str | None = None,
        head_content_length: int | None = None,
        head_accept_ranges: bool | None = None,
    ):
        self.body = body
        self.fail_times = fail_times
        self.accept_ranges = accept_ranges
        self.auth_status = auth_status
        self.interrupt_after = interrupt_after
        self.range_status = range_status
        self.content_range = content_range
        self.head_content_length = head_content_length
        self.head_accept_ranges = head_accept_ranges
        self.calls = 0
        self.requests: list[dict[str, Any]] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> Literal[False]:
        return False

    def head(self, url: str) -> httpx.Response:
        self.requests.append({"method": "HEAD", "url": url})
        accept = self.accept_ranges if self.head_accept_ranges is None else self.head_accept_ranges
        headers: dict[str, str] = {}
        if accept:
            headers["accept-ranges"] = "bytes"
        length = len(self.body) if self.head_content_length is None else self.head_content_length
        headers["content-length"] = str(length)
        return httpx.Response(200, headers=headers)

    def stream(
        self, method: str, url: str, headers: dict[str, str] | None = None
    ) -> _FakeStreamResponse:
        self.calls += 1
        self.requests.append({"method": method, "url": url, "headers": headers or {}})
        if self.auth_status in {401, 403}:
            return _FakeStreamResponse(self.auth_status, b"")
        if self.fail_times > 0:
            self.fail_times -= 1
            raise httpx.ConnectError("simulated network failure")
        range_hdr = (headers or {}).get("Range")
        if range_hdr and self.accept_ranges:
            start = int(range_hdr.split("=")[1].split("-")[0])
            if self.range_status == 200:
                return _FakeStreamResponse(200, self.body)
            end = len(self.body) - 1
            cr = self.content_range or f"bytes {start}-{end}/{len(self.body)}"
            return _FakeStreamResponse(self.range_status, self.body[start:], {"content-range": cr})
        body = self.body
        if self.interrupt_after is not None and self.interrupt_after >= 0:
            limit = self.interrupt_after

            class _Interrupt(_FakeStreamResponse):
                def iter_bytes(self, chunk_size: int | None = 1024) -> Iterator[bytes]:
                    yielded = 0
                    for chunk in super().iter_bytes(chunk_size):
                        yielded += len(chunk)
                        if yielded > limit:
                            raise httpx.ReadTimeout("simulated interrupt")
                        yield chunk

            interrupted = _Interrupt(200, body[: limit + 1024])
            # After interrupt path, next call should be full/resume.
            self.interrupt_after = None
            return interrupted
        return _FakeStreamResponse(200, body)


def test_validate_grid_id_and_path_traversal() -> None:
    assert validate_grid_id("N20_E092") == "N20_E092"
    with pytest.raises(AcquisitionError):
        validate_grid_id("../N20_E092")
    with pytest.raises(AcquisitionError):
        validate_grid_id("N20_E092/../../etc/passwd")
    with pytest.raises(AcquisitionError):
        validate_grid_id("unknown")


def test_unknown_cell_rejected(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    write_national_catalogue(root)
    with pytest.raises(AcquisitionError, match="not found"):
        resolve_authoritative_cell(root, "N99_E099")


def test_wrong_product_id_rejected(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    write_national_catalogue(root)
    with pytest.raises(AcquisitionError, match="substitution"):
        resolve_authoritative_cell(
            root, "N20_E092", expected_product_id="00000000-0000-0000-0000-000000000000"
        )


def test_missing_credentials_block_acquire(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    _install_n20_fixture(root)
    with pytest.raises(AcquisitionError, match="CDSE_USERNAME"):
        acquire_one_cell(root, _settings(), "N20_E092")


def test_acquire_preflight_blocks_on_swap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _volume(tmp_path)
    _install_n20_fixture(root)
    settings = _settings(cdse_username="user@example.com", cdse_password="secret-value")

    def _blocked(*args: object, **kwargs: object) -> Any:
        from app.etl.terrain_preflight import PreflightReport

        return PreflightReport(
            status="BLOCKED",
            reasons=["swap used ratio 0.99 exceeds max 0.75"],
            volume_uuid_ok=True,
            volume_uuid=VOLUME_UUID,
            data_root=str(root),
            external_free_bytes=10**12,
            internal_free_bytes=10**12,
            swap_total_bytes=10,
            swap_used_bytes=9,
            ram_available_bytes=10**9,
            expected_download_bytes=1,
            estimated_scratch_bytes=1,
            output_workspace="x",
            credentials_configured=True,
            geoid_present=True,
            peak_memory_known=False,
            limited_trial_approved=False,
            details={},
        )

    monkeypatch.setattr("app.etl.terrain_acquire.run_preflight", _blocked)
    with pytest.raises(AcquisitionError, match="preflight BLOCKED"):
        acquire_one_cell(root, settings, "N20_E092")


def test_wrong_volume_blocks_acquire(tmp_path: Path) -> None:
    root = _volume(tmp_path, uuid="00000000-0000-0000-0000-000000000000")
    write_national_catalogue(root)
    with pytest.raises(AcquisitionError, match="volume"):
        acquire_one_cell(
            root,
            _settings(cdse_username="u", cdse_password="p"),
            "N20_E092",
        )


def test_acquire_downloads_verifies_and_is_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _volume(tmp_path)
    dest, raw = _install_n20_fixture(root)
    settings = _settings(cdse_username="user@example.com", cdse_password="secret-value")
    client = _FakeClient(body=raw)

    monkeypatch.setattr(
        "app.etl.terrain_acquire.run_preflight",
        lambda *a, **k: MagicMock(status="PASS", as_dict=lambda: {"status": "PASS"}),
    )

    result = acquire_one_cell(
        root,
        settings,
        "N20_E092",
        expected_product_id=N20_PRODUCT,
        token_provider=lambda _s: "test-token-not-for-logging",
        http_client_factory=lambda _tok: client,
    )
    assert result["status"] == "acquired"
    assert dest.is_file()
    assert dest.stat().st_size == len(raw)
    assert not Path(str(dest) + ".part").exists()
    assert "secret-value" not in json.dumps(result)
    assert "test-token" not in json.dumps(result)
    provenance = Path(result["provenance"])
    assert provenance.is_file()
    assert "secret" not in provenance.read_text(encoding="utf-8").lower()
    assert (
        "token" not in provenance.read_text(encoding="utf-8").lower()
        or "never" in provenance.read_text(encoding="utf-8").lower()
    )

    # Idempotent reuse of verified archive (no second download).
    client2 = _FakeClient(body=raw)
    reused = acquire_one_cell(
        root,
        settings,
        "N20_E092",
        token_provider=lambda _s: "test-token-not-for-logging",
        http_client_factory=lambda _tok: client2,
    )
    assert reused["status"] == "reused"
    assert client2.calls == 0


def test_checksum_mismatch_discards_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _volume(tmp_path)
    _dest, good = _install_n20_fixture(root)
    settings = _settings(cdse_username="user@example.com", cdse_password="secret-value")
    # Same compressed size as the catalogue expectation is hard; pad uncompressed
    # payload so the zip length matches the authoritative content_length.
    # Flip one byte inside a fresh zip of equal constructed size:
    bad_buf = bytearray(_fixture_zip_bytes(payload=b"wrong-payload-padded-xxxxxx"))
    # Rebuild catalogue expectations around the good archive, then feed a same-length
    # corrupt body by truncating/padding the bad zip to len(good).
    bad_body = bytes(bad_buf)
    if len(bad_body) < len(good):
        bad_body = bad_body + b"\0" * (len(good) - len(bad_body))
    else:
        bad_body = bad_body[: len(good)]
    client = _FakeClient(body=bad_body)
    monkeypatch.setattr(
        "app.etl.terrain_acquire.run_preflight",
        lambda *a, **k: MagicMock(status="PASS", as_dict=lambda: {"status": "PASS"}),
    )
    with pytest.raises(AcquisitionError, match="MD5 mismatch"):
        acquire_one_cell(
            root,
            settings,
            "N20_E092",
            token_provider=lambda _s: "tok",
            http_client_factory=lambda _tok: client,
        )
    tiles = root / "raw" / "copernicus-dem-glo30" / "tiles"
    assert not (tiles / "N20_E092.zip").exists()
    assert not (tiles / "N20_E092.zip.part").exists()


def test_invalid_auth_blocks_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _volume(tmp_path)
    _install_n20_fixture(root)
    settings = _settings(cdse_username="user@example.com", cdse_password="secret-value")
    client = _FakeClient(body=b"x", auth_status=401)
    monkeypatch.setattr(
        "app.etl.terrain_acquire.run_preflight",
        lambda *a, **k: MagicMock(status="PASS", as_dict=lambda: {"status": "PASS"}),
    )
    with pytest.raises(AcquisitionError, match="refused download"):
        acquire_one_cell(
            root,
            settings,
            "N20_E092",
            token_provider=lambda _s: "tok",
            http_client_factory=lambda _tok: client,
        )


def test_interrupted_download_restarts_safely(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _volume(tmp_path)
    dest, raw = _install_n20_fixture(root)
    settings = _settings(cdse_username="user@example.com", cdse_password="secret-value")
    # First attempt fails mid-stream; bounded retry restarts without range support.
    client = _FakeClient(body=raw, fail_times=1, accept_ranges=False)
    monkeypatch.setattr(
        "app.etl.terrain_acquire.run_preflight",
        lambda *a, **k: MagicMock(status="PASS", as_dict=lambda: {"status": "PASS"}),
    )
    result = acquire_one_cell(
        root,
        settings,
        "N20_E092",
        token_provider=lambda _s: "tok",
        http_client_factory=lambda _tok: client,
    )
    assert result["status"] == "acquired"
    assert dest.read_bytes() == raw


def test_verify_pass_and_fail(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    dest, raw = _install_n20_fixture(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    report = verify_cell_archive(root, "N20_E092", expected_uuid=VOLUME_UUID, inspect_dem=False)
    assert report.status == "PASS"
    assert report.md5_ok is True
    assert report.blake3_ok is True
    assert report.zip_ok is True

    dest.write_bytes(raw + b"x")
    bad = verify_cell_archive(root, "N20_E092", expected_uuid=VOLUME_UUID, inspect_dem=False)
    assert bad.status == "FAIL"
    assert bad.size_ok is False


def test_verify_corrupt_zip(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    dest, _raw = _install_n20_fixture(root)
    # Size/md5/blake3 will not match catalogue — craft catalogue to match corrupt bytes.
    corrupt = b"not-a-zip-but-fixed-size-0123456789abcdef"
    md5 = __import__("hashlib").md5(corrupt, usedforsecurity=False).hexdigest()
    b3 = blake3(corrupt).hexdigest()
    _write_catalogue_with_digests(
        root, grid_id="N20_E092", size=len(corrupt), md5=md5, blake3_hex=b3
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(corrupt)
    report = verify_cell_archive(root, "N20_E092", expected_uuid=VOLUME_UUID, inspect_dem=False)
    assert report.status == "FAIL"
    assert report.zip_ok is False


def test_process_requires_verified_archive_and_limited_trial(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    dest, raw = _install_n20_fixture(root)
    settings = _settings()
    with pytest.raises(AcquisitionError, match="not verified"):
        process_one_cell(root, settings, "N20_E092", limited_trial_approved=True)

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    with pytest.raises(AcquisitionError, match=r"peak memory|preflight BLOCKED"):
        process_one_cell(
            root,
            settings,
            "N20_E092",
            limited_trial_approved=False,
            dry_run_gates_only=True,
        )


def test_process_gates_only_ok_with_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _volume(tmp_path)
    dest, raw = _install_n20_fixture(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    settings = _settings()

    def _pass(*args: object, **kwargs: object) -> Any:
        from app.etl.terrain_preflight import PreflightReport

        return PreflightReport(
            status="PASS",
            reasons=[],
            volume_uuid_ok=True,
            volume_uuid=VOLUME_UUID,
            data_root=str(root),
            external_free_bytes=10**12,
            internal_free_bytes=10**12,
            swap_total_bytes=10,
            swap_used_bytes=1,
            ram_available_bytes=10**9,
            expected_download_bytes=1,
            estimated_scratch_bytes=1,
            output_workspace="x",
            credentials_configured=False,
            geoid_present=True,
            peak_memory_known=False,
            limited_trial_approved=True,
            details={"operation": "process"},
        )

    monkeypatch.setattr("app.etl.terrain_process_cli.run_preflight", _pass)
    result = process_one_cell(
        root, settings, "N20_E092", limited_trial_approved=True, dry_run_gates_only=True
    )
    assert result["status"] == "gates_ok"
    assert result["auto_publish"] is False
    assert "bandarban-2024-1-v2" not in json.dumps(result)


def test_process_refuses_publication_flag(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _volume(tmp_path)
    dest, raw = _install_n20_fixture(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    settings = _settings()
    monkeypatch.setattr(
        "app.etl.terrain_process_cli.run_preflight",
        lambda *a, **k: MagicMock(status="PASS", reasons=[], as_dict=lambda: {"status": "PASS"}),
    )
    monkeypatch.setattr(
        "app.etl.terrain_process_cli.process_terrain_job",
        lambda *_a, **_k: {
            "version": "trial-N20_E092-2024-1-v1",
            "auto_publish": True,
        },
    )
    with pytest.raises(AcquisitionError, match="auto_publish"):
        process_one_cell(root, settings, "N20_E092", limited_trial_approved=True)


def test_acquire_resource_gates_skip_peak_ram(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    _install_n20_fixture(root)
    report = run_preflight(
        root,
        _settings(cdse_username="u", cdse_password="p"),
        n20_e092_trial_config(),
        operation="acquire",
        limited_trial_approved=False,
        min_external_free_bytes=1,
        min_internal_free_bytes=1,
        max_swap_used_ratio=0.99,
    )
    assert report.details["operation"] == "acquire"
    assert report.details.get("peak_memory_gate") == "skipped_for_acquire"
    assert report.status == "PASS"


def test_missing_geoid_blocks_process_not_acquire(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    write_national_catalogue(root)
    cfg = n20_e092_trial_config()
    acq = run_preflight(
        root,
        _settings(cdse_username="u", cdse_password="p"),
        cfg,
        operation="acquire",
        min_external_free_bytes=1,
        min_internal_free_bytes=1,
        max_swap_used_ratio=0.99,
    )
    assert acq.status == "PASS"
    proc = run_preflight(
        root,
        _settings(),
        cfg,
        operation="process",
        limited_trial_approved=True,
        min_external_free_bytes=1,
        min_internal_free_bytes=1,
        max_swap_used_ratio=0.99,
    )
    assert proc.status == "BLOCKED"
    assert any("geoid" in r.lower() for r in proc.reasons)


def test_credential_redaction() -> None:
    assert "[REDACTED]" in _redact("password=super-secret")
    assert "super-secret" not in _redact("password=super-secret")
    assert "[REDACTED]" in _redact("Authorization: Bearer abc.def.ghi")


def test_cli_verify_exit_codes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _volume(tmp_path)
    dest, raw = _install_n20_fixture(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x:x@localhost:1/x")
    monkeypatch.setenv("DATA_VOLUME_UUID", VOLUME_UUID)
    # get_settings is cached — clear and patch resolved root.
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setattr(
        Settings,
        "resolved_data_root",
        lambda self: root,
    )
    # Settings still needs data_volume_uuid from env / defaults.
    monkeypatch.setenv("CDSE_USERNAME", "")
    monkeypatch.setenv("CDSE_PASSWORD", "")
    code = main(["terrain", "verify", "--cell", "N20_E092", "--data-root", str(root)])
    assert code == 0
    code_fail = main(["terrain", "verify", "--cell", "N20_E092", "--data-root", str(root)])
    # Still passes — mutate file
    dest.write_bytes(raw + b"corrupt")
    code_fail = main(["terrain", "verify", "--cell", "N20_E092", "--data-root", str(root)])
    assert code_fail == 1
    get_settings.cache_clear()


def test_cli_acquire_missing_creds_exit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _volume(tmp_path)
    _install_n20_fixture(root)
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x:x@localhost:1/x")
    monkeypatch.setenv("DATA_VOLUME_UUID", VOLUME_UUID)
    code = main(["terrain", "acquire", "--cell", "N20_E092", "--data-root", str(root)])
    assert code == 1
    get_settings.cache_clear()


def test_unsafe_output_path_rejected(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    write_national_catalogue(root)
    from app.etl.terrain_config import expected_archive_path
    from app.etl.terrain_scratch import assert_path_on_data_root

    with pytest.raises(AcquisitionError):
        assert_path_on_data_root(tmp_path / "outside" / "N20_E092.zip", root)
    path = expected_archive_path(root, "N20_E092")
    assert path.is_relative_to(root)


def test_bandarban_acquire_copernicus_cli_still_registered() -> None:
    # Regression: pilot acquire path remains a separate top-level command.
    from app.etl.copernicus import PILOT_DISTRICT_CODE, acquire_copernicus

    assert PILOT_DISTRICT_CODE == "BD2003"
    assert callable(acquire_copernicus)
    with pytest.raises(SystemExit) as exc:
        main(["acquire", "--help"])
    assert exc.value.code == 0


def test_bandarban_config_unaffected_by_trial_cli() -> None:
    cfg = n20_e092_trial_config()
    assert cfg.release_prefix.startswith("trial-")
    from app.etl.terrain_config import bandarban_job_config

    pilot = bandarban_job_config(clip_bounds=(92.0, 21.4, 92.6, 22.3))
    assert pilot.release_prefix == "bandarban-2024-1"
    assert pilot.processing_mode == "pilot"


def test_existing_verified_archive_not_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _volume(tmp_path)
    dest, raw = _install_n20_fixture(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    # Make catalogue expect different bytes so verification of existing fails.
    other = _fixture_zip_bytes(payload=b"other")
    md5 = __import__("hashlib").md5(other, usedforsecurity=False).hexdigest()
    b3 = blake3(other).hexdigest()
    _write_catalogue_with_digests(root, grid_id="N20_E092", size=len(other), md5=md5, blake3_hex=b3)
    # Keep the old file on disk (mismatched) — must refuse overwrite.
    settings = _settings(cdse_username="u", cdse_password="p")
    monkeypatch.setattr(
        "app.etl.terrain_acquire.run_preflight",
        lambda *a, **k: MagicMock(status="PASS", as_dict=lambda: {"status": "PASS"}),
    )
    with pytest.raises(AcquisitionError, match="refusing overwrite"):
        acquire_one_cell(
            root,
            settings,
            "N20_E092",
            token_provider=lambda _s: "tok",
            http_client_factory=lambda _tok: _FakeClient(body=other),
        )
    assert dest.read_bytes() == raw


def test_build_document_still_valid() -> None:
    document = build_national_catalogue_document()
    assert document["land_cell_count"] == 27


# --- Stage 2D-D Step 1E: focused resume / integrity audit coverage ---


def test_parse_content_range_valid_and_invalid() -> None:
    assert parse_content_range("bytes 100-199/110100654") == (100, 199, 110100654)
    assert parse_content_range("bytes 0-99/*") == (0, 99, None)
    with pytest.raises(AcquisitionError, match="Content-Range"):
        parse_content_range("bytes")


def test_validate_resume_rejects_wrong_offset_and_total() -> None:
    validate_resume_content_range("bytes 50-99/100", resume_from=50, expected_size=100)
    with pytest.raises(AcquisitionError, match="requested offset"):
        validate_resume_content_range("bytes 0-99/100", resume_from=50, expected_size=100)
    with pytest.raises(AcquisitionError, match="catalogue size"):
        validate_resume_content_range("bytes 50-99/999", resume_from=50, expected_size=100)
    with pytest.raises(AcquisitionError, match="unknown"):
        validate_resume_content_range("bytes 50-99/*", resume_from=50, expected_size=100)


def test_http_200_on_range_restarts_from_zero(tmp_path: Path) -> None:
    part = tmp_path / "N20_E092.zip.part"
    part.write_bytes(b"PARTIAL")
    body = b"FULL-ARCHIVE-BYTES-XXXX"
    client = _FakeClient(body=body, range_status=200)
    _stream_to_part(
        client, "https://example.invalid/x", part, expected_size=len(body), resume_from=7
    )
    assert part.read_bytes() == body
    assert not part.read_bytes().startswith(b"PARTIAL")


def test_incorrect_content_range_restarts_without_append(tmp_path: Path) -> None:
    part = tmp_path / "cell.zip.part"
    prefix = b"AAAA"
    part.write_bytes(prefix)
    body = prefix + b"BBBBCCCC"
    # Server claims start=0 while client asked to resume at 4 — must not append.
    client = _FakeClient(
        body=body,
        content_range=f"bytes 0-{len(body) - 1}/{len(body)}",
    )
    _stream_to_part(
        client,
        "https://example.invalid/x",
        part,
        expected_size=len(body),
        resume_from=len(prefix),
    )
    assert part.read_bytes() == body
    assert part.read_bytes().count(b"AAAA") == 1


def test_mismatched_total_length_on_resume_restarts(tmp_path: Path) -> None:
    part = tmp_path / "cell.zip.part"
    part.write_bytes(b"1234")
    body = b"1234COMPLETE"
    client = _FakeClient(
        body=body,
        content_range="bytes 4-11/9999",  # wrong total vs expected_size
    )
    _stream_to_part(
        client, "https://example.invalid/x", part, expected_size=len(body), resume_from=4
    )
    assert part.read_bytes() == body


def test_safe_resume_with_valid_content_range(tmp_path: Path) -> None:
    body = b"0123456789ABCDEFGHIJ"
    part = tmp_path / "cell.zip.part"
    part.write_bytes(body[:8])
    client = _FakeClient(body=body)
    _stream_to_part(
        client, "https://example.invalid/x", part, expected_size=len(body), resume_from=8
    )
    assert part.read_bytes() == body
    range_reqs = [r for r in client.requests if r["headers"].get("Range")]
    assert range_reqs and range_reqs[0]["headers"]["Range"] == "bytes=8-"


def test_changed_remote_entity_via_head_length(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _volume(tmp_path)
    dest, raw = _install_n20_fixture(root)
    settings = _settings(cdse_username="u", cdse_password="p")
    # Leave a partial so HEAD is consulted.
    part = Path(str(dest) + ".part")
    part.parent.mkdir(parents=True, exist_ok=True)
    part.write_bytes(raw[:20])
    client = _FakeClient(body=raw, head_content_length=len(raw) + 99)
    monkeypatch.setattr(
        "app.etl.terrain_acquire.run_preflight",
        lambda *a, **k: MagicMock(status="PASS", as_dict=lambda: {"status": "PASS"}),
    )
    result = acquire_one_cell(
        root,
        settings,
        "N20_E092",
        token_provider=lambda _s: "tok",
        http_client_factory=lambda _tok: client,
    )
    assert result["status"] == "acquired"
    # HEAD length mismatch forced restart; completed archive must match fixture.
    assert dest.read_bytes() == raw
    assert not part.exists()


def test_interrupted_stream_leaves_only_part_not_final(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _volume(tmp_path)
    dest, raw = _install_n20_fixture(root)
    settings = _settings(cdse_username="u", cdse_password="p")
    # Exhaust retries with persistent interrupt — no finalized archive.
    client = _FakeClient(body=raw, fail_times=5)
    monkeypatch.setattr(
        "app.etl.terrain_acquire.run_preflight",
        lambda *a, **k: MagicMock(status="PASS", as_dict=lambda: {"status": "PASS"}),
    )
    with pytest.raises(AcquisitionError):
        acquire_one_cell(
            root,
            settings,
            "N20_E092",
            token_provider=lambda _s: "tok",
            http_client_factory=lambda _tok: client,
        )
    assert not dest.exists()


def test_verify_checksum_mismatch_nonzero_and_not_pass(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    dest, raw = _install_n20_fixture(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw[:-1] + bytes([(raw[-1] ^ 0xFF)]))
    # Keep size by XOR last byte; digests will fail.
    # Size may still match; MD5/BLAKE3 must fail.
    if dest.stat().st_size != len(raw):
        dest.write_bytes(raw[:-5] + b"XXXXX")
        md5 = __import__("hashlib").md5(raw, usedforsecurity=False).hexdigest()
        b3 = blake3(raw).hexdigest()
        _write_catalogue_with_digests(
            root, grid_id="N20_E092", size=len(raw), md5=md5, blake3_hex=b3
        )
        dest.write_bytes(raw[:-5] + b"XXXXX")
    report = verify_cell_archive(root, "N20_E092", expected_uuid=VOLUME_UUID, inspect_dem=False)
    assert report.status == "FAIL"
    assert report.md5_ok is False or report.blake3_ok is False or report.zip_ok is False


def test_process_publication_refused_explicitly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _volume(tmp_path)
    dest, raw = _install_n20_fixture(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    settings = _settings()
    monkeypatch.setattr(
        "app.etl.terrain_process_cli.run_preflight",
        lambda *a, **k: MagicMock(status="PASS", reasons=[], as_dict=lambda: {"status": "PASS"}),
    )
    monkeypatch.setattr(
        "app.etl.terrain_process_cli.process_terrain_job",
        lambda *_a, **_k: {
            "version": "bandarban-2024-1-v2",
            "auto_publish": False,
        },
    )
    with pytest.raises(AcquisitionError, match="immutable"):
        process_one_cell(root, settings, "N20_E092", limited_trial_approved=True)
