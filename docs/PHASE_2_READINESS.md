# Phase 2 readiness: Geographical Digital Twin

Status: **assessment only. Phase 2 has not started and requires approval.** Written at the end of
Phase 1.5 (18 Oct 2026). Phase 2 delivers module M01 (requirements GEO-03 … GEO-14 in
[REQUIREMENTS_MATRIX.md](REQUIREMENTS_MATRIX.md)) and completes the blueprint's Phase 1 exit gate:
"64-district interactive map and provenance".

**Bottom line:** the platform side is ready. The data side is not: no boundary release or basemap
has a verified licence, so real geography cannot be imported. Phase 2 engineering can begin on
the synthetic DEMO grid behind the same interfaces, but the exit gate cannot be met until
DATA_CATALOG gaps #1 and #10 are closed by a data steward.

## 1. Existing geographical infrastructure

| Layer | What exists | Location |
| --- | --- | --- |
| Database | PostGIS 3.5 on PostgreSQL 16; `admin_units.geom` is `MULTIPOLYGON` SRID 4326 with a GiST index; `datasets.coverage_geom` likewise | `alembic/versions/20261018_d330fe2fa5d9_initial_schema.py` |
| Boundary model | Immutable `boundary_versions` (one default, enforced by partial unique index) linked to a provenance `datasets` row; `admin_units` hierarchy division → district → upazila enforced by trigger; codes unique per version; `name_bn` column; demo flag constrained to demo versions | ADR-005, ADR-006 |
| Importer | `bdtwin import-boundaries <manifest>`: manifest validation (`extra="forbid"`), CRS must be EPSG:4326, polygon-only, parent resolution, duplicate detection, `ST_MakeValid` repair with counts, SHA-256 of inputs, single transaction, licence gate for default versions | `services/api/app/etl/`, `data/manifests/boundaries.template.json` |
| API | `GET /boundary-versions`, `/admin-units` (filter by level, parent, name), `/admin-units/{code}`, `/children`, `/summary`, `/admin-units/geojson` (RFC 7946, `ST_SimplifyPreserveTopology` at request time, `simplify` 0–0.1°, 6-decimal coordinates, `meta` member with boundary version and demo flag) | `services/api/app/api/v1/admin_units.py` |
| Frontend | Engine-agnostic `MapViewport` with an engine registry and a labelled `PlaceholderEngine`; typed `MapViewState`, `MapLayerDescriptor`, `MapEngineProps`; geography list and drill-down page | `apps/web/src/features/map/`, ADR-011 |
| Contract | Generated TypeScript types for all geography schemas, drift-checked in CI | `apps/web/src/lib/api/generated/` |
| Test data | Synthetic DEMO grid: 2 divisions, 4 districts, 8 upazilas of rectangles, `is_demo` everywhere | `services/api/app/etl/fixtures/demo/` |

Gaps in the current infrastructure: no vector tiles, no precomputed generalised geometries, no
point-in-polygon or bbox endpoint, no unit centroids or bounds, no HTTP caching headers.

## 2. Boundary import requirements

Before any real import, a data steward must provide:

1. **The release:** the exact URL, publisher, release date or version, and access date for each of
   the division, district and upazila levels.
2. **The licence:** the full text, attribution wording, whether derived works and government use are
   permitted, and the name and date of the person verifying it (`license_verified_by` and
   `license_verified_at` are mandatory for `verified`).
3. **The code scheme:** which attribute holds each unit's code, how parent codes are expressed,
   whether codes are stable across releases.
4. **Names:** the English name attribute; a Bengali name attribute if the release has one,
   otherwise `name_bn` stays NULL. Names are never transliterated or invented.
5. **Geometry:** reprojected to EPSG:4326 (e.g. `ogr2ogr -t_srs EPSG:4326`), polygon or
   multipolygon only. Record the source CRS in the manifest notes.

Importer enhancements proposed for Phase 2:

- **Declared expected counts per level.** The import fails if they differ, e.g. if the release
  claims 64 districts but the file holds 63. The steward supplies the numbers from the release
  documentation. They are never hard-coded.
