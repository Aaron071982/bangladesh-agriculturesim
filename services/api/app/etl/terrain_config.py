"""Configurable terrain job settings for Bandarban pilot and Stage 2D-D trials.

Numerical height encoding and EGM2008→ellipsoid conversion are unchanged. This module
only parameterises identity, paths, bounds, and release naming.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from app.etl.copernicus import BUFFER_DEG, PILOT_DISTRICT_CODE, PILOT_DISTRICT_NAME
from app.etl.dem_source import BANDARBAN_GRIDS, EXPECTED_PRODUCTS
from app.etl.fsutil import AcquisitionError

ProcessingMode = Literal["pilot", "trial"]

IMMUTABLE_RELEASES = frozenset({"bandarban-2024-1-v2"})
BANDARBAN_RELEASE_PREFIX = "bandarban-2024-1"
# Uppercase allowed so trial prefixes can embed official grid ids (e.g. N20_E092).
RELEASE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,80}$")
DEFAULT_VERTICAL_DATUM = "EGM2008"
DEFAULT_OUTPUT_VERTICAL = "WGS84 ellipsoid (EGM2008 + N)"
DEFAULT_GEOID_NAME = "us_nga_egm08_25.tif"
DEFAULT_MAXZOOM = 12

# Authoritative CDSE row for the Step 1 / 1B trial cell (full digests; do not truncate).
N20_E092_PRODUCT: dict[str, Any] = {
    "grid_id": "N20_E092",
    "product_id": "a5862ed5-2d5b-4b6a-bb80-b0520473c012",
    "edition": "2024_1",
    "product_type": "SAR_DGE_30_A4AD",
    "dataset": "COP-DEM_GLO-30-DGED",
    "content_length": 110100654,
    "md5_catalogue": "a5194f2d78c9796d921abf9320b83c6d",
    "blake3_catalogue": "a790a3a114bd74d959595282c7362864caad9defe8ddfd561d056370d800dc62",
    "dem_tif": "Copernicus_DSM_10_N20_00_E092_00_DEM.tif",
    "footprint_west": 92.0,
    "footprint_south": 20.0,
    "footprint_east": 93.0,
    "footprint_north": 21.0,
    "bangladesh_land_km2": 192.52,
    "districts": [{"code": "BD2022", "name_en": "Cox's Bazar"}],
}


@dataclass(frozen=True)
class TerrainJobConfig:
    """Explicit configuration for one terrain processing job."""

    release_prefix: str
    grid_ids: tuple[str, ...]
    product_ids: tuple[str, ...]
    edition: str
    clip_bounds: tuple[float, float, float, float]
    processing_mode: ProcessingMode
    vertical_datum: str = DEFAULT_VERTICAL_DATUM
    output_vertical_datum: str = DEFAULT_OUTPUT_VERTICAL
    geoid_relative: str = f"processed/terrain/geoid/{DEFAULT_GEOID_NAME}"
    maxzoom: int = DEFAULT_MAXZOOM
    workspace_name: str = "bandarban-2024-1"
    context_code: str | None = PILOT_DISTRICT_CODE
    context_name: str | None = PILOT_DISTRICT_NAME
    buffer_deg: float | None = BUFFER_DEG
    expected_archive_bytes: tuple[int, ...] = ()
    expected_md5: tuple[str, ...] = ()
    expected_blake3: tuple[str, ...] = ()
    archive_names: tuple[str, ...] = ()
    dem_tif_names: tuple[str, ...] = ()
    auto_publish: bool = False
    allow_missing_peak_memory: bool = False
    notes: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if not self.grid_ids:
            raise AcquisitionError("TerrainJobConfig.grid_ids must not be empty")
        if len(self.grid_ids) != len(self.product_ids):
            raise AcquisitionError("grid_ids and product_ids length mismatch")
        if self.edition != "2024_1":
            raise AcquisitionError(f"unsupported edition {self.edition!r}; only 2024_1 is prepared")
        if self.maxzoom < 0 or self.maxzoom > 15:
            raise AcquisitionError(f"maxzoom {self.maxzoom} out of range")
        west, south, east, north = self.clip_bounds
        if not (west < east and south < north):
            raise AcquisitionError(f"invalid clip_bounds {self.clip_bounds}")
        n = len(self.grid_ids)
        for label, values in (
            ("expected_archive_bytes", self.expected_archive_bytes),
            ("expected_md5", self.expected_md5),
            ("expected_blake3", self.expected_blake3),
            ("archive_names", self.archive_names),
            ("dem_tif_names", self.dem_tif_names),
        ):
            if values and len(values) != n:
                raise AcquisitionError(f"{label} length {len(values)} != grid_ids length {n}")
        for digest in self.expected_md5:
            if digest and not re.fullmatch(r"[0-9a-f]{32}", digest):
                raise AcquisitionError(
                    f"invalid md5 checksum metadata {digest!r}; need 32 lowercase hex chars"
                )
        for digest in self.expected_blake3:
            if digest and not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise AcquisitionError(
                    f"invalid blake3 checksum metadata {digest!r}; need 64 lowercase hex chars"
                )
        validate_release_prefix(self.release_prefix, mode=self.processing_mode)
        if self.processing_mode == "trial" and self.auto_publish:
            raise AcquisitionError("trial jobs must not set auto_publish=True")
        if self.vertical_datum != DEFAULT_VERTICAL_DATUM:
            raise AcquisitionError(
                f"vertical_datum {self.vertical_datum!r} is not the established EGM2008 path"
            )

    def release_id_for_version(self, version_index: int) -> str:
        return f"{self.release_prefix}-v{version_index}"

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["clip_bounds"] = list(self.clip_bounds)
        payload["grid_ids"] = list(self.grid_ids)
        payload["product_ids"] = list(self.product_ids)
        return payload


def validate_release_prefix(prefix: str, *, mode: ProcessingMode) -> None:
    if not RELEASE_ID_RE.match(prefix):
        raise AcquisitionError(
            f"release_prefix {prefix!r} must match {RELEASE_ID_RE.pattern} and stay short"
        )
    if prefix in IMMUTABLE_RELEASES or any(
        prefix == name or name.startswith(prefix + "-") for name in IMMUTABLE_RELEASES
    ):
        # Immutable is a full release id; prefixes must not equal it.
        if prefix == "bandarban-2024-1-v2":
            raise AcquisitionError("refusing to use immutable release id as a prefix")
    if mode == "pilot" and prefix != BANDARBAN_RELEASE_PREFIX:
        raise AcquisitionError(
            f"pilot mode requires release_prefix={BANDARBAN_RELEASE_PREFIX!r}, got {prefix!r}"
        )
    if mode == "trial" and not prefix.startswith("trial-"):
        raise AcquisitionError(
            f"trial release_prefix must start with 'trial-', got {prefix!r} "
            "(keeps experimental outputs isolated from Bandarban releases)"
        )


def validate_release_id(release_id: str) -> None:
    if release_id in IMMUTABLE_RELEASES:
        raise AcquisitionError(
            f"release {release_id} is immutable; refuse to target it for write or overwrite"
        )
    if not RELEASE_ID_RE.match(release_id):
        raise AcquisitionError(f"invalid release id {release_id!r}")


def bandarban_job_config(
    *,
    clip_bounds: tuple[float, float, float, float],
    grid_ids: list[str] | None = None,
    maxzoom: int = DEFAULT_MAXZOOM,
) -> TerrainJobConfig:
    """Default configuration used by the existing Bandarban ingest path."""
    grids = tuple(grid_ids or BANDARBAN_GRIDS)
    products = tuple(EXPECTED_PRODUCTS[g]["product_id"] for g in grids)
    md5s = tuple(EXPECTED_PRODUCTS[g]["md5"] for g in grids)
    tifs = tuple(EXPECTED_PRODUCTS[g]["dem_tif"] for g in grids)
    archives = tuple(f"{g}.zip" for g in grids)
    sizes = tuple(
        110622515 if g == "N21_E092" else 110556664 if g == "N22_E092" else 0 for g in grids
    )
    config = TerrainJobConfig(
        release_prefix=BANDARBAN_RELEASE_PREFIX,
        grid_ids=grids,
        product_ids=products,
        edition="2024_1",
        clip_bounds=clip_bounds,
        processing_mode="pilot",
        maxzoom=maxzoom,
        workspace_name=BANDARBAN_RELEASE_PREFIX,
        context_code=PILOT_DISTRICT_CODE,
        context_name=PILOT_DISTRICT_NAME,
        buffer_deg=BUFFER_DEG,
        expected_archive_bytes=sizes,
        expected_md5=md5s,
        archive_names=archives,
        dem_tif_names=tifs,
        auto_publish=False,
        notes="Bandarban pilot BD2003 + buffer; backward-compatible default",
    )
    config.validate()
    return config


def n20_e092_trial_config(
    *,
    maxzoom: int = DEFAULT_MAXZOOM,
    clip_bounds: tuple[float, float, float, float] | None = None,
) -> TerrainJobConfig:
    """Prepared Stage 2D-D trial configuration for N20_E092 (Cox's Bazar land).

    Does not download or process. clip_bounds default to the official 1° cell footprint.
    """
    row = N20_E092_PRODUCT
    bounds = clip_bounds or (
        float(row["footprint_west"]),
        float(row["footprint_south"]),
        float(row["footprint_east"]),
        float(row["footprint_north"]),
    )
    config = TerrainJobConfig(
        release_prefix="trial-N20_E092-2024-1",
        grid_ids=(row["grid_id"],),
        product_ids=(row["product_id"],),
        edition=str(row["edition"]),
        clip_bounds=bounds,
        processing_mode="trial",
        maxzoom=maxzoom,
        workspace_name="2d-d-trial/N20_E092",
        context_code="BD2022",
        context_name="Cox's Bazar",
        buffer_deg=None,
        expected_archive_bytes=(int(row["content_length"]),),
        expected_md5=(str(row["md5_catalogue"]),),
        expected_blake3=(str(row["blake3_catalogue"]),),
        archive_names=(f"{row['grid_id']}.zip",),
        dem_tif_names=(str(row["dem_tif"]),),
        auto_publish=False,
        allow_missing_peak_memory=False,
        notes=(
            "Stage 2D-D Step 1B prepared trial. Intersects Bangladesh in Cox's Bazar "
            f"(~{row['bangladesh_land_km2']} km²). Experimental; do not publish."
        ),
        extra={
            "districts": row["districts"],
            "catalogue_blake3": row["blake3_catalogue"],
            "footprint": [
                row["footprint_west"],
                row["footprint_south"],
                row["footprint_east"],
                row["footprint_north"],
            ],
        },
    )
    config.validate()
    return config


def geoid_path(data_root: Path, config: TerrainJobConfig) -> Path:
    return data_root / config.geoid_relative


def footprint_from_grid_id(grid_id: str) -> tuple[float, float, float, float]:
    """Official 1° GLO-30 cell footprint from the catalogue grid id."""
    from app.etl.dem_source import SHORT_GRID_RE

    match = SHORT_GRID_RE.match(grid_id)
    if not match:
        raise AcquisitionError(f"invalid grid id {grid_id!r}")
    lat = int(match.group("lat"))
    lon = int(match.group("lon"))
    if match.group("ns") == "S":
        lat = -lat
    if match.group("ew") == "W":
        lon = -lon
    return float(lon), float(lat), float(lon + 1), float(lat + 1)


def trial_config_for_cell(data_root: Path, grid_id: str) -> TerrainJobConfig:
    """Build an experimental one-cell trial config from the national catalogue.

    N20_E092 uses the prepared Cox's Bazar config. Other catalogue cells get a
    trial-* release prefix and workspace under 2d-d-trial/. Never auto-publishes.
    """
    from app.etl.dem_source import official_dem_filename
    from app.etl.national_catalogue import cell_record

    if grid_id == "N20_E092":
        return n20_e092_trial_config()

    row = cell_record(data_root, grid_id)
    product_id = str(row.get("product_id") or "")
    edition = str(row.get("edition") or "")
    md5 = str((row.get("checksums") or {}).get("md5") or "")
    blake3 = (row.get("checksums") or {}).get("blake3")
    content_length = int(row.get("content_length") or 0)
    dem_tif = str(row.get("dem_tif") or official_dem_filename(grid_id))
    if not product_id or not md5 or not content_length:
        raise AcquisitionError(
            f"catalogue row for {grid_id} is missing product_id, md5, or content_length"
        )
    if edition != "2024_1":
        raise AcquisitionError(f"unsupported edition {edition!r} for {grid_id}")
    blake3_tuple = (str(blake3),) if isinstance(blake3, str) and blake3 else ()
    config = TerrainJobConfig(
        release_prefix=f"trial-{grid_id}-2024-1",
        grid_ids=(grid_id,),
        product_ids=(product_id,),
        edition=edition,
        clip_bounds=footprint_from_grid_id(grid_id),
        processing_mode="trial",
        maxzoom=DEFAULT_MAXZOOM,
        workspace_name=f"2d-d-trial/{grid_id}",
        context_code=None,
        context_name=None,
        buffer_deg=None,
        expected_archive_bytes=(content_length,),
        expected_md5=(md5,),
        expected_blake3=blake3_tuple,
        archive_names=(f"{grid_id}.zip",),
        dem_tif_names=(dem_tif,),
        auto_publish=False,
        allow_missing_peak_memory=False,
        notes=f"Stage 2D-D experimental one-cell trial for {grid_id}. Do not publish.",
        extra={"catalogue_blake3": blake3},
    )
    config.validate()
    return config


def expected_archive_path(data_root: Path, grid_id: str) -> Path:
    from app.etl.copernicus import copernicus_root
    from app.etl.dem_source import SHORT_GRID_RE
    from app.etl.terrain_scratch import assert_path_on_data_root

    if not SHORT_GRID_RE.match(grid_id):
        raise AcquisitionError(f"invalid grid id {grid_id!r}")
    if ".." in grid_id or "/" in grid_id or "\\" in grid_id:
        raise AcquisitionError(f"refusing path-like grid id {grid_id!r}")
    path = copernicus_root(data_root) / "tiles" / f"{grid_id}.zip"
    assert_path_on_data_root(path, data_root)
    return path
