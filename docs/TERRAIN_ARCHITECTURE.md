# Terrain architecture

## Surfaces

The 3D viewer always knows which surface it is drawing:

1. **Ellipsoid** — WGS84 globe, labelled. Used when no approved tileset is published or when
   tile verification fails.
2. **Preview** — reduced-resolution tileset from a licensed DEM subset.
3. **DEM** — self-hosted tiles from Copernicus GLO-30. The Bandarban pilot uses
   heightmap-1.0 (`bdtwin-heightmap` 1.0.0). Quantized-mesh remains the intended production
   format.

Switching 2D/3D never invents elevation. MapLibre stays a flat Web Mercator map.

Cesium does not label a surface `real` merely because `CesiumTerrainProvider.fromUrl`
constructed. The engine fetches `layer.json` and one child `.terrain` tile first. Release
evidence goes further: Playwright requires Cesium's own multi-level tile requests and compares
`sampleTerrainMostDetailed` with independently decoded posts (see PHASE_2_VALIDATION §8).

Published pilot: `bandarban-2024-1-v2` (internal only). Tiles are `application/octet-stream`.

The viewer does not restyle filler as measured terrain. Outside `layer.json` bounds the posts
are 0 m ellipsoid filler. The coverage polyline is that bounds rectangle. Shading is an
`ElevationRamp` on decoded mesh height, because heightmap-1.0 has no vertex normals (see
`CESIUM_INTEGRATION.md`). Vertical exaggeration defaults to 1.0 and never rewrites a tile.

## Delivery

```
CesiumJS  →  Next.js /api/v1 hop  →  FastAPI
  layer.json and {z}/{x}/{y}.terrain
  audience + publication gates
  private, no-store when SPATIAL_AUDIENCE=internal
```

Internal root: `/api/v1/spatial/terrain/{version}/layer.json`.
Child tiles: `/api/v1/spatial/terrain/{version}/{z}/{x}/{y}.terrain`.

Tiles are not public MinIO URLs and are not Next.js static files. Object storage may hold a
private `layer.json` copy; the API is the only reader. Keep Compose on `127.0.0.1`.

## Storage

`assert_space` requires a 2 GiB reserve before large jobs. Scratch is job-scoped under
`scratch/terrain` on the data root, and releases are staged there before an atomic move.
Trial workspaces use `scratch/terrain/2d-d-trial/…` with Python/`TMPDIR`, `GDAL_TMPDIR`,
`CPL_TMPDIR`, and `PROJ_USER_WRITABLE_DIRECTORY` redirected onto that tree. Internal
`/tmp` or `/var/folders` scratch is refused. Nationwide physical mosaics are forbidden.
National coverage, when a later acquisition is authorized, is additional versioned tile
releases. It does not rewrite `bandarban-2024-1-v2`. Source objects stay in `data/raw`
(Compose `:ro`). When `DATA_VOLUME_UUID` is set, processing verifies
`.volume-identity.json` and refuses a missing or different disk.

## Processing configuration

| Mode | Entry | Release prefix | Notes |
| --- | --- | --- | --- |
| Pilot | `process_terrain_preview` → `bandarban_job_config` | `bandarban-2024-1` | BD2003 + buffer; immutable `…-v2` |
| Trial | `process_terrain_job` + `n20_e092_trial_config` | `trial-N20_E092-2024-1` | Cox's Bazar cell; no auto-publish |

National catalogue metadata: `national_inventory_2024_1.json` beside preserved pilot
`products.json`.

### Stage 2D-D one-cell CLI (Step 1D)

| Command | Role |
| --- | --- |
| `bdtwin terrain acquire --cell GRID` | Catalogue-pinned CDSE download to `tiles/GRID.zip` via `.part` |
| `bdtwin terrain verify --cell GRID` | Size + MD5 + BLAKE3 (when present) + zip/DEM member checks |
| `bdtwin terrain process --cell GRID` | Experimental process; refuses auto-publish and immutable pilot |
| `bdtwin terrain preflight --operation acquire\|process` | Separate gate sets; swap/disk/volume floors never lowered |

Acquire readiness ≠ process readiness. Authentication uses the existing CDSE password-grant
token path; secrets are never printed or stored in provenance. Runbook:
[TERRAIN_TRIAL_RUNBOOK.md](TERRAIN_TRIAL_RUNBOOK.md).

## 2D-D regional/national preview

Unfinished, and a priority since the 30 October 2026 correction
([DEVELOPMENT_PRIORITIES.md](DEVELOPMENT_PRIORITIES.md)). Catalogue research is
recorded in [NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md). Step 1
(one-cell trial) selected `N20_E092` but **stopped before download** (swap/RAM unsafe;
CDSE credentials absent). Step 1B prepared the configurable pipeline, national catalogue
snapshot, external scratch enforcement, and preflight — still **no download**. Step 1D
added the controlled one-cell acquire/verify/process CLIs and mocked tests — still **no
real DEM download or processing** in that assignment. The Bandarban release stays
immutable. Preferred national shape: cell-by-cell versioned releases, not a nationwide
physical mosaic. Milestone 2E remains the Part 23 validation pass.
