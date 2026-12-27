# Phase 2 validation — Milestone 2D Bandarban real terrain (25 Oct 2026)

3D geographical visualisation on top of 2A/2B/2C. Milestone 2E is recorded in §15 and in
[PHASE_2_COMPLETION.md](PHASE_2_COMPLETION.md). No commit or push. Internal development
deployment only. Phase 2 remains **PARTIALLY_IMPLEMENTED — BLOCKED**.

**Status: IMPLEMENTED — internal Bandarban pilot.** Release `bandarban-2024-1-v2` was generated
from the two verified 2024_1 GLO-30 products, passed every QA gate below, is published for the
`internal` audience only, and is rendered by CesiumJS from actual child-tile requests. GEO-12
scientific validation remains **NOT_STARTED**. The surface is a DSM. Public redistribution is
blocked pending legal review (GOV-01).

**Production verification: PASSED** on 30 Oct 2026 (§13). **Visualization validation: PASSED**
the same day (§14). The 25 Oct attempt (§11) was blocked by internal disk and Docker's access
to the external drive. Those checks passed before this build.

## 1. Preflight

- Data root `/Volumes/2TB/Bangladesh-Digital-Twin` (HFS+, UUID
  `EEE2F25F-3236-361A-B097-6FFF7AF72E97`, `.volume-identity.json` verified). Compose mounts it as
  `/data`, with `raw/` and `manifests/` read-only.
- Docker volumes `bdtwin_pgdata` and `bdtwin_miniodata` present and untouched. PostgreSQL and
  MinIO were not reset.
- Boundary unit `BD2003` exists in `cod-ab-bgd-v03` with 7 ADM3 children.
- Source archives and GeoTIFFs were not re-downloaded or modified (checksums re-verified on
  every run).

## 2. Geoid grid (EGM2008)

| Item | Value |
| --- | --- |
| File | `processed/terrain/geoid/us_nga_egm08_25.tif` (external root) |
| Source | `https://cdn.proj.org/us_nga_egm08_25.tif` (official PROJ CDN), retrieved 2026-10-25T16:37:40Z |
| Size | 80,585,622 bytes |
| SHA-256 | `4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a` (computed after download, then pinned) |
| Licence | Public Domain (US NGA), per PROJ-data `us_nga/us_nga_README.txt` (copied to `geoid/evidence/`) |
| Grid | 8640×4321, 2.5′, EPSG:4979, `VERTICAL_OFFSET_GEOGRAPHIC_TO_VERTICAL` |

## 3. Vertical transform (`h = H + N`)

- PROJ 9.8.1 / pyproj 3.8.0. The pipeline is selected explicitly from `TransformerGroup`:
  `vgridshift grids=us_nga_egm08_25.tif multiplier=1`. The ballpark `noop` candidate is refused.
  `Transformer.from_crs` does not report the chosen operation until after `proj_trans`, so the
  gate also runs a probe transform and rejects a shift below 5 m.
- Without the grid PROJ returns `h = H` (100 → 100 m). With the grid, 92.20°E 21.80°N:
  100 → 47.288 m (N = −52.712 m).
- Independent reference: GeographicLib GeoidEval 2.5.2 (`egm2008-1`, cubic), 12 points in both
  cells and at 21.99 / 22.00 / 22.01°N. Max |PROJ − GeographicLib| **0.0048 m** (tolerance
  0.10 m). Evidence: `geoid/evidence/geographiclib_geoideval_egm2008_bandarban.json`
  (SHA-256 `4a7f4611cd466f1c134355b160c3059c8d1d5ddd9d46a72b5b5601641ce55c22`).
- Applied N over the clip: −53.51 to −50.81 m, mean |N| 52.03 m (spatially varying; no
  constant offset).
- Per-pixel datum QA at the 12 reference points: `h − H` vs applied N ≤ 2.3×10⁻⁵ m; applied N
  vs PROJ at the same pixel ≤ 1.7×10⁻⁶ m; applied N vs GeographicLib ≤ 0.0048 m.

Not survey-grade. The comparison verifies the transform implementation, not DEM accuracy.

## 4. Generator (`bdtwin-heightmap` 1.0.0)

Validated against CesiumJS 1.146.0 heightmap-1.0: 65×65 little-endian Uint16, row 0 north,
`height = enc/5 − 1000` (−1000 … 12,107 m, 0.2 m steps), child mask SW=1 SE=2 NW=4 NE=8, 1-byte
water mask.

Defects found and fixed before generation:

