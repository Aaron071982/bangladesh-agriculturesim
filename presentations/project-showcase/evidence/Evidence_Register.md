# Evidence register: Bangladesh National Agricultural Digital Twin project showcase

Prepared 31 October 2026 from the repository at /Volumes/2TB/bangladesh-agriculture and the data root /Volumes/2TB/Bangladesh-Digital-Twin. Every major claim in the deck maps to one or more entries below. 'Verified for this deck' means re-checked during preparation; 'Documented in project record' means taken from the project's own validation documents without re-running tests. No tests, builds, downloads or DEM processing were run for this deck. The application was not running on 31 Oct 2026 at preparation time, so no new screenshots were captured; all screenshots are existing project captures.

## Claims

| ID | Claim | Slides | Evidence | Evidence date | Verification status |
|---|---|---|---|---|---|
| E01 | 144 requirements; 45 implemented; 42 tested; 0 scientifically validated | 2, 5, 27 | docs/REQUIREMENTS_MATRIX.md (summary table + maintenance script) | 2026-10-30 | Verified for this deck: maintenance script re-run on 31 Oct 2026 returned 144 / 45 / 42 / 0 |
| E02 | Per-module implementation counts (M01 12 implemented, etc.) | 21 | docs/REQUIREMENTS_MATRIX.md rows, counted by ID prefix | 2026-10-30 | Verified for this deck: counted from matrix rows on 31 Oct 2026 |
| E03 | Not legally approved; not government-certified; not publicly deployed | 1, 2, 5, 27, 28 | docs/DEVELOPMENT_PRIORITIES.md (status words); GOV-01 row; README.md status; docker-compose binds 127.0.0.1 | 2026-10-30 | Documented in project record (not independently re-run for this deck) |
| E04 | Phase 2 PARTIALLY_IMPLEMENTED, BLOCKED; Milestone 2E recorded | 1, 26 | README.md; docs/PHASE_2_COMPLETION.md; docs/ROADMAP.md | 2026-10-30 | Documented in project record (not independently re-run for this deck) |
| E05 | 8 divisions / 64 districts / 507 upazilas (COD-AB v03) | 2, 6, 7, 17, 28 | docs/DEMO_FEATURE_STATUS.md; PHASE_2_COMPLETION.md §4 (API totals); data/raw/cod-ab-bgd/v03-20260126/source/bgd_admin_boundaries.geojson.zip | 2026-10-31 | Verified for this deck: feature counts read from source GeoJSON (8/64/507) |
| E06 | COD-AB source SHA-256 ec54c97c…ec9e5 matches project record | 7 | /Volumes/2TB/Bangladesh-Digital-Twin/raw/cod-ab-bgd/v03-20260126/SHA256SUMS | 2026-10-19 | Verified for this deck: sha256sum computed on staged copy 31 Oct 2026 |
| E07 | Boundary import 0 repairs; approved_internal; not certified; missing Bangla names not generated | 7, 27 | REQUIREMENTS_MATRIX.md GEO-03; screenshot app-district-drawer-bandarban-2026-10-31.png | 2026-10-30 | Documented in project record (not independently re-run for this deck) |
| E08 | National MapLibre map with boundaries, WorldCover and HydroRIVERS renders | 6, 9, 10, 17, 18 | assets/screenshots/app-2d-national-map-2026-10-31.png (from .tmp-maplibre-national.png); DEMO_FEATURE_STATUS.md browser evidence | 2026-10-31 | Authentic screenshot (existing project capture) |
| E09 | MapLibre GL 5.7.3, CesiumJS 1.146.0, Next.js 16.4.2, React 19.3.1 | 15 | apps/web/package.json | 2026-10-31 | Verified for this deck |
| E10 | URL view state (unit, lng, lat, z, layers) | 6, 16, 17 | Request log .demo-web-dev.log (e.g. /map?unit=BD20030014&lng=…&layers=…); LAYER_SYSTEM.md; apps/web/src/features/map/map-state.ts | 2026-10-31 | Verified for this deck: observed in dev-server log |
| E11 | Country click (BGD) treated as national context | 6 | DEMO_FEATURE_STATUS.md root-cause table; vitest national-map / map-state | 2026-10-31 | Documented in project record (not independently re-run for this deck) |
| E12 | Search endpoint /api/v1/spatial/admin/search; placeholder text; warm p50 9.19 ms | 8 | services/api/app/api/v1/spatial.py; apps/web/src/features/map/AdminSearch.tsx; PHASE_2_COMPLETION.md §11 | 2026-10-30 | Verified for this deck (route and placeholder in source); timing Documented in project record (not independently re-run for this deck) |
| E13 | District list and Bandarban drawer with 7 ADM3 children | 8 | assets/screenshots/app-district-drawer-bandarban-2026-10-31.png (from .tmp-page-screenshot.png) | 2026-10-31 | Authentic screenshot (existing project capture) |
| E14 | Listbox keyboard fix in source but not in production image | 5, 8 | PHASE_2_COMPLETION.md §8 and §19 | 2026-10-30 | Documented in project record (not independently re-run for this deck) |
| E15 | WorldCover v200 2021, 6 tiles, SHA-256 match, CC BY 4.0, class 40 = cropland not rice, internal only | 9, 14, 27 | docs/SPATIAL_DATASETS.md; PHASE_2_COMPLETION.md §4; data/raw/worldcover/v200/2021/SHA256SUMS | 2026-10-30 | Documented in project record (not independently re-run for this deck) |
| E16 | WorldCover: Sentinel-1/2 derived, 11 classes | 9 | Attribution line in app capture (Copernicus Sentinel data 2021); ESA product documentation referenced in SPATIAL_DATASETS.md | 2026-10-31 | General product knowledge consistent with in-app attribution; class count not stated in repo |
| E17 | HydroRIVERS v1, 25,341 reaches, modelled 15 arc-second network, redistribution not permitted | 10, 14, 27 | docs/SPATIAL_DATASETS.md; docs/RIVER_NETWORK.md | 2026-10-19 | Documented in project record (not independently re-run for this deck) |
| E18 | Layer panel controls and availability states | 11, 16 | docs/LAYER_SYSTEM.md; apps/web/src/features/map/LayerPanel.tsx | 2026-10-31 | Verified for this deck (source read); slide 11 is a schematic, not a screenshot |
| E19 | No approved basemap (GEO-09 blocked) | 6, 11, 26, 28 | REQUIREMENTS_MATRIX.md GEO-09; DEMO_FEATURE_STATUS.md | 2026-10-30 | Documented in project record (not independently re-run for this deck) |
| E20 | Bandarban terrain release bandarban-2024-1-v2: 755 tiles, z0–z12, immutable; v1 failed QA | 12, 26 | REQUIREMENTS_MATRIX.md GEO-12; PHASE_2_COMPLETION.md §4; processed/terrain/releases/ (v1, v2 present) | 2026-10-30 | Documented in project record (not independently re-run for this deck); release directories observed 31 Oct 2026 |
| E21 | 3D terrain renders real ridges and valleys | 12, 19 | assets/screenshots/app-3d-bandarban-terrain-2026-10-31.png; app-3d-bandarban-oblique-2026-10-31.png; app-3d-bandarban-production-image-2026-10-30.png | 2026-10-30 / 2026-10-31 | Authentic screenshot (existing project capture) |
| E22 | EGM2008 → ellipsoid h = H + N; PROJ vs GeographicLib ≤ 4.8 mm; samples 992 / −60 / 30.6 m within 0.01 m | 13, 27 | REQUIREMENTS_MATRIX.md GEO-12; PHASE_2_COMPLETION.md §6; TerrainNotice.tsx | 2026-10-30 | Documented in project record (not independently re-run for this deck) |
| E23 | GLO-30 is a DSM; not bare earth, survey, flood or irrigation; 0 m filler outside coverage; GEO-12 not started | 13, 27 | PHASE_2_COMPLETION.md §13; apps/web/src/features/map/TerrainNotice.tsx | 2026-10-31 | Verified for this deck (on-screen copy read in source) |
| E24 | 2D→3D 1,821 ms, 3D→2D 133 ms warm; 3D desktop-only | 12 | PHASE_2_COMPLETION.md §7 and §11 | 2026-10-30 | Documented in project record (not independently re-run for this deck) |
| E25 | Public audience gets 404 for terrain | 12, 15 | PHASE_2_COMPLETION.md §9; test_public_terrain_tiles_denied | 2026-10-30 | Documented in project record (not independently re-run for this deck) |
| E26 | 27 land cells, 2 acquired, 25 remaining ≈ 2.56 GiB; 38 cells intersect buffered rectangle | 5, 26 | docs/NATIONAL_TERRAIN_RESEARCH.md | 2026-10-31 | Documented in project record (not independently re-run for this deck); cell grid on slide 26 drawn from the listed 27 cell IDs |
| E27 | Test results: API 168 passed / 1 skip; web vitest 55; Playwright 24 passed / 8 skipped; models 7 | 2, 15 | PHASE_2_COMPLETION.md §5, §6, §19 | 2026-10-30 | Documented in project record (not independently re-run for this deck) (tests were not re-run for this deck) |
| E28 | CI defined but never executed; repository has no commits | 15, 26 | REQUIREMENTS_MATRIX.md PLAT-08; `git log` returned 'does not have any commits yet' on 31 Oct 2026 | 2026-10-31 | Verified for this deck |
| E29 | Stack: FastAPI, SQLAlchemy, GeoAlchemy2, Rasterio, Shapely, PyProj, pyshp, MinIO client, Redis | 15 | services/api/pyproject.toml | 2026-10-31 | Verified for this deck |
| E30 | PostgreSQL 16 + PostGIS 3.5; Redis and MinIO provisioned; MinIO unused by app code (PLAT-12) | 15 | README.md; ARCHITECTURE.md; REQUIREMENTS_MATRIX.md PLAT-12/13; PHASE_2_COMPLETION.md §6 (PostGIS 3.5.3) | 2026-10-30 | Documented in project record (not independently re-run for this deck) |
| E31 | External data volume UUID-checked, fail-closed | 15 | /Volumes/2TB/Bangladesh-Digital-Twin/.volume-identity.json; scripts/demo_web_dev.sh; STORAGE.md | 2026-10-25 | Verified for this deck (identity file read) |
| E32 | Path containment fix with 22 tests | 15 | PHASE_2_COMPLETION.md §19; services/api/tests/test_path_containment.py | 2026-10-30 | Documented in project record (not independently re-run for this deck) |
| E33 | Future modules: data, model, dependency statements | 21–25 | REQUIREMENTS_MATRIX.md M02–M12 rows; ROADMAP.md | 2026-10-30 | Documented in project record (not independently re-run for this deck); all labelled future |
| E34 | Roadmap phases and gates | 21, 26 | docs/ROADMAP.md; docs/DEVELOPMENT_PRIORITIES.md | 2026-10-30 | Documented in project record (not independently re-run for this deck) |
| E35 | API connects as superuser locally (SEC-06) | 15 notes | REQUIREMENTS_MATRIX.md SEC-06 | 2026-10-30 | Documented in project record (not independently re-run for this deck) |

