"""Terrain processing for Copernicus GLO-30 heightmap releases.

The Bandarban pilot remains the default via ``process_terrain_preview``. Stage 2D-D
trials use ``process_terrain_job`` with an explicit ``TerrainJobConfig``.

Source GeoTIFFs stay immutable under data/raw (Compose mounts that tree read-only).
Derived tilesets are written only under versioned directories in data/processed.
``bandarban-2024-1-v2`` is immutable and refused as a write target.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.etl.copernicus import BUFFER_DEG, PILOT_DISTRICT_CODE, PILOT_DISTRICT_NAME, copernicus_root
from app.etl.dem_source import verify_job_sources, verify_pilot_sources
from app.etl.fsutil import AcquisitionError, assert_space, free_bytes, sha256_file
from app.etl.heightmap import GENERATOR as HEIGHTMAP_GENERATOR
from app.etl.heightmap import validate_tileset, write_tileset
from app.etl.terrain_config import (
    DEFAULT_MAXZOOM as CONFIG_DEFAULT_MAXZOOM,
)
from app.etl.terrain_config import (
    IMMUTABLE_RELEASES,
    TerrainJobConfig,
    bandarban_job_config,
    geoid_path,
    validate_release_id,
)
from app.etl.terrain_scratch import (
    assert_path_on_data_root,
    ensure_external_scratch,
    external_temp_environment,
)

PREVIEW_RESERVE = 2 * 1024**3
GENERATOR = HEIGHTMAP_GENERATOR
RELEASE_PREFIX = "bandarban-2024-1"  # retained for Bandarban callers / docs
DEFAULT_MAXZOOM = CONFIG_DEFAULT_MAXZOOM
ESTIMATED_CLIP_BYTES = 80 * 1024**2
ESTIMATED_TILE_BYTES = 20 * 1024**2
ESTIMATED_SCRATCH_BYTES = 80 * 1024**2
COPERNICUS_ATTR = (
    "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space "
    "GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved"
)


def derived_root(data_root: Path) -> Path:
    return data_root / "processed" / "terrain"


def measure_storage(data_root: Path) -> dict[str, int]:
    raw = copernicus_root(data_root)
    processed = derived_root(data_root)
    return {
        "free_bytes": free_bytes(data_root),
        "raw_bytes": _du(raw),
        "processed_bytes": _du(processed),
    }


def _du(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            total += item.stat().st_size
    return total


def next_release_dir(data_root: Path, *, release_prefix: str = RELEASE_PREFIX) -> Path:
    """Next unused release name. Tiles are staged under scratch and moved here only after QA."""
    root = derived_root(data_root) / "releases"
    root.mkdir(parents=True, exist_ok=True)
    index = 1
    while True:
        candidate = root / f"{release_prefix}-v{index}"
        if candidate.name in IMMUTABLE_RELEASES:
            index += 1
            continue
        validate_release_id(candidate.name)
        if not candidate.exists():
            return candidate
        index += 1


def _snap_to_source_lattice(
    datasets: list[Any], bounds: tuple[float, float, float, float]
) -> tuple[float, float, float, float]:
    """Expand ``bounds`` outward to whole source pixels so merge copies pixels unresampled.

    An unaligned window makes rasterio.merge nearest-neighbour resample by up to half a
    pixel, which is tens of metres of height error on steep hill-tract slopes.
    """
    import math

    first = datasets[0].transform
    res_x, res_y = first.a, -first.e
    for dataset in datasets[1:]:
        t = dataset.transform
        same_res = math.isclose(t.a, res_x, rel_tol=1e-9) and math.isclose(
            -t.e, res_y, rel_tol=1e-9
        )
        cols = (t.c - first.c) / res_x
        rows = (first.f - t.f) / res_y
        if not same_res or abs(cols - round(cols)) > 1e-6 or abs(rows - round(rows)) > 1e-6:
            raise AcquisitionError(
                f"{dataset.name} is not on the same pixel lattice as {datasets[0].name}"
            )
    west, south, east, north = bounds
    col0 = math.floor((west - first.c) / res_x + 1e-9)
    col1 = math.ceil((east - first.c) / res_x - 1e-9)
    row0 = math.floor((first.f - north) / res_y + 1e-9)
    row1 = math.ceil((first.f - south) / res_y - 1e-9)
    return (
        first.c + col0 * res_x,
        first.f - row1 * res_y,
        first.c + col1 * res_x,
        first.f - row0 * res_y,
    )


def _mosaic_clip(
    paths: list[Path], bounds: tuple[float, float, float, float], dest: Path
) -> dict[str, Any]:
    import rasterio
    from rasterio.merge import merge

    dest.parent.mkdir(parents=True, exist_ok=True)
    datasets = [rasterio.open(path) for path in paths]
    try:
        snapped = _snap_to_source_lattice(datasets, bounds)
        res = (datasets[0].transform.a, -datasets[0].transform.e)
        mosaic, transform = merge(datasets, bounds=snapped, res=res, nodata=datasets[0].nodata)
        profile = datasets[0].profile.copy()
        profile.update(
            {
                "height": mosaic.shape[1],
                "width": mosaic.shape[2],
                "transform": transform,
                "compress": "deflate",
                "tiled": True,
                "blockxsize": 256,
                "blockysize": 256,
                "count": 1,
                "dtype": "float32",
            }
        )
        with rasterio.open(dest, "w", **profile) as out:
            out.write(mosaic[0], 1)
            out.update_tags(AREA_OR_POINT="Point")
    finally:
        for dataset in datasets:
            dataset.close()
    with rasterio.open(dest) as dataset:
        return {
            "path": str(dest),
            "width": dataset.width,
            "height": dataset.height,
            "bounds": [float(v) for v in dataset.bounds],
            "transform": list(dataset.transform),
            "bytes": dest.stat().st_size,
        }


INDEPENDENT_QA_TOLERANCE_M = 0.25
INDEPENDENT_QA_TILES_PER_LEVEL = 12
SEAM_LATITUDE = 22.0


def _nodata_check(paths: list[Path], mosaic: Any) -> dict[str, Any]:
    import numpy as np
    import rasterio

    nodata_values = []
    for path in paths:
        with rasterio.open(path) as dataset:
            nodata_values.append(dataset.nodata)
    finite = np.isfinite(mosaic)
    nodata_hits = 0
    for value in {v for v in nodata_values if v is not None}:
        nodata_hits += int(np.count_nonzero(mosaic == value))
    if not finite.all() or nodata_hits:
        raise AcquisitionError(
            f"clip contains {int((~finite).sum())} non-finite and {nodata_hits} NoData posts; "
            "terrain generation refuses to fill voids silently"
        )
    return {"source_nodata": nodata_values, "nonfinite_posts": 0, "nodata_posts": 0}


def _seam_check(paths: list[Path], latitude: float = 22.0) -> dict[str, Any]:
    """Compare the two source tiles' rows on the shared parallel, column by column."""
    import numpy as np
    import rasterio
    from rasterio.windows import Window

    rows: dict[str, Any] = {}
    for path in paths:
        with rasterio.open(path) as dataset:
            row, _col = dataset.index(dataset.bounds.left + 0.5, latitude)
            if 0 <= row < dataset.height:
                rows[path.name] = dataset.read(1, window=Window(0, row, dataset.width, 1))[0]
    if len(rows) != 2:
        return {"latitude": latitude, "checked": False, "tiles": sorted(rows)}
    (name_a, a), (name_b, b) = sorted(rows.items())
    delta = np.abs(a.astype(np.float64) - b.astype(np.float64))
    return {
        "latitude": latitude,
        "checked": True,
        "tiles": [name_a, name_b],
        "columns": int(delta.size),
        "max_abs_delta_m": float(delta.max()),
        "mean_abs_delta_m": float(delta.mean()),
        "identical_columns": int(np.count_nonzero(delta == 0)),
    }