| Defect | Fix |
| --- | --- |
| Out-of-range heights were silently clipped | Raise instead |
| Sampling clamped to the raster edge, so distant posts copied edge heights | Posts outside the raster are 0 m (ellipsoid) |
| Bilinear ignored the half-pixel PixelIsPoint shift (~15 m) | Sample between pixel centres |
| Only one level-0 root tile written | Both roots written; `available[0]` = x 0–1 |
| Tile edges computed by addition | Computed from the index so neighbours share exact edges |
| Merge window not on the source pixel lattice (nearest-neighbour shift, up to 55 m error) | Clip snapped outward to whole source pixels |
| Tiles written into `releases/` before QA | Staged in scratch; moved into `releases/` only after QA |

## 5. Generation

```
bdtwin ingest copernicus --skip-acquire --actor "aaron (local development workstation)" \
  --clip-boundary-version cod-ab-bgd-v03
```

Run on the host venv (Docker Desktop virtiofs reports internal-disk free space for `/data`),
under a watchdog that kills the job if internal free space falls below 0.5 GiB.

- Clip: BD2003 + 0.05° → 92.0121–92.7301°E, 21.1335–22.4012°N; mosaic snapped to the source
  lattice, 2585×4564 px, bit-identical to source pixels.
- Release: `processed/terrain/releases/bandarban-2024-1-v2` (immutable).
  `bandarban-2024-1-v1` is retained with `QA_FAILED.json` (the 55 m merge defect). It was never
  registered or published.
- 755 tiles, z0–z12, 6,384,637 bytes (9.1 MiB on disk). Ellipsoidal heights −60.1 to 992.1 m.
- Database: dataset `copernicus-dem-glo30-bandarban-2024-1`, asset 2
  (`storage_key=processed/terrain/releases/bandarban-2024-1-v2`, licence evidence stored as a
  relative path), publication 4 (`internal`, active), 4 QA rows (all pass). No public
  publication.

## 6. QA (all passed)

| Check | Result | Tolerance |
| --- | --- | --- |
| Hierarchy | 755 declared = 755 on disk; every parent declared; child masks match `available`; both roots | exact |
| Bounds | `layer.json` bounds cover the clip | 1e-4° |
| Decode vs source raster (every tile, every post) | max 0.09999 m | 0.1 m (half the 0.2 m step) |
| Edges | 1,397 neighbour pairs, max delta 0 m | exact |
| Independent decode | 131,611 posts in 37 tiles at z8, z11 and z12, including tiles crossing 22°N: max 0.100 m vs GDAL bilinear (XSCALE=YSCALE=1) on the original tiles plus PROJ N per post | 0.25 m |
| Seam | N21 top row vs N22 bottom row at 22°N: 3601/3601 columns identical | exact |
| NoData | none declared; 0 non-finite and 0 NoData posts in the clip | 0 |
| Outside clip | all posts outside the raster are 0 m | exact |

The 0.25 m independent tolerance is 0.1 m quantization plus float32 storage plus interpolation
noise. The observed maximum is at the quantization bound.

## 7. Internal publication

- `GET /api/v1/spatial/terrain/bandarban-2024-1-v2/layer.json` → 200 `application/json`.
- `…/{z}/{x}/{y}.terrain` → 200 `application/octet-stream`, 8,452 bytes.
- Both return `Cache-Control: private, no-store` and `X-Spatial-Audience: internal`.
- Served bytes identical to disk (`layer.json` + 50 random tiles, SHA-256).
- Out-of-range tile → 404; unpublished `v1` → 404; traversal → 404; z>16 → 422. Public audience
  → 404 (API test `test_public_terrain_tiles_denied`).
- Attribution: the Copernicus WorldDEM-30 notice in `layer.json`, the terrain status, and the
  3D map attribution line.

## 8. Cesium evidence

Playwright against the host dev server (Chromium 156, desktop project):

- Cesium requested 12 distinct tiles at levels 0–6 and 12, all 200. The engine preflight fetches
  only one.
- `sampleTerrainMostDetailed` on the live provider at three exact z12 post coordinates (ridge,
  lowland, 22°N seam tile) returned 991.99999 / −59.99999 / 30.60000 m. Independent Node decode
  of the same posts: 992.0 / −60.0 / 30.6 m. Difference < 1×10⁻¹⁰ m.
- `globe.getHeight` on the rendered level of detail: 486.6 / −52.6 / 135.4 m (relief, not 0).
- 0 WebGL console errors.
- Oblique comparison at an identical camera: the real-terrain horizon is a ridge silhouette;
  the ellipsoid horizon is smooth (`docs/screenshots/terrain-bandarban-oblique-real.png`,
  `…-ellipsoid.png`).
- District `BD2003` and the first ADM3 child persist through 2D↔3D. URL keeps `unit=` and
  `mode=3d`.
- A missing tileset falls back to the labelled ellipsoid with `data-terrain-state=error`.

## 9. Tests

