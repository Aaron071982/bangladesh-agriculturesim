"""Stored dataset keys must stay inside the approved data root."""

import hashlib
from pathlib import Path

import pytest

from app.etl.fsutil import (
    PathContainmentError,
    read_contained_bytes,
    relative_to_root,
    resolve_data_path,
)
from app.etl.volume import VolumeError, verify_data_root, write_identity

RELEASE_KEY = "processed/terrain/releases/bandarban-2024-1-v2"
MOSAIC_KEY = (
    "processed/worldcover/v200/2021/BGD_WorldCover_10m_2021_v200_cod-ab-bgd-v03.mosaic.json"
)
RASTER_KEY = "raw/worldcover/v200/2021/map/ESA_WorldCover_10m_2021_v200_N21E090_Map.tif"
LAYER_SHA256 = "3ed973110cb566aeb13082e3954669f54d4fc1da7080b9574e3ca4a6689fbd0f"


def test_valid_relative_and_nested_keys(tmp_path: Path) -> None:
    nested = tmp_path / "processed" / "terrain" / "releases" / "bandarban-2024-1-v2"
    nested.mkdir(parents=True)
    (nested / "layer.json").write_text('{"format":"heightmap-1.0"}', encoding="utf-8")
    tile = nested / "12" / "6203"
    tile.mkdir(parents=True)
    (tile / "2543.terrain").write_bytes(b"tile")
    raster = tmp_path / "raw" / "worldcover" / "v200" / "2021" / "map"
    raster.mkdir(parents=True)
    (raster / "sample.tif").write_bytes(b"tiff")

    release = resolve_data_path(RELEASE_KEY, tmp_path)
    assert release == nested.resolve()
    assert read_contained_bytes(release / "layer.json", tmp_path).startswith(b"{")
    assert read_contained_bytes(release / "12" / "6203" / "2543.terrain", tmp_path) == b"tile"
    assert resolve_data_path("raw/worldcover/v200/2021/map/sample.tif", tmp_path).is_file()
    assert relative_to_root(nested / "layer.json", tmp_path) == (
        "processed/terrain/releases/bandarban-2024-1-v2/layer.json"
    )


def test_literal_three_dots_is_not_parent_traversal(tmp_path: Path) -> None:
    (tmp_path / "...").write_text("name", encoding="utf-8")
    assert resolve_data_path("...", tmp_path).read_text(encoding="utf-8") == "name"


def test_container_data_prefix_is_rewritten_onto_the_root(tmp_path: Path) -> None:
    dest = tmp_path / "processed" / "ok.txt"
    dest.parent.mkdir()
    dest.write_text("ok", encoding="utf-8")
    assert resolve_data_path("/data/processed/ok.txt", tmp_path) == dest.resolve()


@pytest.mark.parametrize(
    "key",
    [
        "",
        "   ",
        "../file",
        "folder/../../file",
        "/data/../etc/passwd",
        "/etc/passwd",
        "/data-other/file",
        "folder\\..\\file",
        r"C:\Windows\system.ini",
        "C:/Windows/system.ini",
        "bad\x00key",
    ],
)
def test_rejects_escaping_and_malformed_keys(tmp_path: Path, key: str) -> None:
    with pytest.raises(PathContainmentError):
        resolve_data_path(key, tmp_path)


def test_rejects_existing_absolute_file_outside_the_root(tmp_path: Path) -> None:
    root = tmp_path / "data"
    root.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    with pytest.raises(PathContainmentError):
        resolve_data_path(str(outside), root)


def test_sibling_directory_prefix_does_not_count_as_inside(tmp_path: Path) -> None:
    root = tmp_path / "data"
    root.mkdir()
    sibling = tmp_path / "data-other"
    sibling.mkdir()
    secret = sibling / "secret.txt"
    secret.write_text("nope", encoding="utf-8")
    link = root / "escape"
    link.symlink_to(secret)
    assert str(secret).startswith(str(root))
    with pytest.raises(PathContainmentError):
        resolve_data_path("escape", root)
    with pytest.raises(PathContainmentError):
        resolve_data_path(str(secret), root)
    with pytest.raises(PathContainmentError):
        relative_to_root(secret, root)


def test_symlink_inside_root_is_followed(tmp_path: Path) -> None:
    real = tmp_path / "processed" / "real"
    real.mkdir(parents=True)
    (real / "file.txt").write_text("inside", encoding="utf-8")
    (tmp_path / "processed" / "link").symlink_to(real, target_is_directory=True)
    resolved = resolve_data_path("processed/link/file.txt", tmp_path)
    assert resolved == (real / "file.txt").resolve()
    assert read_contained_bytes(tmp_path / "processed" / "link" / "file.txt", tmp_path) == b"inside"


def test_symlink_escape_and_broken_symlink_are_rejected(tmp_path: Path) -> None:
    outside = tmp_path.parent / f"{tmp_path.name}-outside.txt"
    outside.write_text("out", encoding="utf-8")
    try:
        (tmp_path / "escape").symlink_to(outside)
        (tmp_path / "broken").symlink_to(tmp_path / "missing-target")
        with pytest.raises(PathContainmentError, match="symlink escapes"):
            resolve_data_path("escape", tmp_path)
        with pytest.raises(PathContainmentError, match="broken symlink"):
            resolve_data_path("broken", tmp_path)
    finally:
        outside.unlink(missing_ok=True)


def test_missing_ordinary_file_stays_inside_and_is_not_created(tmp_path: Path) -> None:
    missing = resolve_data_path("processed/not-created.txt", tmp_path)
    assert missing == (tmp_path / "processed" / "not-created.txt").resolve()
    assert not missing.exists()
    with pytest.raises(PathContainmentError, match="missing"):
        read_contained_bytes(missing, tmp_path)


def test_missing_data_root_fails_closed(tmp_path: Path) -> None:
    missing = tmp_path / "not-mounted"
    with pytest.raises(PathContainmentError, match="not available"):
        resolve_data_path("processed/file.txt", missing)
    assert not missing.exists()


def test_wrong_volume_identity_fails_closed(tmp_path: Path) -> None:
    write_identity(tmp_path, {"volume_uuid": "AAAAAAAA-AAAA-AAAA-AAAA-AAAAAAAAAAAA"})
    with pytest.raises(VolumeError, match="different device"):
        verify_data_root(tmp_path, expected_uuid="EEE2F25F-3236-361A-B097-6FFF7AF72E97")


def test_mounted_bandarban_and_worldcover_keys() -> None:
    root = Path("/data")
    release = root / RELEASE_KEY
    if not (release / "layer.json").is_file():
        pytest.skip("Bandarban release is not mounted at /data")
    resolved = resolve_data_path(RELEASE_KEY, root)
    assert resolved == release.resolve()
    body = read_contained_bytes(release / "layer.json", root)
    assert hashlib.sha256(body).hexdigest() == LAYER_SHA256
    tiles = list(release.rglob("*.terrain"))
    assert len(tiles) == 755
    assert {tile.stat().st_size for tile in tiles} == {8452}
    mosaic = resolve_data_path(MOSAIC_KEY, root)
    assert mosaic.is_file()
    raster = resolve_data_path(RASTER_KEY, root)
    assert raster.is_file()
    with pytest.raises(PathContainmentError):
        resolve_data_path(RELEASE_KEY + "/../../../etc/passwd", root)
