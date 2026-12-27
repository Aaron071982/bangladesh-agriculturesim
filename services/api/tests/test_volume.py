"""Fail-closed geospatial volume identity."""

from pathlib import Path

import pytest

from app.config import Settings
from app.etl.fsutil import existing_ancestor, free_bytes
from app.etl.volume import VolumeError, verify_data_root, write_identity


def test_verify_without_uuid_does_not_create(tmp_path: Path) -> None:
    missing = tmp_path / "absent"
    assert verify_data_root(missing, expected_uuid=None) is None
    assert not missing.exists()


def test_verify_with_uuid_refuses_missing_root(tmp_path: Path) -> None:
    missing = tmp_path / "absent"
    with pytest.raises(VolumeError, match="not mounted"):
        verify_data_root(missing, expected_uuid="EEE2F25F-3236-361A-B097-6FFF7AF72E97")
    assert not missing.exists()


def test_verify_with_uuid_refuses_create_flag(tmp_path: Path) -> None:
    missing = tmp_path / "absent"
    with pytest.raises(VolumeError, match="not mounted"):
        verify_data_root(missing, expected_uuid="EEE2F25F-3236-361A-B097-6FFF7AF72E97", create=True)
    assert not missing.exists()


def test_verify_rejects_different_uuid(tmp_path: Path) -> None:
    write_identity(tmp_path, {"volume_uuid": "AAAAAAAA-AAAA-AAAA-AAAA-AAAAAAAAAAAA"})
    with pytest.raises(VolumeError, match="different device"):
        verify_data_root(tmp_path, expected_uuid="BBBBBBBB-BBBB-BBBB-BBBB-BBBBBBBBBBBB")


def test_verify_accepts_matching_uuid(tmp_path: Path) -> None:
    write_identity(tmp_path, {"volume_uuid": "EEE2F25F-3236-361A-B097-6FFF7AF72E97"})
    identity = verify_data_root(tmp_path, expected_uuid="eee2f25f-3236-361a-b097-6fff7af72e97")
    assert identity is not None
    assert identity["volume_uuid"] == "EEE2F25F-3236-361A-B097-6FFF7AF72E97"


def test_resolved_data_root_uses_host_volume_when_container_path_missing(
    tmp_path: Path, unit_settings: Settings
) -> None:
    external = tmp_path / "Bangladesh-Digital-Twin"
    external.mkdir()
    write_identity(external, {"volume_uuid": "EEE2F25F-3236-361A-B097-6FFF7AF72E97"})
    s = unit_settings.model_copy(
        update={
            "data_root": tmp_path / "container-data-not-mounted",
            "host_data_root": external,
            "data_volume_uuid": "EEE2F25F-3236-361A-B097-6FFF7AF72E97",
        }
    )
    assert s.resolved_data_root() == external
    verify_data_root(s.resolved_data_root(), expected_uuid=s.data_volume_uuid)


def test_resolved_data_root_keeps_container_mount(tmp_path: Path, unit_settings: Settings) -> None:
    write_identity(tmp_path, {"volume_uuid": "EEE2F25F-3236-361A-B097-6FFF7AF72E97"})
    s = unit_settings.model_copy(
        update={
            "data_root": tmp_path,
            "host_data_root": tmp_path / "unused-host",
            "data_volume_uuid": "EEE2F25F-3236-361A-B097-6FFF7AF72E97",
        }
    )
    assert s.resolved_data_root() == tmp_path


def test_free_bytes_does_not_create_directories(tmp_path: Path) -> None:
    missing = tmp_path / "never-created"
    assert free_bytes(missing) > 0
    assert not missing.exists()
    assert existing_ancestor(missing) == tmp_path