| Suite | Passed | Skipped | Could not run |
| --- | --- | --- | --- |
| API (container, `bdtwin_test` DB) | 146 | 1 (OpenAPI contract needs the frontend mount) | — |
| API OpenAPI contract (host) | 3 | 0 | — |
| Vitest | 50 | 0 | — |
| Playwright (dev server, desktop + mobile) | 24 | 8 (deliberate desktop-only / mobile-only) | Production-build run: see below |

Not run: Playwright against a production build or the Compose web container. The
`bdtwin-web` image predates `maplibre-gl` and returns 500. A rebuild would add about 1.5 GB to
Docker's internal-disk image, which this host could not spare. ruff, mypy, ESLint and tsc are
clean.

## 10. Performance

| Metric | Value |
| --- | --- |
| Geoid grid | 80.6 MB (external) |
| Processing | 15.1 s pipeline, 19 s wall including CLI start |
| Peak RSS | 484 MB (`time -l`), peak footprint 551 MB |
| Peak scratch | 95.7 MB (external) |
| Output | 6.38 MB, 755 tiles |
| Internal SSD free | 3.83 GiB before; ≥ 3.69 GiB throughout processing |
| External HDD free | 1855.005 GiB before; 1854.372 GiB after (includes 572 MB Playwright browsers in scratch) |
| `layer.json` latency | p50 2.9 ms, p95 3.8 ms (warm) |
| Tile latency | p50 3.8 ms, p95 16.9 ms, max 345 ms (cold read) |
| First real-terrain render | 1.43 s (navigation to `globe.tilesLoaded`, warm dev server) |
| Browser JS heap | 93 MiB |
| WebGL errors | 0 |
| 2D→3D / 3D→2D | 1,272 ms / 734 ms |

The internal SSD fell to 0.82–1.60 GiB at times during browser work. That was macOS swap growth
from memory pressure (8 GiB RAM), not project writes. A watchdog with a 1.0 GiB floor guarded the
browser runs. The 3 GiB target was met during processing but not throughout the session.

## 11. Production verification (25 Oct 2026) — BLOCKED

**Status: PRODUCTION VERIFICATION — BLOCKED.** The internal pilot stays IMPLEMENTED (§1–10).
Release integrity was re-verified. The production web image was not built, so production-mode
Playwright did not run. No production result is claimed.

### Why the old web container returned 500

Compose `web` builds the Dockerfile `dev` target and bind-mounts `src/` and `public/`.
`node_modules` is frozen at image build time. Image `bdtwin-web:latest` (`db045003c680`, built
2026-10-18) predates `maplibre-gl` and `cesium`. Container logs: `Module not found: Can't
resolve 'maplibre-gl'` / `'cesium'`. Compose had no production web service.

Fix: Compose service `web-prod` (profile `prod`, image `bdtwin-web:prod`) builds the existing
`prod` target (standalone `node server.js`, no source mounts, runtime-only
`API_INTERNAL_URL`/`INTERNAL_ACCESS_TOKEN`). `npm cache clean --force` removes the npm cache
from the dependency layer. API-backed pages are `force-dynamic` and read env at runtime, so no
secret or API URL is inlined into the build.

### Storage audit and cleanup

| Item | Before | Action | After |
| --- | --- | --- | --- |
| Internal free | 3.83 GiB | — | 5.66 GiB (Docker stopped) |
| Swap (internal SSD) | 12.5 GiB used / 13 files | — | 10.6 GiB / 12 files |
| `apps/web/.next` | 500 MB | removed (no process using it) | 0 |
| `services/api/.mypy_cache`, `__pycache__` | 65 MB | removed | 0 |
| `bdtwin-web:latest` + stopped `bdtwin-web-1` | ~0.9 GiB unique | removed (broken, stateless, regenerable) | 0 |
| Docker logs | 30 MB | kept | — |
| Docker build cache | 5.2 GB | kept (partly other projects) | 6.2 GB (+ base-image layers pulled by the aborted build) |
| Other projects' images (~19 GB), `~/.npm/_cacache` (4.7 GB) | — | kept (not project-owned; your decision) | — |

Not touched: volumes, `Docker.raw`, datasets, releases, `.env`, source.

The 10–15 GiB target was not reachable safely. Swap is the dominant internal consumer: 8 GiB RAM,
with about 10–12 GiB swapped by long-running desktop apps (Cursor, Claude, ChatGPT, Chrome) and
the Docker VM. macOS deletes swapfiles only when that memory is released.

### Bounded build attempt

`docker compose --profile prod build web-prod` ran under a watchdog with a 2.0 GiB internal floor
(`scratch/terrain/disk_watchdog.sh`). Free space was 4.23 GiB at start. Docker's VM footprint
swelled to 3.7 GB resident + 5.7 GB compressed, swap grew 14 → 15 GiB, and free space reached
1.91 GiB after 36 s (`npm ci`). The watchdog cancelled the build. No image was produced.

