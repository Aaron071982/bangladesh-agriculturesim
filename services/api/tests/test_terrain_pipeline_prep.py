"""Stage 2D-D Step 1B: configurable terrain pipeline preparation (no DEM download)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from app.config import Settings
from app.etl.fsutil import AcquisitionError
from app.etl.national_catalogue import (
    NATIONAL_CATALOGUE_SCHEMA,
    build_national_catalogue_document,
    validate_national_catalogue,
    write_national_catalogue,
)
from app.etl.terrain import next_release_dir, process_terrain_preview
from app.etl.terrain_config import (
    IMMUTABLE_RELEASES,
    bandarban_job_config,
    n20_e092_trial_config,
    validate_release_id,
    validate_release_prefix,
)
from app.etl.terrain_preflight import credential_status, run_preflight
from app.etl.terrain_scratch import (
    _reject_internal_path,
    assert_path_on_data_root,
    ensure_external_scratch,
    external_temp_environment,
)
from app.etl.volume import write_identity


def _settings(**kwargs: object) -> Settings:
    base: dict[str, object] = {
        "database_url": "postgresql+psycopg://x:x@localhost:1/x",
        "data_volume_uuid": "EEE2F25F-3236-361A-B097-6FFF7AF72E97",
        "cdse_username": None,
        "cdse_password": None,
    }
    base.update(kwargs)
    return Settings(**base)  # type: ignore[arg-type]


def _volume(tmp_path: Path, uuid: str = "EEE2F25F-3236-361A-B097-6FFF7AF72E97") -> Path:
    root = tmp_path / "data"
    root.mkdir()
    write_identity(
        root,
        {
            "volume_uuid": uuid,
            "data_root": str(root),
            "note": "test fixture",
        },
    )
    return root


def test_bandarban_config_is_pilot_compatible() -> None:
    cfg = bandarban_job_config(clip_bounds=(92.0, 21.4, 92.6, 22.3))
    assert cfg.processing_mode == "pilot"
    assert cfg.release_prefix == "bandarban-2024-1"
    assert cfg.grid_ids == ("N21_E092", "N22_E092")
    assert cfg.auto_publish is False


def test_n20_trial_config_uses_full_checksums_and_isolation() -> None:
    cfg = n20_e092_trial_config()
    assert cfg.grid_ids == ("N20_E092",)
    assert cfg.product_ids == ("a5862ed5-2d5b-4b6a-bb80-b0520473c012",)
    assert cfg.expected_archive_bytes == (110100654,)
    assert cfg.expected_md5 == ("a5194f2d78c9796d921abf9320b83c6d",)
    assert cfg.expected_blake3 == (
        "a790a3a114bd74d959595282c7362864caad9defe8ddfd561d056370d800dc62",
    )
    assert cfg.release_prefix.startswith("trial-")
    assert cfg.context_code == "BD2022"
    assert cfg.auto_publish is False


def test_trial_auto_publish_rejected_on_validate() -> None:
    cfg = n20_e092_trial_config()
    with pytest.raises(AcquisitionError, match="auto_publish"):
        replace(cfg, auto_publish=True).validate()


def test_release_id_rejects_immutable() -> None:
    with pytest.raises(AcquisitionError, match="immutable"):
        validate_release_id("bandarban-2024-1-v2")
    assert "bandarban-2024-1-v2" in IMMUTABLE_RELEASES


def test_trial_prefix_rules() -> None:
    validate_release_prefix("trial-N20_E092-2024-1", mode="trial")
    with pytest.raises(AcquisitionError, match="trial-"):
        validate_release_prefix("bandarban-2024-1", mode="trial")
    validate_release_prefix("bandarban-2024-1", mode="pilot")
    with pytest.raises(AcquisitionError, match="pilot mode"):
        validate_release_prefix("trial-x", mode="pilot")


def test_next_release_dir_skips_immutable(tmp_path: Path) -> None:
    releases = tmp_path / "processed" / "terrain" / "releases"
    releases.mkdir(parents=True)
    (releases / "bandarban-2024-1-v1").mkdir()
    (releases / "bandarban-2024-1-v2").mkdir()
    dest = next_release_dir(tmp_path, release_prefix="bandarban-2024-1")
    assert dest.name == "bandarban-2024-1-v3"


def test_missing_source_archive_still_fails(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    with pytest.raises(AcquisitionError):
        process_terrain_preview(root, clip_bounds=(92.0, 21.4, 92.6, 22.3))


def test_invalid_checksum_metadata_in_config() -> None:
    cfg = n20_e092_trial_config()
    with pytest.raises(AcquisitionError, match="invalid md5"):
        replace(cfg, expected_md5=("deadbeef",)).validate()
    with pytest.raises(AcquisitionError, match="invalid blake3"):
        replace(
            cfg,
            expected_blake3=("abcd" * 8,),  # 32 hex chars, not 64
        ).validate()


def test_missing_geoid_blocks_preflight(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    report = run_preflight(root, _settings(), n20_e092_trial_config(), limited_trial_approved=True)
    assert report.status == "BLOCKED"
    assert report.geoid_present is False
    assert any("geoid" in r.lower() for r in report.reasons)


def test_wrong_external_volume_blocks(tmp_path: Path) -> None:
    root = _volume(tmp_path, uuid="00000000-0000-0000-0000-000000000000")
    report = run_preflight(root, _settings(), n20_e092_trial_config(), limited_trial_approved=True)
    assert report.status == "BLOCKED"
    assert report.volume_uuid_ok is False


def test_internal_storage_fallback_rejected(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    with pytest.raises(AcquisitionError, match="outside DATA_ROOT"):
        assert_path_on_data_root(tmp_path / "elsewhere" / "scratch", root)


def test_tmp_forbidden_markers() -> None:
    with pytest.raises(AcquisitionError, match="internal temporary"):
        _reject_internal_path(Path("/var/folders/td/example/T"))
    with pytest.raises(AcquisitionError, match="internal temporary"):
        _reject_internal_path(Path("/tmp/terrain-scratch"))  # noqa: S108


def test_external_scratch_and_temp_env(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    scratch = ensure_external_scratch(
        root,
        expected_uuid="EEE2F25F-3236-361A-B097-6FFF7AF72E97",
        workspace_name="2d-d-trial/N20_E092",
    )
    assert scratch.is_dir()
    assert (scratch / "tmp").is_dir()
    with external_temp_environment(
        scratch, expected_uuid="EEE2F25F-3236-361A-B097-6FFF7AF72E97", data_root=root
    ) as env:
        assert env["TMPDIR"].startswith(str(scratch))
        assert env["GDAL_TMPDIR"].startswith(str(scratch))
        assert Path(env["TMPDIR"]).is_relative_to(root)


def test_missing_credentials_reported_safely() -> None:
    status = credential_status(_settings())
    assert status["cdse_username_configured"] is False
    assert status["ready_for_authenticated_download"] is False
    blob = json.dumps(status)
    assert "not-a-real-secret" not in blob
    assert "cdse_password_configured" in status


def test_credentials_configured_flag() -> None:
    status = credential_status(
        _settings(cdse_username="user@example.com", cdse_password="not-a-real-secret")
    )
    assert status["ready_for_authenticated_download"] is True
    assert status["cdse_username_length"] == len("user@example.com")
    assert "not-a-real-secret" not in json.dumps(status)


def test_preflight_blocks_when_peak_memory_unknown(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    geoid = root / "processed" / "terrain" / "geoid" / "us_nga_egm08_25.tif"
    geoid.parent.mkdir(parents=True)
    geoid.write_bytes(b"fake")
    report = run_preflight(
        root,
        _settings(),
        n20_e092_trial_config(),
        limited_trial_approved=False,
        min_external_free_bytes=1,
        min_internal_free_bytes=1,
        max_swap_used_ratio=0.99,
    )
    assert report.peak_memory_known is False
    assert report.status == "BLOCKED"
    assert any("peak memory" in r.lower() for r in report.reasons)


def test_unsafe_resource_state_blocks_even_with_limited_trial(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    geoid = root / "processed" / "terrain" / "geoid" / "us_nga_egm08_25.tif"
    geoid.parent.mkdir(parents=True)
    geoid.write_bytes(b"fake")
    report = run_preflight(
        root,
        _settings(),
        n20_e092_trial_config(),
        limited_trial_approved=True,
        min_external_free_bytes=10**18,
        min_internal_free_bytes=1,
        max_swap_used_ratio=0.99,
    )
    assert report.status == "BLOCKED"
    assert any("external free" in r for r in report.reasons)


def test_national_catalogue_schema_and_land_count(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    path = write_national_catalogue(root)
    assert path.name == "national_inventory_2024_1.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    validate_national_catalogue(document)
    assert document["schema"] == NATIONAL_CATALOGUE_SCHEMA
    assert document["land_cell_count"] == 27
    n20 = next(c for c in document["cells"] if c["grid_id"] == "N20_E092")
    assert n20["checksums"]["md5"] == "a5194f2d78c9796d921abf9320b83c6d"
    assert (
        n20["checksums"]["blake3"]
        == "a790a3a114bd74d959595282c7362864caad9defe8ddfd561d056370d800dc62"
    )


def test_national_catalogue_preserves_existing_pilot_file(tmp_path: Path) -> None:
    root = _volume(tmp_path)
    pilot_dir = root / "raw" / "copernicus-dem-glo30" / "catalogue"
    pilot_dir.mkdir(parents=True)
    pilot = pilot_dir / "products.json"
    pilot.write_text('{"pilot": true, "grid_ids": ["N21_E092", "N22_E092"]}\n', encoding="utf-8")
    write_national_catalogue(root)
    assert json.loads(pilot.read_text(encoding="utf-8"))["pilot"] is True
    assert (pilot_dir / "national_inventory_2024_1.json").is_file()


def test_build_document_without_io() -> None:
    document = build_national_catalogue_document()
    validate_national_catalogue(document)
    assert len(document["missing_land_grid_ids"]) == 25


def test_experimental_release_isolation() -> None:
    cfg = n20_e092_trial_config()
    assert "bandarban" not in cfg.release_prefix
    assert cfg.workspace_name.startswith("2d-d-trial")
