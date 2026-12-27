"""EGM2008 geoid undulation and ellipsoidal-height conversion.

Source Copernicus GLO-30 heights are EGM2008 / EPSG:3855 (H). Cesium requires WGS84
ellipsoidal heights (h):

    h = H + N

N is sampled from the official NGA EGM2008 2.5′ grid distributed by PROJ
(``us_nga_egm08_25.tif``). A constant offset is refused. A silent no-op transform is
treated as a hard failure.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np

from app.etl.fsutil import AcquisitionError, assert_space, download_file, sha256_file

EGM2008_NAME = "us_nga_egm08_25.tif"
EGM2008_URL = "https://cdn.proj.org/us_nga_egm08_25.tif"
# Official PROJ CDN / PROJ-data object (NGA EGM2008 2.5 arc-minute, Public Domain per
# PROJ-data us_nga/us_nga_README.txt). Size and SHA-256 match cdn.proj.org/files.geojson
# and the bytes fetched on 2026-10-25.
EGM2008_SHA256 = "4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a"
EGM2008_BYTES = 80_585_622
EGM2008_PINNED = True
EGM2008_LICENSE = "Public Domain (US NGA), per PROJ-data us_nga/us_nga_README.txt"
MIN_ABS_UNDULATION_M = 5.0
QA_TOLERANCE_M = 0.25
# Independent EGM2008 N (lat, lon, metres) from GeographicLib GeoidEval 2.5.2
# (egm2008-1 1' grid, cubic interpolation, ~1 mm RMS), retrieved 2026-10-25T16:39:23Z.
# Covers both source cells and both sides of the 22°N seam. PROJ samples the 2.5' grid
# bilinearly, so a few centimetres of disagreement is expected; REFERENCE_TOLERANCE_M
# bounds that interpolation difference, not survey accuracy.
REFERENCE_SOURCE = "GeographicLib GeoidEval 2.5.2 (egm2008-1, cubic)"
REFERENCE_POINTS = (
    (21.20, 92.05, -53.2349),
    (21.50, 92.20, -52.6379),
    (21.80, 92.20, -52.7125),
    (21.80, 92.35, -51.9726),
    (21.99, 92.50, -51.3201),
    (22.00, 92.50, -51.3336),
    (22.01, 92.50, -51.3453),
    (22.00, 92.20, -52.7519),
    (22.20, 92.35, -52.2088),
    (22.35, 92.65, -51.4140),
    (22.40, 92.10, -53.0011),
    (21.40, 92.60, -51.1373),
)
REFERENCE_TOLERANCE_M = 0.10


def geoid_dir(data_root: Path) -> Path:
    return data_root / "processed" / "terrain" / "geoid"


def geoid_path(data_root: Path) -> Path:
    return geoid_dir(data_root) / EGM2008_NAME


def _require_pyproj() -> Any:
    try:
        import pyproj
    except ImportError as exc:  # pragma: no cover
        raise AcquisitionError(f"pyproj is required for the EGM2008 transform: {exc}") from exc
    return pyproj


def inspect_proj() -> dict[str, Any]:
    pyproj = _require_pyproj()
    return {
        "pyproj": pyproj.__version__,
        "proj": pyproj.proj_version_str,
        "proj_data": pyproj.datadir.get_data_dir(),
    }


def ensure_egm2008_grid(data_root: Path) -> dict[str, Any]:
    """Place the official PROJ EGM2008 grid under derived data. Never writes to data/raw."""
    from app.config import get_settings
    from app.etl.volume import verify_data_root

    try:
        expected_uuid = get_settings().data_volume_uuid
    except Exception:  # pragma: no cover
        expected_uuid = None
    verify_data_root(data_root, expected_uuid=expected_uuid)
    dest = geoid_path(data_root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 1_000_000:
        digest = sha256_file(dest)
        if EGM2008_PINNED and digest != EGM2008_SHA256:
            raise AcquisitionError(
                f"{dest} SHA-256 {digest} does not match the pinned PROJ grid {EGM2008_SHA256}"
            )
        _validate_geoid_raster(dest)
        return {
            "path": str(dest),
            "reused": True,
            "sha256": digest,
            "bytes": dest.stat().st_size,
            "url": EGM2008_URL,
            "name": EGM2008_NAME,
            "license": EGM2008_LICENSE,
            "pinned": EGM2008_PINNED,
            "proj": inspect_proj(),
            "reference_check": verify_reference_points(dest),
        }
    assert_space(dest.parent, 90 * 1024**2)
    fetched = download_file(
        EGM2008_URL,
        dest,
        expected_sha256=EGM2008_SHA256 if EGM2008_PINNED else None,
        timeout=180.0,
    )
    digest = str(fetched["sha256"])
    if dest.stat().st_size < 1_000_000:
        raise AcquisitionError(f"EGM2008 grid {dest} is too small to be us_nga_egm08_25.tif")
    _validate_geoid_raster(dest)
    return {
        "path": str(dest),
        "reused": bool(fetched.get("reused")),
        "sha256": digest,
        "bytes": dest.stat().st_size,
        "url": EGM2008_URL,
        "name": EGM2008_NAME,
        "license": EGM2008_LICENSE,
        "proj": inspect_proj(),
        "pinned": EGM2008_PINNED,
        "reference_check": verify_reference_points(dest),
    }


def _validate_geoid_raster(path: Path) -> None:
    import rasterio

    with rasterio.open(path) as dataset:
        if dataset.count < 1:
            raise AcquisitionError(f"{path.name} has no bands")
        if dataset.crs is None or dataset.crs.to_epsg() not in {4326, 4979}:
            raise AcquisitionError(f"{path.name} CRS is {dataset.crs}; expected geographic WGS 84")
        west, south, east, north = dataset.bounds
        if not (west <= 91.9 and east >= 92.8 and south <= 21.0 and north >= 22.5):
            raise AcquisitionError(f"{path.name} bounds {dataset.bounds} do not cover Bandarban")
        sample = dataset.read(1, out_shape=(1, min(dataset.height, 64), min(dataset.width, 64)))
        finite = sample[np.isfinite(sample)]
        if finite.size == 0:
            raise AcquisitionError(f"{path.name} contains no finite undulation values")


def verify_reference_points(grid: Path) -> dict[str, Any]:
    """Compare the PROJ pipeline against independent GeographicLib EGM2008 values.

    Checks the grid content, lon/lat axis order, and the sign of h = H + N over
    Bandarban. A ballpark pipeline returns h = H (N = 0) and fails here.
    """
    activate_geoid_for_proj(grid)
    transformer = transformer_ellipsoidal()
    rows: list[dict[str, Any]] = []
    for lat, lon, expected in REFERENCE_POINTS:
        _x, _y, h = transformer.transform(lon, lat, 100.0)
        n_proj = float(h) - 100.0
        row = {
            "lat": lat,
            "lon": lon,
            "reference_N_m": expected,
            "proj_N_m": n_proj,
            "proj_error_m": n_proj - expected,
        }
        rows.append(row)
        if abs(n_proj - expected) > REFERENCE_TOLERANCE_M:
            raise AcquisitionError(
                f"PROJ EGM2008 at {lat},{lon} gave N={n_proj:.3f} m; {REFERENCE_SOURCE} "
                f"gives {expected:.3f} m (tolerance {REFERENCE_TOLERANCE_M} m)."
            )
    pipeline = assert_transform_is_real(transformer)
    return {
        "reference": REFERENCE_SOURCE,
        "pipeline": pipeline,
        "tolerance_m": REFERENCE_TOLERANCE_M,
        "max_abs_proj_error_m": max(abs(r["proj_error_m"]) for r in rows),
        "points": rows,
    }


def activate_geoid_for_proj(grid: Path) -> None:
    pyproj = _require_pyproj()
    pyproj.datadir.append_data_dir(str(grid.parent))
    os.environ["PROJ_NETWORK"] = "OFF"


def undulation_at(grid: Path, lon: float, lat: float) -> float:
    import rasterio
    from rasterio.sample import sample_gen

    with rasterio.open(grid) as dataset:
        value = next(sample_gen(dataset, [(lon, lat)]))[0]
    if not np.isfinite(value):
        raise AcquisitionError(f"EGM2008 undulation is not finite at {lon},{lat}")
    return float(value)


def transformer_ellipsoidal() -> Any:
    """The EGM2008 grid pipeline, chosen explicitly from PROJ's candidate operations.

    ``Transformer.from_crs`` can fall back to a ballpark ``noop`` at run time and does not
    report which operation it used, so the vgridshift operation is selected by name.
    """
    _require_pyproj()
    from pyproj.transformer import TransformerGroup

    group = TransformerGroup("EPSG:4326+3855", "EPSG:4979", always_xy=True)
    for candidate in group.transformers:
        definition = candidate.definition or ""
        if "vgridshift" in definition and EGM2008_NAME in definition:
            return candidate
    raise AcquisitionError(
        f"PROJ has no available vgridshift operation using {EGM2008_NAME}. "
        "Refusing the ballpark EGM2008 → WGS 84 fallback."
    )


PROBE_POINT = (92.20, 21.80, 100.0)


def assert_transform_is_real(transformer: Any) -> str:
    """Reject ballpark/no-op vertical pipelines.

    PROJ only reports the selected operation after proj_trans has run, so a probe
    transform over Bandarban is executed first and its numeric shift is checked too.
    """
    probe_shift: float | None = None
    if callable(getattr(transformer, "transform", None)):
        lon, lat, height = PROBE_POINT
        _x, _y, h = transformer.transform(lon, lat, height)
        probe_shift = float(h) - height
    definition = ""
    for attr in ("description", "definition"):
        value = getattr(transformer, attr, None)
        if value:
            definition += str(value)
    definition += str(transformer)
    if "ballpark" in definition.lower() or "noop" in definition.lower():
        raise AcquisitionError(
            "PROJ selected a ballpark/no-op vertical transform. The EGM2008 grid was not applied. "
            f"Definition: {definition}"
        )
    if probe_shift is not None and abs(probe_shift) < MIN_ABS_UNDULATION_M:
        raise AcquisitionError(
            f"PROJ vertical shift at {PROBE_POINT[:2]} is {probe_shift:.3f} m; EGM2008 N over "
            "Bandarban is about -52 m. The geoid grid was not applied."
        )
    if "unavailable" in definition.lower() or "us_nga_egm08_25" not in definition:
        raise AcquisitionError(
            f"PROJ did not report the us_nga_egm08_25 grid in its pipeline: {definition}"
        )
    return definition


def apply_vertical_transform(
    source_h: np.ndarray,
    transform: Any,
    *,
    grid: Path,
    src_crs: str = "EPSG:4326",
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Return (ellipsoidal h, undulation N, metadata) on the DEM pixel grid."""
    import rasterio
    from rasterio.crs import CRS
    from rasterio.warp import Resampling, reproject

    activate_geoid_for_proj(grid)
    pipeline = assert_transform_is_real(transformer_ellipsoidal())
    height, width = source_h.shape
    undulation = np.empty((height, width), dtype=np.float32)
    with rasterio.open(grid) as geoid:
        reproject(
            source=rasterio.band(geoid, 1),
            destination=undulation,
            src_transform=geoid.transform,
            src_crs=geoid.crs,
            dst_transform=transform,
            dst_crs=CRS.from_string(src_crs),
            resampling=Resampling.bilinear,
        )
    if not np.isfinite(undulation).any():
        raise AcquisitionError("reprojected EGM2008 undulation is empty")
    mean_abs = float(np.nanmean(np.abs(undulation)))
    if mean_abs < MIN_ABS_UNDULATION_M:
        raise AcquisitionError(
            f"mean |N| is {mean_abs:.3f} m; EGM2008 over Bandarban is tens of metres. "
            "The geoid grid was not applied."
        )
    ellipsoidal = np.asarray(source_h, dtype=np.float32) + undulation
    return (
        ellipsoidal,
        undulation,
        {
            "pipeline": pipeline,
            "mean_abs_undulation_m": mean_abs,
            "undulation_min_m": float(np.nanmin(undulation)),
            "undulation_max_m": float(np.nanmax(undulation)),
            "proj": inspect_proj(),
            "grid": grid.name,
            "grid_sha256": sha256_file(grid),
            "formula": "h = H + N",
        },
    )