While idle with Docker running, free space kept falling (2.3 → 1.46 GiB). Docker Desktop was
stopped as a safety measure. Free space returned to 5.66 GiB within 30 s.

### Docker lost access to the external drive after relaunch

After the Docker Desktop restart, the VM gets `Operation not permitted` on `/Volumes/2TB`,
while the host can read it. The API fails closed: readiness 503 (`data_volume` check), terrain
`layer.json` and tiles 404, no fallback to the internal disk. Restoring access needs Docker's
macOS removable-volume permission (System Settings → Privacy & Security → Files and Folders →
Docker → Removable Volumes).

| Check (API, before Docker was stopped) | Result |
| --- | --- |
| DB, migrations (head `c2e0a11a7e25`), Redis, MinIO | ok |
| `data_volume` | error (permission), readiness 503 |
| v2 `layer.json` / tile | 404 (fail closed) |
| v1, out-of-range, traversal | 404; z17 → 422 |
| Headers | `private, no-store`, `X-Spatial-Audience: internal` |

### Terrain integrity (host, read-only)

`scratch/terrain/verify_release_integrity.py` re-ran `validate_tileset` against the retained v2
ellipsoidal mosaic. All 8 checks passed:

- 755 tiles, declared = on disk.
- Tiles plus `layer.json` = 6,384,637 bytes (manifest).
- `layer.json` SHA-256 matches `processing.json`.
- Every tile 8,452 bytes.
- 1,397 edges exact.
- Decode ≤ 0.09999 m vs source.
- No release file's mtime changed during the check.

Per-tile SHA-256 values are recorded outside the release in
`scratch/terrain/evidence/bandarban-2024-1-v2-integrity-2026-10-25.json` (SHA-256 `c49545bc…e4267`).
v1 remains on disk with `QA_FAILED.json` and returned 404. The database registration was not
re-queried because Docker was stopped; the §5 registration is unchanged.

### Zero-height filler

539,692 decoded posts are exactly 0 m:

- 537,671 lie outside the source raster: ellipsoid filler.
- 2,021 lie inside coverage: measured ellipsoidal heights within ±0.1 m that quantize to 0 m.

Heightmap-1.0 has no NoData value, so filler and a measured 0 m cannot be told apart by value,
only by position. Rendered without context, the coverage edge looks like a step of about 50 m
onto a flat 0 m plain. The release bytes are unchanged.

Safeguard (viewer-side, backward-compatible):

- `CesiumEngine` reads `layer.json` `bounds`, outlines the measured coverage in 3D (not
  selectable), and exposes `data-terrain-coverage`. Whole-world or invalid bounds draw nothing.
- The terrain notice states that outside the outline the surface is 0 m ellipsoid filler, not
  terrain.
- Vitest 51/51.

### Not run on 25 Oct

Superseded by §13. On that date the production image, container health, production Playwright,
and production performance were not run.

## 12. Remaining limitations

- GEO-12 scientific validation: NOT_STARTED. Rendering is not validation.
- DSM, not bare earth. Not survey, flood, irrigation, drainage, bathymetry, or parcel use. Not
  government-certified.
- Public redistribution blocked (GOV-01 / legal review).
- Production Playwright did not call `sampleTerrainMostDetailed`. The production bundle omits
  `window.__bdtwinCesium`. Cesium's own tile requests and the coverage outline are the production
  render evidence. In-page height sampling remains the dev-server result in §8.
- Quantized-mesh (Cesium Terrain Builder) remains the intended production format.
- National DEM (Stage 2D-D): catalogue research is recorded in
  [NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md). This production-verification
  section did not acquire it. Milestone 2E is §15, not this section.

## 13. Production verification (30 Oct 2026) — PASSED

**Status: PASSED.** `bandarban-2024-1-v2` was not modified. GEO-12 scientific validation remains
NOT_STARTED. Milestone 2E had not started when this section was written; see §15. Nothing was committed or pushed.

### Preflight

| Check | Result |
| --- | --- |
| Volume UUID | `EEE2F25F-3236-361A-B097-6FFF7AF72E97` |
| Data root | `/Volumes/2TB/Bangladesh-Digital-Twin` |
| Docker read of that root | `layer.json` 3,377 bytes from inside a container |
| `scripts/verify_storage_cutover.py` | ok. The same-device check no longer fails just because the repository also lives on `/Volumes/2TB` (`/Volumes/2TB/bangladesh-agriculture`). It still fails if `HOST_DATA_ROOT` is the boot volume or the repository `data/` directory. |
| PostgreSQL, Redis, MinIO, API | healthy. Migrations at head `c2e0a11a7e25`. |
| `GET /api/v1/health/ready` | 200. `data_volume` ok. |
| Internal free space before the build | 10.19 GiB. Swap 4.9 GiB used of 6.1 GiB. |
| Release integrity | 8/8 checks passed again. 755 tiles. Release mtimes unchanged. v1 still `QA_FAILED.json` and HTTP 404. |

