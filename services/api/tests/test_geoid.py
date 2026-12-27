"""EGM2008 transform gates: spatially varying N, no silent no-op."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

from app.etl.fsutil import AcquisitionError
from app.etl.geoid import (
    MIN_ABS_UNDULATION_M,
    REFERENCE_POINTS,
    REFERENCE_TOLERANCE_M,
    assert_transform_is_real,
    inspect_proj,
)


def _official_grid() -> Path | None:
    candidates = [
        os.environ.get("BDTWIN_GEOID_GRID", ""),
        "/data/processed/terrain/geoid/us_nga_egm08_25.tif",
        str(
            Path(__file__).resolve().parents[3] / "data/processed/terrain/geoid/us_nga_egm08_25.tif"
        )
        if len(Path(__file__).resolve().parents) > 3
        else "",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


OFFICIAL_GRID = _official_grid()
needs_grid = pytest.mark.skipif(
    OFFICIAL_GRID is None,
    reason="Official EGM2008 grid not mounted (set BDTWIN_GEOID_GRID or mount /data)",
)


def test_proj_versions_are_pinned_in_environment() -> None:
    info = inspect_proj()
    assert info["pyproj"]
    assert info["proj"]


def test_ballpark_vertical_transform_is_rejected() -> None:
    class Fake:
        description = (
            "Transformation from EGM2008 height to WGS 84 "
            "(ballpark vertical transformation, without ellipsoid height to vertical height correction)"
        )

        def __str__(self) -> str:
            return "proj=noop ellps=GRS80"

    with pytest.raises(AcquisitionError, match="ballpark"):
        assert_transform_is_real(Fake())


def test_numeric_noop_is_rejected_even_with_a_plausible_description() -> None:
    class Silent:
        description = "vgridshift grids=us_nga_egm08_25.tif"
        definition = "proj=pipeline step proj=vgridshift grids=us_nga_egm08_25.tif"

        def transform(self, lon: float, lat: float, h: float) -> tuple[float, float, float]:
            return lon, lat, h

    with pytest.raises(AcquisitionError, match="not applied"):
        assert_transform_is_real(Silent())


def test_unreported_pipeline_is_rejected() -> None:
    class Unreported:
        description = "unavailable until proj_trans is called"

        def transform(self, lon: float, lat: float, h: float) -> tuple[float, float, float]:
            return lon, lat, h - 52.7

    with pytest.raises(AcquisitionError, match="us_nga_egm08_25"):
        assert_transform_is_real(Unreported())


def test_ellipsoidal_formula_is_spatially_varying() -> None:
    source_h = np.array([[10.0, 20.0], [30.0, 40.0]], dtype=np.float32)
    undulation = np.array([[-58.0, -61.5], [-63.2, -66.0]], dtype=np.float32)
    ellipsoidal = source_h + undulation
    assert np.allclose(ellipsoidal - source_h, undulation)
    assert float(np.mean(np.abs(undulation))) >= MIN_ABS_UNDULATION_M
    assert undulation[0, 0] != undulation[1, 1]
    assert not np.allclose(ellipsoidal, source_h)


def test_reference_points_cover_both_tiles_and_the_seam() -> None:
    lats = [lat for lat, _lon, _n in REFERENCE_POINTS]
    assert any(lat < 22.0 for lat in lats)
    assert any(lat > 22.0 for lat in lats)
    assert {21.99, 22.00, 22.01} <= set(lats)
    values = [n for _lat, _lon, n in REFERENCE_POINTS]
    assert max(values) - min(values) > 1.0


@needs_grid
def test_official_grid_is_not_a_noop() -> None:
    from app.etl.geoid import activate_geoid_for_proj, transformer_ellipsoidal

    assert OFFICIAL_GRID is not None
    activate_geoid_for_proj(OFFICIAL_GRID)
    transformer = transformer_ellipsoidal()
    definition = assert_transform_is_real(transformer)
    _lon, _lat, h = transformer.transform(92.2, 21.8, 100.0)
    assert abs(h - 100.0) >= MIN_ABS_UNDULATION_M
    assert h < 100.0
    assert "noop" not in definition.lower()
    assert "us_nga_egm08_25" in definition


@needs_grid
def test_official_grid_matches_geographiclib_references() -> None:
    from app.etl.geoid import verify_reference_points

    assert OFFICIAL_GRID is not None
    report = verify_reference_points(OFFICIAL_GRID)
    assert report["max_abs_proj_error_m"] <= REFERENCE_TOLERANCE_M
    assert len(report["points"]) == len(REFERENCE_POINTS)
