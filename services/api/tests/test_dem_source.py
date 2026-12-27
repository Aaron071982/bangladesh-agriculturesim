"""Manifest-authoritative Copernicus grid mapping and checksum gates."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from app.etl.dem_source import (
    BANDARBAN_GRIDS,
    EXPECTED_PRODUCTS,
    grid_id_from_filename,
    resolve_source_tiles,
    verify_source_checksums,
)
from app.etl.fsutil import AcquisitionError
from app.etl.terrain import process_terrain_preview


def _manifest(tmp: Path, products: list[dict[str, object]] | None = None) -> Path:
    evidence = tmp / "raw" / "copernicus-dem-glo30" / "evidence"
    tiles = tmp / "raw" / "copernicus-dem-glo30" / "tiles"
    evidence.mkdir(parents=True)
    tiles.mkdir(parents=True)
    payload = {
        "dataset": "COP-DEM_GLO-30-DGED",
        "edition": "2024_1",
        "product_type": "SAR_DGE_30_A4AD",
        "products": products
        or [
            {
                "grid_id": gid,
                "product_id": meta["product_id"],
                "dem_tif": meta["dem_tif"],
                "md5_catalogue": meta["md5"],
                "dem_tif_sha256": meta["sha256"],
                "name": f"{gid}.DEM",
            }
            for gid, meta in EXPECTED_PRODUCTS.items()
        ],
    }
    (evidence / "pilot_acquisition_2024_1.json").write_text(json.dumps(payload), encoding="utf-8")
    return tiles


def test_official_filenames_map_to_catalogue_grid_ids() -> None:
    assert grid_id_from_filename("Copernicus_DSM_10_N21_00_E092_00_DEM.tif") == "N21_E092"
    assert grid_id_from_filename("Copernicus_DSM_10_N22_00_E092_00_DEM.tif") == "N22_E092"
    assert grid_id_from_filename("N21_E092.tif") == "N21_E092"
    assert grid_id_from_filename("unrelated.tif") is None
    official = "Copernicus_DSM_10_N21_00_E092_00_DEM.tif"
    assert "N21_E092" not in official


def test_resolve_uses_manifest_not_substring(tmp_path: Path) -> None:
    tiles = _manifest(tmp_path)
    for gid, meta in EXPECTED_PRODUCTS.items():
        (tiles / meta["dem_tif"]).write_bytes(b"tif")
        (tiles / f"{gid}.zip").write_bytes(b"zip")
        # A misleading short name must not be selected when the official file exists.
        (tiles / f"{gid}.tif").write_bytes(b"wrong")
    with pytest.raises(AcquisitionError, match="duplicate GeoTIFFs"):
        resolve_source_tiles(tmp_path, grid_ids=list(BANDARBAN_GRIDS))


def test_resolve_official_files_for_both_bandarban_cells(tmp_path: Path) -> None:
    tiles = _manifest(tmp_path)
    for gid, meta in EXPECTED_PRODUCTS.items():
        (tiles / meta["dem_tif"]).write_bytes(b"tif")
        (tiles / f"{gid}.zip").write_bytes(b"zip")
    resolved = resolve_source_tiles(tmp_path, grid_ids=list(BANDARBAN_GRIDS))
    assert [row.grid_id for row in resolved] == list(BANDARBAN_GRIDS)
    assert [row.product_id for row in resolved] == [
        EXPECTED_PRODUCTS[gid]["product_id"] for gid in BANDARBAN_GRIDS
    ]
    assert [row.dem_tif.name for row in resolved] == [
        EXPECTED_PRODUCTS[gid]["dem_tif"] for gid in BANDARBAN_GRIDS
    ]


def test_duplicate_manifest_editions_are_rejected(tmp_path: Path) -> None:
    meta = EXPECTED_PRODUCTS["N21_E092"]
    tiles = _manifest(
        tmp_path,
        [
            {
                "grid_id": "N21_E092",
                "product_id": meta["product_id"],
                "dem_tif": meta["dem_tif"],
                "md5_catalogue": meta["md5"],
                "dem_tif_sha256": meta["sha256"],
            },
            {
                "grid_id": "N21_E092",
                "product_id": "00000000-0000-0000-0000-000000000000",
                "dem_tif": "Copernicus_DSM_10_N21_00_E092_00_DEM.tif",
                "md5_catalogue": meta["md5"],
                "dem_tif_sha256": meta["sha256"],
            },
        ],
    )
    (tiles / meta["dem_tif"]).write_bytes(b"tif")
    (tiles / "N21_E092.zip").write_bytes(b"zip")
    with pytest.raises(AcquisitionError, match="duplicate editions"):
        resolve_source_tiles(tmp_path, grid_ids=["N21_E092"])


def test_wrong_product_id_is_rejected(tmp_path: Path) -> None:
    meta = EXPECTED_PRODUCTS["N21_E092"]
    tiles = _manifest(
        tmp_path,
        [
            {
                "grid_id": "N21_E092",
                "product_id": "ffffffff-ffff-ffff-ffff-ffffffffffff",
                "dem_tif": meta["dem_tif"],
                "md5_catalogue": meta["md5"],
                "dem_tif_sha256": meta["sha256"],
            }
        ],
    )
    (tiles / meta["dem_tif"]).write_bytes(b"tif")
    (tiles / "N21_E092.zip").write_bytes(b"zip")
    with pytest.raises(AcquisitionError, match="product id"):
        resolve_source_tiles(tmp_path, grid_ids=["N21_E092"])


def test_checksum_mismatch_stops_processing(tmp_path: Path) -> None:
    tiles = _manifest(tmp_path)
    meta = EXPECTED_PRODUCTS["N21_E092"]
    (tiles / meta["dem_tif"]).write_bytes(b"tif")
    (tiles / "N21_E092.zip").write_bytes(b"zip")
    resolved = resolve_source_tiles(tmp_path, grid_ids=["N21_E092"])
    with pytest.raises(AcquisitionError, match="MD5"):
        verify_source_checksums(resolved)


def test_preview_without_sources_is_blocked(tmp_path: Path) -> None:
    with pytest.raises(AcquisitionError, match=r"No Copernicus DEM|missing|not present|volume"):
        process_terrain_preview(tmp_path, clip_bounds=(92.0, 21.4, 92.6, 22.3))


def _real_data_root() -> Path:
    for candidate in (os.environ.get("BDTWIN_REAL_DATA_ROOT", ""), "/data"):
        if candidate and (Path(candidate) / "raw/copernicus-dem-glo30").is_dir():
            return Path(candidate)
    return Path("/nonexistent")


DATA_ROOT = _real_data_root()


@pytest.mark.skipif(
    not (DATA_ROOT / "raw/copernicus-dem-glo30/evidence/pilot_acquisition_2024_1.json").is_file(),
    reason="Bandarban acquisition manifest is not on this machine",
)
def test_real_bandarban_sources_match_manifest() -> None:
    from app.etl.dem_source import inspect_geotiff, read_vertical_metadata, verify_source_checksums

    sources = resolve_source_tiles(DATA_ROOT, grid_ids=list(BANDARBAN_GRIDS))
    reports = verify_source_checksums(sources)
    assert {row["product_id"] for row in reports} == {
        EXPECTED_PRODUCTS[gid]["product_id"] for gid in BANDARBAN_GRIDS
    }
    for source in sources:
        info = inspect_geotiff(source.dem_tif)
        assert info["width"] == 3601
        assert info["dtype"] == "float32"
        assert info["crs"] == "EPSG:4326"
        assert info["area_or_point"] == "Point"
        assert info["nodata"] is None
        assert info["void_pixels"] == 0
        vertical = read_vertical_metadata(DATA_ROOT, source.grid_id)
        assert vertical["mentions_egm2008"] or vertical["mentions_epsg_3855"]


def test_expected_bandarban_product_ids() -> None:
    assert EXPECTED_PRODUCTS["N21_E092"]["product_id"] == "09ba43b6-06c3-4145-b3ee-18d4ff5e4e89"
    assert EXPECTED_PRODUCTS["N22_E092"]["product_id"] == "463710d2-2564-47d3-9faa-a4ca67ee4856"
    assert (
        hashlib.md5(b"", usedforsecurity=False).hexdigest() != EXPECTED_PRODUCTS["N21_E092"]["md5"]
    )