### Image and container

`docker compose --profile prod build web-prod` finished in 251 s. Watchdog floor 4.0 GiB was not
breached. Minimum internal free space during the build was 6.72 GiB. Swap grew from 6.1 GiB to
7.2 GiB.

Image `bdtwin-web:prod`, id `sha256:47ea5f176ff1f5a4f078f1dbea0ec884f944f52e76bfcac0e475b350823a956f`,
117 MB, built 2026-10-30T22:02:41Z. A search of `.next/static` found no database, MinIO, or CDSE
password names. `window.__bdtwinCesium` is not in the image.

`bdtwin-web-prod-1` became healthy. `GET /healthz` 200. `GET /map?unit=BD2003&mode=3d` 200.
Terrain `layer.json` through the web hop is 200 `application/json`, `Cache-Control: private, no-store`,
`X-Spatial-Audience: internal`. v1 remains 404.

### Playwright against the production container

`E2E_BASE_URL=http://127.0.0.1:3000`, one worker, browsers from the external scratch directory.
**24 passed, 8 skipped, 0 failed** (82 s). Skips are the existing desktop-only and mobile-only tests.

Cesium, in that production page, requested 14 terrain tiles at levels 0, 1, 2, 6, and 12, all
HTTP 200. `data-terrain-state=real`. The coverage attribute is the release bounds. Node decode of
the ridge, lowland, and 22°N seam posts is 992 m, −60 m, and 30.6 m (relief 1,052 m). The page
did not sample those heights: the debug hook is absent, so `rendered` and `detailed` are empty.
WebGL console errors: none. Screenshot:
`docs/screenshots/terrain-bandarban-production.png` (coverage outline on the globe; no shaded
ridgeline, because lighting and terrain normals stay off).

2D→3D 1,653 ms, 3D→2D 892 ms, district BD2003 kept. Ellipsoid fallback test passed
(`data-terrain-state=error`). A request header cannot switch the live server to the public
audience; the response stays `internal`. Public denial of an internal tileset is the API test
`test_public_terrain_tiles_denied`, not this process.

### Production performance

| Metric | Value |
| --- | --- |
| Build | 251 s |
| Image | 117 MB |
| `/healthz` | p50 1.8 ms, p95 3.8 ms (n=20, warm) |
| `layer.json` via web | p50 5.6 ms, p95 9.3 ms |
| One z12 tile via web | p50 4.3 ms, p95 10.7 ms |
| First real-terrain paint | 1,394 ms |
| Browser JS heap | 34 MiB |
| WebGL errors | 0 |
| Internal free | 10.19 GiB before the build; 6.72 GiB minimum during it; 5.37 GiB after Playwright |
| Swap | 4.9 GiB used before the build; 7.5 GiB used of 8.2 GiB after Playwright |
| External free | 1851 GiB |

The stack was left running.

## 14. Visualization validation (30 Oct 2026) — VALIDATED

**Status: MILESTONE 2D — VISUALIZATION VALIDATED.** The immutable release
`bandarban-2024-1-v2` was not regenerated and was not modified. GEO-12 scientific validation
remains **NOT_STARTED**. This check is about rendering the existing heightmap, not calibrating it.
Milestone 2E had not started when this section was written; see §15. Nothing was committed or pushed.

### Root cause

The earlier production screenshot showed the coverage outline because selecting Bandarban called
`camera.flyTo` on the district rectangle. That is a near-nadir framing. The globe base colour is
uniform (`#e8eef4`) and there is no imagery, so displaced vertices are not visible except as a
horizon silhouette outside that frame.

Heightmap-1.0 tiles do not contain vertex normals. In the installed Cesium 1.146.0 sources:

- `GlobeFS.glsl` compiles `ENABLE_VERTEX_LIGHTING` only from `enableLighting && hasVertexNormals`.
- `CesiumTerrainProvider.js` appends an `octvertexnormals` or `vertexnormals` extension only when
  `requestVertexNormals` is set **and** `layer.hasVertexNormals` is already true. That flag comes
  from a quantized-mesh layer extension. `requestVertexNormals` does not invent normals for a
  heightmap tile.
- `ElevationRampMaterial.js` colours `materialInput.height`, which is the decoded mesh height.

Slope shading and day/night lighting therefore cannot show this relief. An elevation colour ramp
can, because it reads the same posts Cesium already decoded. The engine leaves
`globe.enableLighting` off. It does not claim normals were generated.

### What changed (viewer only)