def datum_qa_samples(
    source_h: np.ndarray,
    ellipsoidal: np.ndarray,
    undulation: np.ndarray,
    transform: Any,
    *,
    grid: Path,
    points: tuple[tuple[float, float, float], ...] = REFERENCE_POINTS,
) -> list[dict[str, Any]]:
    """Per-pixel check that the applied N matches PROJ and GeographicLib.

    For each reference point inside the clip: h - H must equal the applied N exactly
    (float32), the applied N must match a PROJ vgridshift at the same pixel coordinate,
    and both must match the independent GeographicLib EGM2008 value, each to
    REFERENCE_TOLERANCE_M.
    """
    from rasterio.transform import rowcol, xy

    activate_geoid_for_proj(grid)
    transformer = transformer_ellipsoidal()
    assert_transform_is_real(transformer)
    rows: list[dict[str, Any]] = []
    height, width = source_h.shape
    for lat, lon, reference in points:
        row, col = rowcol(transform, lon, lat)
        if not (0 <= row < height and 0 <= col < width):
            continue
        px_lon, px_lat = xy(transform, row, col)
        h_src = float(source_h[row, col])
        n_applied = float(undulation[row, col])
        h_out = float(ellipsoidal[row, col])
        _x, _y, h_proj = transformer.transform(px_lon, px_lat, h_src)
        n_proj = float(h_proj) - h_src
        checks = {
            "h_minus_H_vs_applied_N": (h_out - h_src) - n_applied,
            "applied_N_vs_proj_N": n_applied - n_proj,
            "applied_N_vs_reference_N": n_applied - reference,
        }
        for name, residual in checks.items():
            limit = QA_TOLERANCE_M if name == "h_minus_H_vs_applied_N" else REFERENCE_TOLERANCE_M
            if abs(residual) > limit:
                raise AcquisitionError(
                    f"datum QA {name} failed at {lat},{lon}: residual {residual:.4f} m "
                    f"(limit {limit} m)"
                )
        rows.append(
            {
                "lat": lat,
                "lon": lon,
                "pixel_lon": float(px_lon),
                "pixel_lat": float(px_lat),
                "H_m": h_src,
                "N_applied_m": n_applied,
                "N_proj_m": n_proj,
                "N_reference_m": reference,
                "h_m": h_out,
                "residuals_m": checks,
            }
        )
    if len(rows) < 3:
        raise AcquisitionError("datum QA could not sample enough points inside the clip")
    return rows
