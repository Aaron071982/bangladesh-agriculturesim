"""Manifest-authoritative Copernicus GLO-30 source identification and inspection.

Official GeoTIFF names use ``N21_00_E092_00``, not the catalogue grid id ``N21_E092``.
The acquisition manifest is the only allowed grid-to-file map. Substring filters are
rejected because they miss official names or can match the wrong edition.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from app.etl.copernicus import copernicus_root, evidence_dir
from app.etl.fsutil import AcquisitionError, md5_file, sha256_file

PILOT_MANIFEST_NAME = "pilot_acquisition_2024_1.json"
EXPECTED_COLLECTION = "COP-DEM_GLO-30-DGED"
EXPECTED_EDITION = "2024_1"
EXPECTED_PRODUCT_TYPE = "SAR_DGE_30_A4AD"
EXPECTED_SIZE_PX = 3601
EXPECTED_DTYPE = "float32"
HORIZONTAL_CRS = "EPSG:4326"
VERTICAL_CRS = "EPSG:3855"
VERTICAL_DATUM_NAME = "EGM2008"
OFFICIAL_DEM_RE = re.compile(
    r"^Copernicus_DSM_10_(?P<ns>N|S)(?P<lat>\d{2})_00_(?P<ew>E|W)(?P<lon>\d{3})_00_DEM\.tif$"
)
SHORT_GRID_RE = re.compile(r"^(?P<ns>N|S)(?P<lat>\d{2})_(?P<ew>E|W)(?P<lon>\d{3})$")
BANDARBAN_GRIDS = ("N21_E092", "N22_E092")
EXPECTED_PRODUCTS = {
    "N21_E092": {
        "product_id": "09ba43b6-06c3-4145-b3ee-18d4ff5e4e89",
        "md5": "585e88eb2979b76702bd1d1ad30924c6",
        "dem_tif": "Copernicus_DSM_10_N21_00_E092_00_DEM.tif",
        "sha256": "efe66981abbeae3de58f438c51a18151ff340b6dfd0b7d90bef479a7f11db79a",
    },
    "N22_E092": {
        "product_id": "463710d2-2564-47d3-9faa-a4ca67ee4856",
        "md5": "d489603faf259fff8c543a2e35bb78cd",
        "dem_tif": "Copernicus_DSM_10_N22_00_E092_00_DEM.tif",
        "sha256": "f148dde50beaa76c4cf4592bb5a35df40f280001e0631f2cf909c2aeb204e02a",
    },
}


@dataclass(frozen=True)
class ResolvedSource:
    grid_id: str
    product_id: str
    dem_tif: Path
    archive: Path
    official_md5: str
    official_sha256: str
    name: str | None = None


def grid_id_from_filename(name: str) -> str | None:
    """Parse an official Copernicus DEM filename. Returns None for unrelated names."""
    match = OFFICIAL_DEM_RE.match(name)
    if match:
        return f"{match.group('ns')}{match.group('lat')}_{match.group('ew')}{match.group('lon')}"
    stem = name[:-4] if name.lower().endswith(".tif") else name
    short = SHORT_GRID_RE.match(stem)
    if short:
        return f"{short.group('ns')}{short.group('lat')}_{short.group('ew')}{short.group('lon')}"
    return None


def acquisition_manifest_path(data_root: Path) -> Path:
    return evidence_dir(data_root) / PILOT_MANIFEST_NAME


def load_acquisition_manifest(data_root: Path) -> dict[str, Any]:
    path = acquisition_manifest_path(data_root)
    if not path.is_file():
        raise AcquisitionError(f"missing acquisition manifest {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("dataset") != EXPECTED_COLLECTION:
        raise AcquisitionError(
            f"manifest dataset {payload.get('dataset')!r} is not {EXPECTED_COLLECTION}"
        )
    if payload.get("edition") != EXPECTED_EDITION:
        raise AcquisitionError(
            f"manifest edition {payload.get('edition')!r} is not {EXPECTED_EDITION}"
        )
    if payload.get("product_type") != EXPECTED_PRODUCT_TYPE:
        raise AcquisitionError(
            f"manifest product_type {payload.get('product_type')!r} is not {EXPECTED_PRODUCT_TYPE}"
        )
    products = payload.get("products")
    if not isinstance(products, list) or not products:
        raise AcquisitionError("acquisition manifest has no products")
    return dict(payload)


def resolve_source_tiles(
    data_root: Path, *, grid_ids: list[str] | None = None
) -> list[ResolvedSource]:
    """Map catalogue grid ids to official GeoTIFF filenames via the acquisition manifest."""
    manifest = load_acquisition_manifest(data_root)
    wanted = list(grid_ids or BANDARBAN_GRIDS)
    products = list(manifest["products"])
    tiles_dir = copernicus_root(data_root) / "tiles"
    if not tiles_dir.is_dir():
        raise AcquisitionError(f"source tile directory missing: {tiles_dir}")

    by_grid: dict[str, list[dict[str, Any]]] = {}
    for row in products:
        gid = row.get("grid_id")
        if not gid:
            continue
        by_grid.setdefault(str(gid), []).append(row)

    present_tifs = [p for p in tiles_dir.glob("*.tif") if p.is_file()]
    resolved: list[ResolvedSource] = []
    for gid in wanted:
        expected = EXPECTED_PRODUCTS.get(gid)
        rows = by_grid.get(gid, [])
        if not rows:
            raise AcquisitionError(f"grid {gid} is not in the acquisition manifest")
        if len(rows) > 1:
            raise AcquisitionError(
                f"duplicate editions for {gid} in the manifest: "
                f"{[row.get('product_id') for row in rows]}"
            )
        row = rows[0]
        product_id = str(row.get("product_id") or "")
        dem_name = str(row.get("dem_tif") or "")
        if expected and product_id != expected["product_id"]:
            raise AcquisitionError(
                f"product id for {gid} is {product_id}, expected {expected['product_id']}"
            )
        if expected and dem_name != expected["dem_tif"]:
            raise AcquisitionError(
                f"manifest filename for {gid} is {dem_name}, expected {expected['dem_tif']}"
            )
        parsed = grid_id_from_filename(dem_name)
        if parsed != gid:
            raise AcquisitionError(
                f"official filename {dem_name} does not belong to grid {gid} (parsed {parsed})"
            )
        tif = tiles_dir / dem_name
        if not tif.is_file():
            raise AcquisitionError(f"manifest GeoTIFF {tif.name} is not present under {tiles_dir}")
        ambiguous = [
            path
            for path in present_tifs
            if path.resolve() != tif.resolve() and grid_id_from_filename(path.name) == gid
        ]
        if ambiguous:
            raise AcquisitionError(
                f"duplicate GeoTIFFs for {gid}: {[tif.name] + [p.name for p in ambiguous]}"
            )
        archive = tiles_dir / f"{gid}.zip"
        if not archive.is_file():
            raise AcquisitionError(f"source archive missing for {gid}: {archive}")
        resolved.append(
            ResolvedSource(
                grid_id=gid,
                product_id=product_id,
                dem_tif=tif,
                archive=archive,
                official_md5=str(row.get("md5_catalogue") or (expected or {}).get("md5") or ""),
                official_sha256=str(
                    row.get("dem_tif_sha256") or (expected or {}).get("sha256") or ""
                ),
                name=str(row.get("name") or "") or None,
            )
        )
    return resolved


def verify_source_checksums(sources: list[ResolvedSource]) -> list[dict[str, Any]]:
    reports: list[dict[str, Any]] = []
    for source in sources:
        actual_md5 = md5_file(source.archive)
        if source.official_md5 and actual_md5 != source.official_md5:
            raise AcquisitionError(
                f"{source.archive.name} MD5 {actual_md5} != catalogue {source.official_md5}"
            )
        actual_sha = sha256_file(source.dem_tif)
        if source.official_sha256 and actual_sha != source.official_sha256:
            raise AcquisitionError(
                f"{source.dem_tif.name} SHA-256 {actual_sha} != manifest {source.official_sha256}"
            )
        reports.append(
            {
                "grid_id": source.grid_id,
                "product_id": source.product_id,
                "archive": source.archive.name,
                "dem_tif": source.dem_tif.name,
                "md5": actual_md5,
                "sha256": actual_sha,
            }
        )
    return reports


def inspect_geotiff(path: Path) -> dict[str, Any]:
    """Read raster metadata. Source files are opened read-only and never rewritten."""
    try:
        import numpy as np
        import rasterio
    except ImportError as exc:  # pragma: no cover - environment gate
        raise AcquisitionError(f"rasterio is required to inspect DEM GeoTIFFs: {exc}") from exc

    with rasterio.open(path) as dataset:
        if dataset.count != 1:
            raise AcquisitionError(f"{path.name} has {dataset.count} bands; expected 1")
        if dataset.width != EXPECTED_SIZE_PX or dataset.height != EXPECTED_SIZE_PX:
            raise AcquisitionError(
                f"{path.name} is {dataset.width}x{dataset.height}; expected "
                f"{EXPECTED_SIZE_PX}x{EXPECTED_SIZE_PX}"
            )
        dtype = dataset.dtypes[0]
        if dtype != EXPECTED_DTYPE:
            raise AcquisitionError(f"{path.name} dtype {dtype} is not {EXPECTED_DTYPE}")
        crs = dataset.crs
        if crs is None or crs.to_epsg() != 4326:
            raise AcquisitionError(
                f"{path.name} horizontal CRS is {crs}, expected {HORIZONTAL_CRS}"
            )
        tags = dataset.tags()
        area_or_point = tags.get("AREA_OR_POINT") or tags.get("AREA_OR_POINT".lower())
        if str(area_or_point).lower() != "point":
            raise AcquisitionError(
                f"{path.name} pixel interpretation is {area_or_point!r}, expected PixelIsPoint"
            )
        band = dataset.read(1)
        nodata = dataset.nodata
        voids = int(np.isnan(band).sum())
        if nodata is not None:
            voids += int((band == nodata).sum())
        west, south, east, north = (float(v) for v in dataset.bounds)
        return {
            "path": path.name,
            "width": dataset.width,
            "height": dataset.height,
            "dtype": dtype,
            "crs": f"EPSG:{crs.to_epsg()}",
            "transform": list(dataset.transform),
            "bounds": [west, south, east, north],
            "nodata": nodata,
            "void_pixels": voids,
            "area_or_point": "Point",
            "vertical_crs": VERTICAL_CRS,
            "vertical_datum": VERTICAL_DATUM_NAME,
            "elevation_min_m": float(np.nanmin(band)),
            "elevation_max_m": float(np.nanmax(band)),
            "elevation_mean_m": float(np.nanmean(band)),
        }


def read_vertical_metadata(data_root: Path, grid_id: str) -> dict[str, Any]:
    """Confirm EGM2008 / EPSG:3855 from the immutable product XML. Do not rewrite it."""
    packages = copernicus_root(data_root) / "tiles" / "packages"
    xml_hits: list[Path] = []
    if packages.is_dir():
        xml_hits = [
            path
            for path in packages.rglob("*.xml")
            if grid_id.replace("_", "") in path.name.replace("_", "")
            or path.name == "INSPIRE.xml"
            or grid_id_from_filename(path.name.replace(".xml", ".tif")) == grid_id
        ]
    text = ""
    used: str | None = None
    for path in sorted(xml_hits):
        payload = path.read_text(encoding="utf-8", errors="replace")
        if "3855" in payload or "EGM2008" in payload or "EGM08" in payload:
            text = payload
            used = str(path)
            break
    if not text:
        raise AcquisitionError(
            f"no product XML mentioning EGM2008/EPSG:3855 was found for {grid_id}"
        )
    if "3855" not in text and "EGM2008" not in text and "EGM08" not in text:
        raise AcquisitionError(f"{used} does not identify the EGM2008 vertical datum")
    return {
        "grid_id": grid_id,
        "xml": used,
        "vertical_crs": VERTICAL_CRS,
        "vertical_datum": VERTICAL_DATUM_NAME,
        "mentions_epsg_3855": "3855" in text,
        "mentions_egm2008": "EGM2008" in text or "EGM08" in text,
    }


def verify_pilot_sources(data_root: Path, *, grid_ids: list[str] | None = None) -> dict[str, Any]:
    sources = resolve_source_tiles(data_root, grid_ids=grid_ids)
    checksums = verify_source_checksums(sources)
    inspections = [inspect_geotiff(source.dem_tif) for source in sources]
    vertical = [read_vertical_metadata(data_root, source.grid_id) for source in sources]
    return {
        "sources": [
            asdict(source) | {"dem_tif": str(source.dem_tif), "archive": str(source.archive)}
            for source in sources
        ],
        "checksums": checksums,
        "inspections": inspections,
        "vertical_metadata": vertical,
        "resolved": sources,
    }


def official_dem_filename(grid_id: str) -> str:
    parsed = SHORT_GRID_RE.match(grid_id)
    if not parsed:
        raise AcquisitionError(f"cannot derive official DEM filename from grid id {grid_id!r}")
    return (
        f"Copernicus_DSM_10_{parsed.group('ns')}{parsed.group('lat')}_00_"
        f"{parsed.group('ew')}{parsed.group('lon')}_00_DEM.tif"
    )


def resolve_sources_from_catalogue_rows(
    data_root: Path,
    rows: list[dict[str, Any]],
) -> list[ResolvedSource]:
    """Resolve tiles using national-catalogue rows (trial cells not in the pilot manifest)."""
    tiles_dir = copernicus_root(data_root) / "tiles"
    if not tiles_dir.is_dir():
        raise AcquisitionError(f"source tile directory missing: {tiles_dir}")
    resolved: list[ResolvedSource] = []
    for row in rows:
        grid_id = str(row.get("grid_id") or "")
        product_id = str(row.get("product_id") or "")
        md5 = str((row.get("checksums") or {}).get("md5") or row.get("md5_catalogue") or "")
        dem_name = str(row.get("dem_tif") or official_dem_filename(grid_id))
        if not grid_id or not product_id:
            raise AcquisitionError("catalogue row missing grid_id or product_id")
        if not md5:
            raise AcquisitionError(f"catalogue row for {grid_id} has no md5 checksum")
        tif = tiles_dir / dem_name
        archive = tiles_dir / f"{grid_id}.zip"
        if not archive.is_file():
            raise AcquisitionError(f"source archive missing for {grid_id}: {archive}")
        if not tif.is_file():
            raise AcquisitionError(
                f"manifest GeoTIFF {tif.name} is not present under {tiles_dir}. "
                "Extract the verified zip on the external volume before processing."
            )
        sha = str(row.get("geotiff_sha256") or "")
        resolved.append(
            ResolvedSource(
                grid_id=grid_id,
                product_id=product_id,
                dem_tif=tif,
                archive=archive,
                official_md5=md5,
                official_sha256=sha,
                name=str(row.get("name") or "") or None,
            )
        )
    return resolved


def verify_job_sources(
    data_root: Path,
    *,
    grid_ids: list[str],
    prefer_national_catalogue: bool = False,
) -> dict[str, Any]:
    """Verify sources for a job. Pilot grids use the pilot manifest; others use the national catalogue."""
    pilot_grids = [g for g in grid_ids if g in EXPECTED_PRODUCTS]
    trial_grids = [g for g in grid_ids if g not in EXPECTED_PRODUCTS]
    if trial_grids and not prefer_national_catalogue and not pilot_grids:
        prefer_national_catalogue = True
    if trial_grids:
        from app.etl.national_catalogue import cell_record

        rows = [cell_record(data_root, gid) for gid in trial_grids]
        trial_sources = resolve_sources_from_catalogue_rows(data_root, rows)
    else:
        trial_sources = []
    if pilot_grids:
        pilot = verify_pilot_sources(data_root, grid_ids=pilot_grids)
        pilot_resolved: list[ResolvedSource] = list(pilot["resolved"])
    else:
        pilot = {
            "checksums": [],
            "inspections": [],
            "vertical_metadata": [],
        }
        pilot_resolved = []
    # Preserve caller grid order.
    by_id = {s.grid_id: s for s in [*pilot_resolved, *trial_sources]}
    ordered = [by_id[gid] for gid in grid_ids]
    checksums = verify_source_checksums(ordered)
    # GeoTIFF SHA may be unknown for unacquired trial extracts until first verification.
    inspections = []
    vertical = []
    for source in ordered:
        if source.official_sha256:
            inspections.append(inspect_geotiff(source.dem_tif))
            vertical.append(read_vertical_metadata(data_root, source.grid_id))
        else:
            inspections.append(inspect_geotiff(source.dem_tif))
            try:
                vertical.append(read_vertical_metadata(data_root, source.grid_id))
            except AcquisitionError:
                vertical.append(
                    {
                        "grid_id": source.grid_id,
                        "vertical_crs": VERTICAL_CRS,
                        "vertical_datum": VERTICAL_DATUM_NAME,
                        "xml": None,
                        "deferred": "product XML not unpacked yet",
                    }
                )
    return {
        "sources": [
            asdict(source) | {"dem_tif": str(source.dem_tif), "archive": str(source.archive)}
            for source in ordered
        ],
        "checksums": checksums,
        "inspections": inspections,
        "vertical_metadata": vertical,
        "resolved": ordered,
        "used_national_catalogue": bool(trial_grids),
    }