- When the URL pitch is below 20° and the selected district intersects measured coverage, the
  camera flies to `terrainObliqueView`: 0.07° south of the verified ridge post, 8,000 m above the
  ellipsoid, heading 0 (looking north), MapLibre pitch 48° (Cesium pitch −42°). The target is that
  ridge post when it lies inside the district bounds and the coverage bounds.
- When the URL pitch is already at least 20°, that camera is reapplied and any district-rectangle
  flight is cancelled. The ellipsoid comparison was a distant district edge until this was in
  place, because the reload still fitted the district rectangle.
- A display-only `ElevationRamp` from −100 m to 1,100 m is applied only while the real provider
  is active. Default `scene.verticalExaggeration` is 1.0. The optional 2.0 control is labelled
  "display only, not measured terrain". It is not written into tiles, and
  `sampleTerrainMostDetailed` returns unexaggerated heights.
- The production bundle samples the three verified posts with `sampleTerrainMostDetailed` on the
  viewer's own provider and writes `data-terrain-samples`. It does not expose
  `window.__bdtwinCesium`. `data-camera` is `lon,lat,height,heading,pitch,roll`.

### Geometry

Production page, exaggeration 1. Node decodes the tile bytes with the heightmap-1.0 formula
(encoded / 5 − 1000). The page reports `sampleTerrainMostDetailed` through `data-terrain-samples`.
Tolerance 0.01 m.

| Post | Longitude | Latitude | Expected | Observed | Difference |
| --- | --- | --- | --- | --- | --- |
| Ridge, z12/6203/2543 row 11 col 24 | 92.6092529296875 | 21.789321899414062 | 992 m | 992.00 m | < 0.01 m |
| Lowland, z12/6190/2540 row 17 col 35 | 92.04551696777344 | 21.653366088867188 | −60 m | −60.00 m | < 0.01 m |
| Seam, z12/6205/2548 row 32 col 32 | 92.70263671875 | 21.99462890625 | 30.6 m | 30.60 m | < 0.01 m |

Ridge minus lowland is 1,052 m. The production debug hook was absent (`rendered=[]`,
`detailed=[]`), which is required.

### Camera and screenshots

Viewport 1280×720. Both frames use the production container. Lighting is off in both.
The colour ramp is on only for the real provider, because it is keyed to mesh height; a flat
ellipsoid would be one colour even with the ramp. Heading 0° and 360° are the same direction.

| | Longitude | Latitude | Height | Heading | Pitch | Roll |
| --- | --- | --- | --- | --- | --- | --- |
| Real terrain | 92.6093 | 21.7193 | 8,000 m | 0° | 48° | 360° |
| Ellipsoid | 92.6093 | 21.7193 | 8,023.2 m | 360° | 48° | 360° |

The height difference is 23 m, 0.29% of 8 km, from the zoom↔height rounding in the URL. The test
allows 15% and 0.02° on the position.

- Real: `docs/screenshots/terrain-bandarban-production-real.png`
- Ellipsoid: `docs/screenshots/terrain-bandarban-production-ellipsoid.png`

The real frame shows valley and ridge structure, including a pale high patch. The ellipsoid frame
is the flat neutral surface at the same camera. Zero-height filler outside the source raster is
not presented as measured terrain; the coverage outline and the terrain notice still say so.

### Playwright, image, release

`E2E_BASE_URL=http://127.0.0.1:3000`, one worker. **24 passed, 8 skipped, 0 failed** (1.7 min).
The terrain test saw 56 tiles at levels 0–6 and 12, every observed response HTTP 200. WebGL
console errors and other browser console errors were asserted empty. District BD2003 and the
URL pitch survived the ellipsoid reload. The public-tile route test still returns 404.
`data-terrain-exaggeration` is `1`.

Image `bdtwin-web:prod`
`sha256:b071af4cee58eb5101e2907f483c9716a791bc9fc78f45780d7e0b82cb4475a4`,
117 MB, built 2026-10-30T22:36:08Z. This supersedes `sha256:47ea5f17…3956f` from §13.

Release check, read-only, after the viewer edits: 755 tiles, every tile 8,452 bytes,
tiles plus `layer.json` = 6,384,637 bytes, `layer.json` SHA-256
`3ed973110cb566aeb13082e3954669f54d4fc1da7080b9574e3ca4a6689fbd0f` matches
`processing.json`. `bandarban-2024-1-v1/QA_FAILED.json` is still present. The release directory
was not written. The full rasterio re-decode script was not re-run in this pass; the byte
identity check is the evidence that the files are the accepted release.

### Performance and storage

| Metric | Value |
| --- | --- |
| Volume UUID | `EEE2F25F-3236-361A-B097-6FFF7AF72E97` |
| API readiness before the rebuild | 200, `data_volume` ok |
| Final image build | succeeded; host free minimum 8.40 GiB |
| Cold real-terrain paint (dedicated run) | 7,728 ms, 60 tiles, JS heap 67 MiB |
| Warm paint inside the full suite | 1,292 ms, 56 tiles, JS heap 59 MiB |
| Full-suite host free | minimum 7.30 GiB; 7.30 GiB after |
| Swap after the suite | 7.8 GiB used of 9.2 GiB |
| External free | about 1,851 GiB |

