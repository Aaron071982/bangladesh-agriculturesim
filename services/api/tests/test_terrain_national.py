"""Unit tests for Stage 2D-D nationwide 3D terrain orchestration and safety gates."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.config import Settings
from app.etl.fsutil import AcquisitionError
from app.etl.terrain_national import (
    NATIONAL_INVENTORY_REL,
    acquire_national_batch,
    build_national_job_config,
    national_terrain_coverage,
)


def _write_mini_inventory(root: Path) -> None:
    inv = root / NATIONAL_INVENTORY_REL
    inv.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "bdtwin.national_dem_inventory.v1",
        "edition": "2024_1",
        "cells": [
            {
                "grid_id": "N21_E092",
                "product_id": "11111111-1111-1111-1111-111111111111",
                "edition": "2024_1",
                "content_length": 110_000_000,
                "checksums": {"md5": "a" * 32, "blake3": "b" * 64},
                "land_intersecting_bangladesh": True,
                "land_km2": 3200.5,
                "acquired_on_disk": True,
                "dem_tif": "Copernicus_DSM_10_N21_00_E092_00_DEM.tif",
            },
            {
                "grid_id": "N20_E092",
                "product_id": "22222222-2222-2222-2222-222222222222",
                "edition": "2024_1",
                "content_length": 110_100_654,
                "checksums": {"md5": "c" * 32, "blake3": "d" * 64},
                "land_intersecting_bangladesh": True,
                "land_km2": 192.52,
                "acquired_on_disk": False,
                "dem_tif": "Copernicus_DSM_10_N20_00_E092_00_DEM.tif",
            },
            {
                "grid_id": "N20_E087",
                "product_id": "33333333-3333-3333-3333-333333333333",
                "edition": "2024_1",
                "content_length": 108_000_000,
                "checksums": {"md5": "e" * 32, "blake3": "f" * 64},
                "land_intersecting_bangladesh": False,
                "land_km2": 0.0,
                "acquired_on_disk": False,
                "dem_tif": "Copernicus_DSM_10_N20_00_E087_00_DEM.tif",
            },
        ],
    }
    inv.write_text(json.dumps(payload), encoding="utf-8")


def test_national_terrain_coverage_and_job_config(tmp_path: Path, unit_settings: Settings) -> None:
    _write_mini_inventory(tmp_path)
    cov = national_terrain_coverage(tmp_path, unit_settings)
    assert cov["status"] == "partial_pilot_only"
    assert cov["total_catalogue_cells"] == 3
    assert cov["total_land_cells"] == 2
    assert cov["acquired_land_cells"] == 1
    assert cov["missing_land_cells"] == 1
    assert cov["missing_download_bytes"] == 110_100_654
    assert cov["immutable_pilot_release"] == "bandarban-2024-1-v2"
    assert cov["cdse_credentials_configured"] is False

    cfg = build_national_job_config(tmp_path)
    assert cfg.grid_ids == ("N20_E092", "N21_E092")
    assert cfg.auto_publish is False
    assert cfg.processing_mode == "trial"
    assert cfg.release_prefix.startswith("trial-")


def test_national_batch_refuses_without_cdse_credentials(
    tmp_path: Path, unit_settings: Settings
) -> None:
    _write_mini_inventory(tmp_path)
    no_cred = unit_settings.model_copy(update={"cdse_username": None, "cdse_password": None})
    with pytest.raises(AcquisitionError, match="CDSE_USERNAME"):
        acquire_national_batch(tmp_path, no_cred, batch_size=1)


def test_national_coverage_graceful_when_inventory_missing(
    tmp_path: Path, unit_settings: Settings
) -> None:
    cov = national_terrain_coverage(tmp_path, unit_settings)
    assert cov["status"] == "inventory_unavailable"
    assert cov["total_land_cells"] == 27
    assert cov["acquired_land_cells"] == 0