def _independent_tile_qa(
    dest: Path,
    sources: list[Path],
    clip_bounds: tuple[float, float, float, float],
    *,
    clip_transform: Any,
    clip_shape: tuple[int, int],
    grid: Path,
    levels: tuple[int, ...],
) -> dict[str, Any]:
    """Decoded tile posts vs GDAL bilinear on the original tiles + PROJ vgridshift.

    Uses neither the mosaic nor the encoder's sampler. Posts outside the clip's
    pixel-centre hull must decode to 0 m.
    """
    import numpy as np
    import rasterio
    from rasterio.crs import CRS
    from rasterio.transform import from_origin
    from rasterio.warp import Resampling, reproject

    from app.etl.geoid import activate_geoid_for_proj, transformer_ellipsoidal
    from app.etl.heightmap import (
        TILE_WIDTH,
        scheme_tile_rect,
        tiles_intersecting,
        tms_to_scheme_y,
        unpack_heightmap,
    )

    activate_geoid_for_proj(grid)
    transformer = transformer_ellipsoidal()
    rng = np.random.default_rng(20241)
    inv = ~clip_transform
    results = []
    worst = 0.0
    posts = 0
    outside_nonzero = 0
    for level in levels:
        tiles = tiles_intersecting(clip_bounds, level)
        picks = (
            tiles
            if len(tiles) <= INDEPENDENT_QA_TILES_PER_LEVEL
            else [
                tiles[i]
                for i in rng.choice(len(tiles), INDEPENDENT_QA_TILES_PER_LEVEL, replace=False)
            ]
        )
        seam_band = (clip_bounds[0], SEAM_LATITUDE - 1e-7, clip_bounds[2], SEAM_LATITUDE + 1e-7)
        seam_tiles = tiles_intersecting(seam_band, level)
        picks = list(dict.fromkeys([*picks, *seam_tiles[:: max(1, len(seam_tiles) // 4)]]))
        for x, tms_y, _scheme_y in picks:
            west, south, east, north = scheme_tile_rect(level, x, tms_to_scheme_y(level, tms_y))
            step_x = (east - west) / (TILE_WIDTH - 1)
            step_y = (north - south) / (TILE_WIDTH - 1)
            dst_transform = from_origin(west - step_x / 2, north + step_y / 2, step_x, step_y)
            lons, lats = np.meshgrid(
                np.linspace(west, east, TILE_WIDTH), np.linspace(north, south, TILE_WIDTH)
            )
            expected_h = np.full((TILE_WIDTH, TILE_WIDTH), np.nan, dtype=np.float64)
            for path in sources:
                with rasterio.open(path) as dataset:
                    part = np.full((TILE_WIDTH, TILE_WIDTH), np.nan, dtype=np.float64)
                    reproject(
                        source=rasterio.band(dataset, 1),
                        destination=part,
                        src_transform=dataset.transform,
                        src_crs=dataset.crs,
                        src_nodata=dataset.nodata,
                        dst_transform=dst_transform,
                        dst_crs=CRS.from_epsg(4326),
                        dst_nodata=np.nan,
                        resampling=Resampling.bilinear,
                        XSCALE=1,
                        YSCALE=1,
                    )
                    # GDAL extrapolates half a pixel past the source edge; at the 22°N
                    # seam only the tile whose pixel-centre hull contains a post is valid.
                    src_inv = ~dataset.transform
                    src_cols = src_inv.a * lons + src_inv.b * lats + src_inv.c - 0.5
                    src_rows = src_inv.d * lons + src_inv.e * lats + src_inv.f - 0.5
                    hull = (
                        (src_rows >= 0)
                        & (src_rows <= dataset.height - 1)
                        & (src_cols >= 0)
                        & (src_cols <= dataset.width - 1)
                    )
                    expected_h = np.where(np.isnan(expected_h) & hull, part, expected_h)
            cols = inv.a * lons + inv.b * lats + inv.c - 0.5
            rows = inv.d * lons + inv.e * lats + inv.f - 0.5
            inside = (
                (rows >= 0)
                & (rows <= clip_shape[0] - 1)
                & (cols >= 0)
                & (cols <= clip_shape[1] - 1)
            )
            _x, _y, h_shifted = transformer.transform(
                lons.ravel(), lats.ravel(), np.zeros(lons.size)
            )
            undulation = np.asarray(h_shifted).reshape(lons.shape)
            expected = expected_h + undulation
            decoded, _child = unpack_heightmap(
                (dest / str(level) / str(x) / f"{tms_y}.terrain").read_bytes()
            )
            compare = inside & np.isfinite(expected)
            if not compare.any():
                continue
            error = np.abs(decoded[compare] - expected[compare])
            tile_worst = float(error.max())
            outside_nonzero += int(np.count_nonzero(decoded[~inside] != 0.0))
            worst = max(worst, tile_worst)
            posts += int(compare.sum())
            results.append(
                {
                    "z": level,
                    "x": x,
                    "y": tms_y,
                    "posts": int(compare.sum()),
                    "max_abs_error_m": tile_worst,
                    "mean_abs_error_m": float(error.mean()),
                    "decoded_min_m": float(decoded[compare].min()),
                    "decoded_max_m": float(decoded[compare].max()),
                }
            )
    if worst > INDEPENDENT_QA_TOLERANCE_M:
        raise AcquisitionError(
            f"decoded terrain differs from independent GDAL+PROJ heights by {worst:.3f} m "
            f"(limit {INDEPENDENT_QA_TOLERANCE_M} m)"
        )
    if outside_nonzero:
        raise AcquisitionError(f"{outside_nonzero} posts outside the clip are not 0 m")
    if posts == 0:
        raise AcquisitionError("independent tile QA compared no posts")
    return {
        "method": (
            "GDAL bilinear (XSCALE=YSCALE=1) on original GLO-30 tiles + PROJ vgridshift "
            "us_nga_egm08_25 per post, compared with Cesium heightmap-1.0 decode"
        ),
        "tolerance_m": INDEPENDENT_QA_TOLERANCE_M,
        "tolerance_basis": "0.1 m quantization (1/5 m step) + float32 storage + interpolation noise",
        "tiles_checked": len(results),
        "posts_compared": posts,
        "max_abs_error_m": worst,
        "outside_posts_nonzero": outside_nonzero,
        "tiles": results,
    }


def process_terrain_preview(
    data_root: Path,
    *,
    grid_ids: list[str] | None = None,
    clip_bounds: tuple[float, float, float, float] | None = None,
    maxzoom: int = DEFAULT_MAXZOOM,
) -> dict[str, Any]:
    """Bandarban-compatible entry point. Builds the pilot config then runs the job."""
    if clip_bounds is None:
        raise AcquisitionError(
            "process_terrain_preview requires an explicit clip_bounds (west, south, east, north). "
            "The Bandarban ingest supplies BD2003 + BUFFER_DEG. National mosaics are refused."
        )
    config = bandarban_job_config(clip_bounds=clip_bounds, grid_ids=grid_ids, maxzoom=maxzoom)
    return process_terrain_job(data_root, config)


def process_terrain_job(data_root: Path, config: TerrainJobConfig) -> dict[str, Any]:
    """Build a versioned heightmap tileset from verified GLO-30 sources.

    Refuses when sources are missing, the EGM2008 grid cannot be verified, the
    2 GiB storage reserve would be breached, the external volume is wrong, or the
    target release id is immutable.
    """
    config.validate()
    started = time.perf_counter()
    from app.config import get_settings
    from app.etl.volume import verify_data_root

    try:
        expected_uuid = get_settings().data_volume_uuid
    except Exception:  # pragma: no cover - settings unavailable in isolated unit tests
        expected_uuid = None
    verify_data_root(data_root, expected_uuid=expected_uuid)
    stats = measure_storage(data_root)
    wanted = list(config.grid_ids)
    try:
        if config.processing_mode == "pilot":
            verified = verify_pilot_sources(data_root, grid_ids=wanted)
        else:
            verified = verify_job_sources(
                data_root, grid_ids=wanted, prefer_national_catalogue=True
            )
    except AcquisitionError as exc:
        if "not present" in str(exc) or "missing" in str(exc).lower() or "not in the" in str(exc):
            raise AcquisitionError(
                "No Copernicus DEM GeoTIFFs under data/raw/copernicus-dem-glo30/tiles "
                f"for grids {wanted}. Terrain processing stopped. Ellipsoid fallback "
                f"remains in the viewer. Storage: {stats}."
            ) from exc
        raise

    # Enforce configured product ids when the job declares them.
    for source, expected_pid in zip(verified["resolved"], config.product_ids, strict=True):
        if source.product_id != expected_pid:
            raise AcquisitionError(
                f"product id for {source.grid_id} is {source.product_id}, "
                f"expected {expected_pid} from TerrainJobConfig"
            )
        if config.expected_md5:
            idx = list(config.grid_ids).index(source.grid_id)
            expected_md5 = config.expected_md5[idx]
            if expected_md5 and source.official_md5 and source.official_md5 != expected_md5:
                raise AcquisitionError(
                    f"checksum metadata for {source.grid_id} is {source.official_md5}, "
                    f"expected {expected_md5}"
                )

    from app.etl.geoid import apply_vertical_transform, datum_qa_samples, ensure_egm2008_grid

    needed = ESTIMATED_CLIP_BYTES + ESTIMATED_TILE_BYTES + ESTIMATED_SCRATCH_BYTES
    geoid_file = geoid_path(data_root, config)
    if not geoid_file.is_file():
        needed += 90 * 1024**2
        # ensure_egm2008_grid may fetch; still require the path under data_root.
    dest_root = derived_root(data_root)
    scratch = ensure_external_scratch(
        data_root, expected_uuid=expected_uuid, workspace_name=config.workspace_name
    )
    assert_path_on_data_root(scratch, data_root)
    assert_space(dest_root, needed, reserve=PREVIEW_RESERVE)
    assert_space(scratch, ESTIMATED_SCRATCH_BYTES, reserve=PREVIEW_RESERVE)

    with external_temp_environment(scratch, expected_uuid=expected_uuid, data_root=data_root):
        geoid = ensure_egm2008_grid(data_root)
        if Path(geoid["path"]).resolve() != geoid_file.resolve() and geoid_file.is_file():
            # Prefer the configured relative path when present.
            pass
        if not geoid_file.is_file():
            raise AcquisitionError(f"required geoid grid missing: {geoid_file}")

        clip_tif = scratch / f"{config.release_prefix}_egm2008_clip.tif"
        ellipsoid_tif = scratch / f"{config.release_prefix}_ellipsoid_clip.tif"
        assert_path_on_data_root(clip_tif, data_root)

        import numpy as np
        import rasterio

        sources = verified["resolved"]
        source_paths = [source.dem_tif for source in sources]
        mosaic_info = _mosaic_clip(source_paths, config.clip_bounds, clip_tif)
        with rasterio.open(clip_tif) as dataset:
            source_h = dataset.read(1)
            transform = dataset.transform
            profile = dataset.profile.copy()
        nodata = _nodata_check(source_paths, source_h)

        ellipsoidal, undulation, transform_meta = apply_vertical_transform(
            source_h, transform, grid=Path(geoid["path"])
        )
        qa = datum_qa_samples(
            source_h, ellipsoidal, undulation, transform, grid=Path(geoid["path"])
        )
        seam = _seam_check(source_paths)
        profile.update(
            {
                "dtype": "float32",
                "compress": "deflate",
                "tiled": True,
                "blockxsize": 256,
                "blockysize": 256,
            }
        )
        with rasterio.open(ellipsoid_tif, "w", **profile) as out:
            out.write(ellipsoidal, 1)
            out.update_tags(
                AREA_OR_POINT="Point",
                VERTICAL_DATUM="WGS84 ellipsoid",
                SOURCE_VERTICAL_DATUM="EGM2008",
                TRANSFORM="h = H + N (us_nga_egm08_25.tif)",
            )

        dest = next_release_dir(data_root, release_prefix=config.release_prefix)
        validate_release_id(dest.name)
        staging = scratch / "staging" / dest.name
        if staging.exists():
            staging.rename(staging.with_name(f"{dest.name}-abandoned-{int(time.time())}"))
        context_extra: dict[str, Any] = {
            "products": [
                {"grid_id": s.grid_id, "product_id": s.product_id, "dem_tif": s.dem_tif.name}
                for s in sources
            ],
            "processing_mode": config.processing_mode,
            "release_prefix": config.release_prefix,
            "auto_publish": config.auto_publish,
        }
        if config.context_code or config.context_name:
            context_extra["context"] = {
                "code": config.context_code,
                "name": config.context_name,
                "buffer_deg": config.buffer_deg,
            }
        # Preserve the historical "pilot" key for Bandarban layer.json consumers.
        if config.processing_mode == "pilot":
            context_extra["pilot"] = {
                "code": PILOT_DISTRICT_CODE,
                "name": PILOT_DISTRICT_NAME,
                "buffer_deg": BUFFER_DEG,
            }
        tileset = write_tileset(
            ellipsoidal,
            transform,
            config.clip_bounds,
            staging,
            maxzoom=config.maxzoom,
            attribution=COPERNICUS_ATTR,
            extra=context_extra,
        )
        validation = validate_tileset(
            staging, config.clip_bounds, heights=ellipsoidal, transform=transform
        )
        independent = _independent_tile_qa(
            staging,
            source_paths,
            config.clip_bounds,
            clip_transform=transform,
            clip_shape=ellipsoidal.shape,
            grid=Path(geoid["path"]),
            levels=tuple(sorted({max(0, config.maxzoom - 4), config.maxzoom - 1, config.maxzoom})),
        )
        duration_s = time.perf_counter() - started
        peak_scratch = _du(scratch)
        metadata = {
            "generated_at": datetime.now(UTC).isoformat(),
            "pilot_code": config.context_code if config.processing_mode == "pilot" else None,
            "context_code": config.context_code,
            "context_name": config.context_name,
            "clip_bounds": list(config.clip_bounds),
            "buffer_deg": config.buffer_deg if config.buffer_deg is not None else BUFFER_DEG,
            "processing_mode": config.processing_mode,
            "job_config": config.as_dict(),
            "source_verification": {
                "checksums": verified["checksums"],
                "inspections": verified["inspections"],
                "vertical_metadata": verified["vertical_metadata"],
            },
            "geoid": {k: v for k, v in geoid.items() if k != "path"} | {"path": geoid["name"]},
            "vertical_transform": transform_meta,
            "datum_qa": qa,
            "seam": seam,
            "nodata": nodata,
            "mosaic": mosaic_info,
            "tileset": tileset,
            "validation": validation,
            "independent_tile_qa": independent,
            "generator": GENERATOR,
            "duration_s": duration_s,
            "peak_scratch_bytes": peak_scratch,
            "storage": measure_storage(data_root),
            "scientific_limitations": (
                "Copernicus DEM GLO-30 is a digital surface model. After EGM2008→ellipsoid "
                "conversion the heights are visualisation-grade only. Not survey-grade ground "
                "elevation, flood depth, river bathymetry, irrigation design, drainage "
                "engineering, parcel topography, or a validated hydrological simulation."
            ),
            "preview": False,
            "auto_publish": config.auto_publish,
        }
        if config.processing_mode == "pilot":
            metadata["pilot_code"] = PILOT_DISTRICT_CODE
            metadata["buffer_deg"] = BUFFER_DEG
        tileset["dest"] = str(dest)
        (staging / "processing.json").write_text(
            json.dumps(metadata, indent=2, default=str), encoding="utf-8"
        )
        if dest.exists():
            raise AcquisitionError(
                f"release {dest} appeared during processing; refusing to overwrite"
            )
        if dest.name in IMMUTABLE_RELEASES:
            raise AcquisitionError(f"refusing to write immutable release {dest.name}")
        staging.rename(dest)
        return {
            **metadata,
            "release_dir": str(dest),
            "version": dest.name,
            "storage_key": f"processed/terrain/releases/{dest.name}",
            "layer_json": str(dest / "layer.json"),
            "checksum_sha256": sha256_file(dest / "layer.json"),
            "size_bytes": tileset["bytes"],
            "width": int(mosaic_info["width"]),
            "height": int(mosaic_info["height"]),
            "dtype": "float32",
            "nodata": None,
            "elevation_min_m": float(np.nanmin(ellipsoidal)),
            "elevation_max_m": float(np.nanmax(ellipsoidal)),
            "source_elevation_min_m": float(np.nanmin(source_h)),
            "source_elevation_max_m": float(np.nanmax(source_h)),
        }