Docker's build cache was pruned inside the VM before the final image build so the virtual disk
did not have to grow. Volumes, source datasets, and terrain releases were not deleted.

### Still out of scope

GEO-12 scientific validation is not started. Copernicus DEM GLO-30 is a digital surface model.
This milestone does not validate flood simulation, drainage, irrigation design, river bathymetry,
parcel elevation, or government-certified topography. National terrain coverage (Stage 2D-D)
had not been started when this section was written. The 30 October 2026 priority correction
opens 2D-D as catalogue research
([NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md)); that research does not
change this section's finding that the Bandarban work did not acquire a national DEM.
Milestone 2E, the validation pass, is §15. Quantized-mesh, with real vertex
normals, remains future work; this viewer does not pretend those normals exist.

## 15. Milestone 2E — validation and stabilization (30 Oct 2026)

**Milestone 2E: IMPLEMENTED** as the Part 23 validation pass. **Phase 2:
PARTIALLY_IMPLEMENTED — BLOCKED.** The narrative report, the twenty exit checks, and the
accessibility findings are in [PHASE_2_COMPLETION.md](PHASE_2_COMPLETION.md). This section is
the evidence log. No commit, push, dataset deletion, database reset, or terrain regeneration.

Production image unchanged: `sha256:b071af4cee58eb5101e2907f483c9716a791bc9fc78f45780d7e0b82cb4475a4`.
Source fixes after that image (pitch-ref lint, district listbox roles) are not in the image.

### Import verification

Checked read-only on 30 Oct 2026. This is not scientific validation and not government certification.

| Item | Result |
| --- | --- |
| Divisions / districts / ADM3 | API totals 8 / 64 / 507, HTTP 200 |
| WorldCover Map COGs (6) | SHA-256 matches `SPATIAL_DATASETS.md` |
| HydroRIVERS Asia zip | SHA-256 `29780b0a…8525`, 90,510,995 bytes |
| GLO-30 N21 and N22 GeoTIFFs | SHA-256 matches `COPERNICUS_DEM.md`, 51,897,972 bytes each |
| EGM2008 grid | SHA-256 `4191d471…f17a`, 80,585,622 bytes |
| GeographicLib evidence | SHA-256 `4a7f4611…5c22` |
| `bandarban-2024-1-v2` | 755 tiles, every tile 8,452 bytes, tiles + `layer.json` = 6,384,637 bytes, `layer.json` SHA-256 `3ed97311…bd0f` |
| Failed v1 | `QA_FAILED.json` present; `layer.json` HTTP 404 |

Search `Bandarban` returns district `BD2003` and ADM3 hits. Terrain status: `surface=dem`,
`publication_status=active`, version `bandarban-2024-1-v2`.

### Automated tests

| Suite | Result |
| --- | --- |
| Models ruff, format, mypy, pytest | Passed. 7 tests |
| API ruff, format | Passed |
| API mypy | Passed after annotating `unit_settings: Settings` on two volume tests |
| API pytest | 146 passed, 1 skipped (`test_openapi_export.py`: frontend contract not mounted), 10 warnings |
| Web eslint, tsc, vitest | Passed. 52 tests |
| Production Playwright, `http://127.0.0.1:3000`, workers 1 | 24 passed, 8 skipped, 0 failed, 1.3 min |
| `verify_storage_cutover.py` | `status=ok` |

Playwright skips, by design: desktop skips the mobile-only navigation test; Pixel 7 skips the
skip link, search keyboard checks, focus recovery, and every 3D terrain test. 3D is desktop-only.

### Licensing and authorization

- Internal terrain publication is active. Unknown versions and `bandarban-2024-1-v1` return 404.
- A traversal-like version (`..%2F..%2Fetc`) returns 404. The version is a database lookup, not a
  filesystem join. The stored-key gap in `resolve_data_path` was closed after this section;
  see §16.
- A request header cannot switch audience. Public denial of terrain tiles is the integration
  test `test_public_terrain_tiles_denied`, which passed inside the 146. The live process is internal.
- GOV-01 legal approval was not changed. It remains BLOCKED.

### Accessibility

axe-core 4.14 against the production server, tags `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`,
`wcag22a`, `wcag22aa`. Desktop 1280×720 and Pixel 7. Pages: `/`, `/map`, `/geography`,
`/datasets`, `/crops`, `/scenarios`, `/system`, `/datasets/does-not-exist`.