- **Topology report:** gaps and overlaps between siblings (above a tolerance) and children not
  covered by their parent. Report these, don't silently fix them.
- **Precomputed generalised geometries** per zoom band (see §9), written in the same transaction.
- **Attribution text** stored on the dataset row and rendered on the map.
- **A crosswalk table** for units that split, merge or are renamed between releases (PROV-08),
  needed once a second release exists.

## 3. Missing verified datasets

| Need | DATA_CATALOG gap | Blocks |
| --- | --- | --- |
| Division / district / upazila boundaries with verified licence | #1 | GEO-03, GEO-05 exit gate |
| Official Bengali unit names | #2 | A11Y-04, `name_bn` |
| Basemap tiles whose terms permit government use | #10 | GEO-09; a map without a basemap is possible but weak |
| Boundary crosswalks between releases | #11 | GEO-14, PROV-08 |
| Elevation / terrain (only if 3D is pursued) | #12 | GEO-12 |
| Any thematic overlay (crop, hazard, water) | #3, #5–#7 | GEO-11 beyond boundaries |

No candidate has been verified. Candidates in DATA_CATALOG are leads, not facts.

## 4. Licensing requirements

| Item | What must be checked |
| --- | --- |
| Boundary release | Redistribution, derived works, government/commercial use, attribution wording, whether the licence allows serving as tiles |
| Basemap data | If OpenStreetMap-derived: ODbL attribution on every map view and share-alike obligations for derived *databases* (tiles themselves are produced works). If a commercial provider: government use, caching, self-hosting, request quotas, data residency |
| Basemap style, fonts, icons | Each has its own licence (glyph fonts and sprite sets are frequently overlooked) |
| Terrain / imagery for 3D | Cesium ion and other hosted terrain/imagery services have their own terms and require tokens; self-hosted terrain needs its own licence check |
| Software | MapLibre GL JS (BSD-3-Clause), deck.gl (MIT), CesiumJS (Apache-2.0); confirm at install time. All are compatible with government deployment. Avoid the Mapbox GL JS v2+ licence, which is not open source |
| MinIO | AGPLv3 (ADR-007); relevant if tiles or rasters are served from it in deployment |

Licence findings go into the dataset record (`license_*` fields) and DATA_CATALOG. The importer
already refuses to make an unverified non-demo release the default.

## 5. Proposed MapLibre integration (primary 2D engine)

- `npm i maplibre-gl` at an exact version. Create `features/map/engines/MapLibreEngine.tsx`
  (`"use client"`) implementing `MapEngineProps`, then register it with `available: true` and a
  dynamic `import()`. The existing host and placeholder remain the fallback (no WebGL, load
  failure, or no basemap configured).
- **Sources:** district/division boundaries from `/admin-units/geojson` initially (small at
  district level). Upazila and overlays move to vector tiles (§9). The basemap style URL comes from
  configuration, never hard-coded, so the licence decision stays separate from the code.
- **Interaction:** hover highlight via `feature-state`; click selects a unit, updates the URL
  (`?unit=<code>`) and opens the district drawer (GEO-06), which fetches `/admin-units/{code}`.
  Keyboard and screen-reader users get the existing list view as an equivalent path (A11Y-03).
- **Labels and provenance:** an attribution control showing the boundary dataset citation and
  basemap attribution; a "DEMO · synthetic" badge whenever `meta.is_demo` is true.
- **Legend and controls:** legend and layer toggles driven by `MapLayerDescriptor`. A time slider
  is wired to boundary version and data period once time-indexed layers exist (GEO-07).
- **CSP:** MapLibre needs `worker-src blob:` and `img-src` for tile hosts. Add these when the CSP
  is introduced (SECURITY.md open finding 2).

## 6. Proposed CesiumJS integration (optional 3D)

Optional per the master prompt. **Recommend deferring until after the 2D exit gate**, and only if
stakeholders want 3D terrain views.

- Separate engine `CesiumEngine.tsx`, loaded with dynamic `import()` only on an explicit 3D toggle.
  This keeps several megabytes of JavaScript and workers out of the default bundle.
