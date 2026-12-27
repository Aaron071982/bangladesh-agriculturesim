# Terrain processing

## Pipeline (Bandarban pilot)

```
COD-AB BD2003 + 0.05° buffer
  → load evidence/pilot_acquisition_2024_1.json
  → resolve official GeoTIFF names (N21_00_E092_00 / N22_00_E092_00)
  → verify zip MD5 + GeoTIFF SHA-256
  → inspect 3601×3601 float32 EPSG:4326 PixelIsPoint + EGM2008 XML
  → assert_space (2 GiB reserve, unchanged)
  → official EGM2008 grid us_nga_egm08_25.tif (SHA-256 pinned) + GeographicLib reference check
  → merge clip snapped to the source pixel lattice (bit-identical pixels, no national mosaic)
  → NoData / non-finite refusal
  → h = H + N (explicit vgridshift pipeline; spatially varying)
  → per-pixel datum QA (applied N vs PROJ vs GeographicLib) + 22°N row-identity seam check
  → bdtwin-heightmap 1.0.0 → staged tileset in scratch
  → structural + decode QA on every tile; independent GDAL+PROJ QA on sampled tiles
  → atomic move to releases/bandarban-2024-1-vN
  → SpatialAsset + QA rows + internal publication only
```

Run it on the host venv with `DATA_ROOT` set to the external root. Inside Docker Desktop,
virtiofs reports the internal disk's free space for `/data`, so `assert_space` there would
refuse (safely) for the wrong disk.

CLI:

```
bdtwin ingest copernicus --actor NAME --skip-acquire --clip-boundary-version cod-ab-bgd-v03
```

`--skip-acquire` is required. Sources are already on disk; ingest must not write `data/raw`
(Compose mounts that tree read-only).

`process_terrain_preview` refuses when the manifest, checksums, geoid grid, or disk reserve
fail. It never emits an unlabeled fake surface.

## Configurable jobs (Stage 2D-D Step 1B)

`process_terrain_preview` builds the Bandarban pilot `TerrainJobConfig` and calls
`process_terrain_job`. Trial cells use an explicit config (for example
`n20_e092_trial_config()`): source cell, product id, edition, archive expectations,
clip bounds, workspace, release prefix (`trial-…`), vertical datum, geoid path, maxzoom,
and processing mode. Trial jobs refuse `auto_publish=True`. Immutable release
`bandarban-2024-1-v2` cannot be targeted.

Height encoding and EGM2008→ellipsoid conversion are unchanged.

Operator gates and one-cell CLI (Stage 2D-D Step 1D):

```
bdtwin terrain credentials
bdtwin terrain show-config --cell N20_E092
bdtwin terrain preflight --cell N20_E092 --operation acquire
bdtwin terrain preflight --cell N20_E092 --operation process [--limited-trial-approved]
bdtwin terrain acquire --cell N20_E092 --expected-product-id <uuid>
bdtwin terrain verify --cell N20_E092
bdtwin terrain process --cell N20_E092 --limited-trial-approved [--gates-only]
```

**Gate rationale:** acquire skips peak-RAM UNKNOWN and geoid presence (bounded zip
download). Process keeps both. Shared hard floors (volume UUID, ≥5 GiB free, swap ≤0.75)
are never silently lowered. Acquire PASS does not authorize processing.

Scratch and temps are forced onto the verified external data root
(`scratch/terrain/2d-d-trial/…` with `TMPDIR`, `GDAL_TMPDIR`, `CPL_TMPDIR`,
`PROJ_USER_WRITABLE_DIRECTORY`). Internal `/tmp` fallbacks are refused.

Integrity: catalogue MD5 required; BLAKE3 enforced when the national inventory provides
it; zip CRC + expected DEM member; processing still refuses unverified sources and
auto-publish for trials.

Full resume procedure: [TERRAIN_TRIAL_RUNBOOK.md](TERRAIN_TRIAL_RUNBOOK.md).

## Generator

| Option | Decision |
| --- | --- |
| Cesium Terrain Builder / quantized-mesh | Intended production path. Not installed (AGPL, no pinned digest). |
| `bdtwin-heightmap` 1.0.0 | **Selected for this pilot.** CesiumJS 1.146 `heightmap-1.0` (`heightScale=1/5`, `heightOffset=-1000`). |
| Cesium ion | **Rejected.** |

## Resumability

Versioned output: `processed/terrain/releases/bandarban-2024-1-vN/`. Releases are never
overwritten: `write_tileset` refuses an existing directory. Tiles are staged under
`scratch/terrain/bandarban-2024-1/staging/` and moved into `releases/` only after all QA passes,
so a failed run leaves nothing in `releases/`. An interrupted staging directory is renamed
`…-abandoned-<epoch>`, not deleted. `assert_space` checks the processed and scratch filesystems
after `verify_data_root`; the 2 GiB reserve is unchanged.

## QA tolerances

| Check | Tolerance | Basis |
| --- | --- | --- |
| PROJ N vs GeographicLib EGM2008 | 0.10 m | Grid interpolation differences (observed 0.005 m) |
| Decode vs re-sampled source | 0.1 m | Half the 0.2 m heightmap step |
| Neighbour edges, seam rows, hierarchy | exact | Shared posts are computed from identical coordinates |
| Decode vs GDAL bilinear + PROJ N | 0.25 m | Quantization + float32 + interpolation noise |

## Vertical datum and NoData

`spatial_assets.vertical_datum` is required for `role=dem` and is recorded as
`WGS84 ellipsoid (EGM2008 + N)`. Source NoData is read from the GeoTIFF (none declared; 0
voids). Any NoData or non-finite post in the clip stops the job; voids are never filled.
Heightmap posts are bilinear between pixel centres. Posts outside the raster are 0 m (the
ellipsoid), never edge-extrapolated. Heightmap-1.0 has no NoData value, so 0 m filler cannot be told
from a measured height that quantizes to 0 m: in v2, 537,671 filler posts vs 2,021 measured posts.
Consumers must use `layer.json` `bounds`; the viewer outlines them. Only tiles intersecting the clip are written below z0; both
z0 roots are always written.

The 30 Oct visualization pass did not regenerate `bandarban-2024-1-v2` and did not edit files
inside it. `layer.json` SHA-256 remained
`3ed973110cb566aeb13082e3954669f54d4fc1da7080b9574e3ca4a6689fbd0f` (755 tiles, 6,384,637 bytes
including `layer.json`). Rendering uses those bytes as they are. The elevation colour ramp and
the optional 2× display scale are viewer-only; they are not a new terrain product.