## Screenshots used (all authentic application captures)

| Deck asset | Original project file | Captured (file mtime) | Content | Used on |
|---|---|---|---|---|
| assets/screenshots/app-2d-national-map-2026-10-31.png | .tmp-maplibre-national.png | 2026-10-31 05:11 UTC | Current source on dev server; national map, three layers | Slides 6, 9 (crop), 10 (crop), 17, 18 (crop) |
| assets/screenshots/app-district-drawer-bandarban-2026-10-31.png | .tmp-page-screenshot.png | 2026-10-31 04:52 UTC | District list + Bandarban drawer | Slide 8 (crop) |
| assets/screenshots/app-3d-bandarban-terrain-2026-10-31.png | .tmp-cesium-terrain.png | 2026-10-31 04:52 UTC | Cesium Bandarban terrain | Slide 12 |
| assets/screenshots/app-3d-bandarban-oblique-2026-10-31.png | .tmp-cesium-regression.png | 2026-10-31 05:13 UTC | Cesium Bandarban oblique view (regression check) | Slide 19 |
| assets/screenshots/app-3d-bandarban-production-image-2026-10-30.png | docs/screenshots/terrain-bandarban-production-real.png | 2026-10-30 22:44 UTC | Production image b071af4c, Playwright run | Slide 12 |