Confirmed violations, both viewports, `/map` only: `aria-required-children`,
`aria-required-parent`, and `listitem` on the district listbox (64 options wrapped in `li`
inside `role="listbox"`). Source now sets `role="presentation"` on those `li` elements and
renders an empty search result as `role="status"` instead of an empty listbox. The production
image was not rebuilt, so the running server still has the violation.

Incomplete axe contrast results are unscored: axe could not sample cells clipped by horizontal
table scroll. Reflow at 320 CSS pixels did not overflow the page. Reduced motion set link
transitions to 0.01 ms. Keyboard focus on the home page showed a 3 px solid outline. Native
13×13 checkboxes were left as user-agent controls (WCAG 2.2 2.5.8 exception). A live
VoiceOver or NVDA session was not run. A11Y-03 stays IN_PROGRESS. Conformance is not claimed.

### Performance (warm, 30 Oct 2026, n=20 unless noted)

No approved numeric targets exist. Comparison is to §13 and §14.

| Measurement | This pass | Earlier record |
| --- | --- | --- |
| API `/health/ready` p50 / p95 | 15.28 / 28.87 ms | readiness check, not the old `/healthz` figure |
| Web `/healthz` p50 / p95 | 6.75 / 55.5 ms | p50 1.8 ms, p95 3.8 ms (§13) |
| District list p50 / p95 | 12.64 / 59.79 ms | — |
| Search `Bandarban` p50 / p95 | 9.19 / 32.99 ms | — |
| Layer list p50 / p95 | 6.60 / 19.93 ms | — |
| `layer.json` via web p50 / p95 | 8.88 / 27.36 ms | p50 5.6 ms, p95 9.3 ms |
| z12 tile `6203/2543` via web p50 / p95 | 5.30 / 14.33 ms | p50 4.3 ms, p95 10.7 ms |
| Playwright 2D→3D / 3D→2D | 1,821 / 133 ms | suite 2,286 / 365 ms; earlier 1,653 / 892 ms |
| Warm first terrain paint | 673 ms, 56 tiles, JS heap 65 MiB | warm 1,292 ms / 59 MiB; cold 7,728 ms / 67 MiB |
| Decoded samples | 992, −60, 30.6 m | same posts, within 0.01 m |
| Internal free after this pass | 6.79 GiB | 7.30 GiB after §14 |
| Swap after this pass | 9.7 GiB used of 10.2 GiB | 7.8 GiB of 9.2 GiB |
| External free | 1,851.40 GiB | about 1,851 GiB |

The faster warm paint and the smaller 3D→2D time match a hot tile cache. The cold 7,728 ms run
was not repeated: swap was nearly full and internal free space was under the 10 GiB rebuild
comfort line. Web `/healthz` p95 of 55 ms is slower than §13 and still well under a second.
The Playwright terrain test asserts an empty console and an empty page-error list. No WebGL
error was reported by that assertion.

## 16. Post-2E path containment (30 Oct 2026)

**Source implementation: complete. Production web rebuild: blocked by resources.** Phase 2
remains **PARTIALLY_IMPLEMENTED — BLOCKED**. The release directory was not written.

`resolve_data_path` rejected `..` and absolute paths only after this section. The old function
returned an existing absolute file as-is, and `root / key` lets `..` leave the root.
`tests/test_path_containment.py` now covers relative and nested keys, an empty key, `..`,
`folder/../../file`, absolute paths, the `/data/` container prefix, the `/data-other` sibling
prefix, symlink escape, an in-root symlink, a broken symlink, a missing root, a wrong volume
UUID, Windows separators and drive strings, and the mounted Bandarban and WorldCover keys.

Live API after the change, same container, no image rebuild: `layer.json` HTTP 200 (3,377
bytes), tile `12/6203/2543.terrain` HTTP 200 (8,452 bytes), `v1` and an unknown version HTTP
404, WorldCover raster tiles HTTP 200. The mounted-release test checked 755 tiles of 8,452
bytes and `layer.json` SHA-256 `3ed97311…bd0f`.

API pytest: **168 passed, 1 skipped**. Web vitest: **55 passed**, including axe-core 4.14 on
the district listbox and the search listbox. Manual screen-reader validation was not performed.

Warm API timings (n=20), not comparable to the cold browser paint in §14: readiness p50
13.47 ms (2E p50 15.28 ms); `layer.json` p50 2.37 ms (2E API p50 5.72 ms); one z12 tile p50
2.53 ms (2E API p50 4.88 ms). Browser paint, 2D/3D switch, heap, and WebGL were not
remeasured because the web image did not change.

Internal free space 6.37 GiB. Swap 8.6 GiB used of 10.2 GiB. External free 1,851.40 GiB.
A Docker web rebuild was not started. The running image remains
`sha256:b071af4cee58eb5101e2907f483c9716a791bc9fc78f45780d7e0b82cb4475a4`.