- Copy `Workers`, `Assets`, `Widgets`, `ThirdParty` to `public/cesium` at build time; set
  `window.CESIUM_BASE_URL` before import.
- **No default Cesium ion token** in code or `.env.example`. Start with the WGS84 ellipsoid and the
  same boundary GeoJSON/tiles, and add terrain only after a licence is chosen (§4). Bangladesh is
  largely low-lying deltaic terrain, so 3D adds limited analytical value outside hill districts and
  for flood visualisation. That is a product decision for stakeholders.
- Share `MapViewState` (centre, zoom↔height conversion, selected unit) so switching engines keeps
  context.

## 7. Proposed deck.gl integration (data-heavy overlays)

- Use for overlays where MapLibre styling is insufficient: dense points (markets, warehouses),
  hexbin/grid aggregations, raster-like heatmaps, animated time series.
- Integrate through `@deck.gl/mapbox`'s `MapboxOverlay` in **interleaved** mode inside the
  MapLibre engine. That gives one WebGL context, with deck.gl layers interleaved with basemap
  labels. It is not a separate engine.
- Each overlay is a `MapLayerDescriptor` with `dataNature` (observed/estimated/forecast/scenario)
  and a provenance reference, so the legend and badges stay consistent across engines.
- Not needed for boundaries alone; introduce with the first thematic overlay.

## 8. Spatial API requirements

All endpoints remain `GET`, versioned under `/api/v1`, boundary-version aware, use the existing
envelopes (except binary tiles), and validate every parameter.

| Endpoint (proposed) | Purpose | Validation |
| --- | --- | --- |
| `GET /tiles/admin/{z}/{x}/{y}.mvt?boundary_version=` | Vector tiles of admin units with `code`, `level`, `name_en`, `name_bn`, `is_demo` | `0 ≤ z ≤ 14`, x/y within range for z; 204 for empty tiles |
| `GET /admin-units/{code}/geometry?simplify=` | One unit's geometry for drawer mini-maps and fly-to | as existing |
| `GET /admin-units/{code}` (extend) | Add `bbox` and `centroid` (point-on-surface) for fly-to and labels | — |
| `GET /admin-units/at?lon=&lat=&level=` | Point-in-polygon lookup (e.g. "which district is this?") | lon/lat ranges; point must fall in the version's coverage |
| `GET /admin-units/geojson?bbox=` (extend) | Limit features to a viewport | bbox ordering and maximum area |
| `GET /boundary-versions/{code}/attribution` (or field) | Attribution text for the map control | — |

Responses for a given boundary version are immutable, so they get
`Cache-Control: public, max-age=31536000, immutable` keyed by version, plus `ETag`. Default-version
URLs (no explicit `boundary_version`) get a short max-age because the default can change.

## 9. Tile-serving strategy

Principle: no new services unless measurements require them (ADR-001).

| Data | Strategy | Rationale |
| --- | --- | --- |
| Divisions, districts | GeoJSON from the API, served from precomputed generalised geometries | Small enough; simplest; already implemented |
| Upazilas and thematic polygons | MVT generated in PostGIS (`ST_AsMVTGeom` + `ST_AsMVT`) by a FastAPI endpoint, with HTTP caching | No extra service; tiles stay in sync with the database and boundary versions |
| Basemap | Self-hosted **PMTiles** extract for Bangladesh in object storage, served by HTTP range requests via the `pmtiles` protocol in MapLibre | No tile server; no third-party quota or residency issue; subject to §4 licence |
| Rasters (Phase 5) | Cloud-Optimised GeoTIFF in MinIO with a dynamic tiler (e.g. TiTiler) **only when rasters arrive** | Deferred |

Generalisation: precompute simplified geometries per level and zoom band (e.g. three tolerances)
at import time, in a child table keyed by `(admin_unit_id, tolerance)`. This removes per-request
`ST_SimplifyPreserveTopology` cost and keeps shared borders consistent. Topology-preserving
simplification of a *coverage* (PostGIS `ST_CoverageSimplify`, available in 3.4+) avoids slivers
between neighbours; verify on the real release.