Rendered figures (not screenshots, labelled as such on slides): `title_map.png`, `admin_hierarchy.png`, `coverage_locator.png`, `terrain_cells.png`, all drawn from the COD-AB v03 source GeoJSON by `source/render_maps.py`. The terrain-cell grid uses the 27 cell IDs listed in NATIONAL_TERRAIN_RESEARCH.md. Slide 11's layer stack is a schematic.

## Documentation discrepancies found

| Documentation says | Code / later evidence says | How the deck handles it |
|---|---|---|
| ARCHITECTURE.md says CesiumJS 'remains unloaded until Milestone 2D' and 'deck.gl overlays are Milestone 2C' | CesiumJS is implemented (GEO-12, package.json cesium 1.146.0). deck.gl is not installed; deferred by ADR-023 (LAYER_SYSTEM.md). ARCHITECTURE.md text is stale. | Deck follows the code and requirements matrix. |
| ARCHITECTURE.md: MinIO stores private copies of overlay sources | REQUIREMENTS_MATRIX.md PLAT-12: 'no application code uses it; readiness check only'. | Deck marks MinIO as provisioned, not used by application features. |
| Running production image banner reads 'Phase 1 prototype' | Source banner reads 'Phase 2 — Engineering Validated' (PHASE_2_COMPLETION.md §19); image b071af4c predates fix. | Deck states production image predates latest source fixes. |
| docs/screenshots/national-overview.png and dataset-provenance.png (18 Oct) | Show the Phase 1 synthetic DEMO grid (2 divisions / 4 districts / 8 upazilas), not current COD-AB data. | Not used in the deck; archived copy kept in assets/screenshots/archive-phase1-overview-2026-10-18.png for reference only. |
| PLAT-09 limitation cites 19 passed / 5 skipped (19 Oct) | Milestone 2E production run: 24 passed / 8 skipped (30 Oct). | Deck uses the later 2E figures. |
| Terrain cell counts: 38 vs 27 vs 25 | 38 = latest-edition cells intersecting the buffered rectangle; 27 = cells with Bangladesh land (PostGIS); 25 = land cells not yet acquired. | Not a contradiction; deck uses 27 / 25 and explains. |
| Cesium 'ion' logo visible in terrain screenshots | Project does not use Cesium ion (NATIONAL_TERRAIN_RESEARCH.md); the logo is the CesiumJS default credit. | Explained in slide 12 notes. |

## Documents reviewed

README.md · docs/REQUIREMENTS_MATRIX.md · DEMO_FEATURE_STATUS.md · DEMO_DATA_SOURCES.md · DEMO_ARCHITECTURE.md · ARCHITECTURE.md · ROADMAP.md · DEVELOPMENT_PRIORITIES.md · PHASE_2_COMPLETION.md · NATIONAL_TERRAIN_RESEARCH.md · SPATIAL_DATASETS.md · RIVER_NETWORK.md · LAYER_SYSTEM.md · apps/web/package.json · apps/web/src/features/map/{AdminSearch,LayerPanel,TerrainNotice,ViewModeSwitch}.tsx · services/api/pyproject.toml · services/api/app/api/v1/*.py · services/api/tests (file list) · apps/web/e2e (spec list) · scripts/demo_web_dev.sh · .demo-web-dev.log · data-root .volume-identity.json, COD-AB SHA256SUMS, terrain release directories.