Escalation path if MVT generation proves too slow: pre-generate tiles per boundary version to
PMTiles (tippecanoe) at import time and serve them from object storage. Only consider a dedicated
tile server (Martin / pg_tileserv) after that.

## 10. Performance considerations

Budgets below are **targets to measure in Phase 2, not claims**:

| Metric | Target |
| --- | --- |
| District layer payload (GeoJSON, gzip) | < 300 KB |
| Time to first interactive district map (mid-range laptop, warm API) | < 2 s |
| MVT tile generation p95 (uncached) | < 150 ms |
| Map JS added to the initial route | 0 KB (engine loaded lazily); MapLibre chunk loaded only on map routes |
| Mobile (Pixel-class) memory | No crash when panning across all districts |

Techniques: precomputed generalisation; coordinate precision 5–6 decimals; immutable caching per
boundary version; `feature-state` instead of re-styling; lazy engine imports; Cesium only on
demand; test on a throttled CPU profile. On this machine, disk space (≥ 10 GiB free, STORAGE.md)
is itself a performance prerequisite.

## 11. Testing strategy

| Level | What | Tooling |
| --- | --- | --- |
| Importer (unit) | Manifest validation, expected counts, topology report, generalisation output, attribution storage | pytest with small synthetic fixtures *in the same schema as the real release* |
| Importer (integration) | Real release imported into the test DB: counts match declared counts, all geometries `ST_IsValid`, every child within its parent (tolerance), no sibling overlaps above tolerance | pytest, marked `integration`; run by the data steward and in CI once the licence permits committing or fetching the release |
| API | MVT endpoints decode correctly and contain the expected properties; z/x/y validation; cache headers; point-in-polygon on known interior points; bbox validation | pytest + a vector-tile decoder |
| Contract | New endpoints present in the generated OpenAPI types; Zod assertions | existing drift check |
| Frontend unit | Engine adapter logic with a mocked `maplibre-gl` (jsdom has no WebGL): layer wiring, selection → URL → drawer, fallback to placeholder on load error | Vitest |
| E2E | Map renders in headless Chromium (software WebGL); **every district selectable** via both map click (at point-on-surface) and the list view (blueprint acceptance test); drawer content; demo badge; attribution visible; desktop + mobile | Playwright against the production build |
| Visual | Screenshot comparison of the national view with tolerance, updated deliberately | Playwright `toHaveScreenshot` |
| Accessibility | axe scan of map pages; keyboard path to every unit through the list view | `@axe-core/playwright` |
| Performance | Payload size assertions in API tests; optional Lighthouse budget in CI | pytest / Lighthouse CI |

## 12. Dependencies and blockers

| # | Item | Type | Owner | Blocks |
| --- | --- | --- | --- | --- |
| 1 | Verified boundary release and licence (DATA_CATALOG #1) | **Blocker** | Data steward | GEO-03, exit gate |
| 2 | Basemap choice with government-compatible terms (#10) | **Blocker** for basemap | Data steward / legal | GEO-09 |
| 3 | Official Bengali names (#2) | Dependency | Data steward | A11Y-04 |
| 4 | Pilot crop and districts (#4) | Dependency (affects which districts need detail first) | Product owner | CROP-02 |
| 5 | Decision on 3D (CesiumJS) and terrain licence | Decision | Product owner | GEO-12 |
| 6 | Initial Git commit and remote, so CI actually runs | **Blocker** for CI evidence | Repository owner (approval required) | PLAT-08 |
| 7 | ≥ 10 GiB free disk on the development machine | Environment | Machine owner (STORAGE.md) | Reliable builds |
| 8 | Least-privilege DB roles (SEC-06) | Required before any shared deployment, not before local Phase 2 work | Engineering | Deployment |

What can proceed before blockers 1–2 clear, if Phase 2 is approved:

- MapLibre engine, drawer, legend and layer controls running against the DEMO grid.
- Spatial API endpoints, generalisation, caching, and their tests.
- Importer enhancements.

All of these work unchanged with a real release later. None of them requires inventing
geography.
