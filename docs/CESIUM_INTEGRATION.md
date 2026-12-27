# CesiumJS integration (Milestone 2D)

Pinned package: **cesium 1.146.0** (Apache-2.0, verified from the npm package metadata on
19 Oct 2026). Compatible with government use. No Cesium ion dependency.

## Loading

`MapViewport` dynamic-imports `CesiumEngine` only when `mode=3d`. MapLibre unmounts first, so
both full-resolution WebGL engines are not kept alive together.

Before `import("cesium")` the engine sets `window.CESIUM_BASE_URL = "/cesium/"`. A build/dev
script copies `node_modules/cesium/Build/Cesium` to `apps/web/public/cesium/` (gitignored).

CSP allows `'wasm-unsafe-eval'` and `worker-src 'self' blob:` for Cesium workers. `connect-src`
remains `'self'` (tiles go through the Next.js `/api/v1` hop).

## Viewer defaults

Disabled: geocoder, home, scene-mode, base-layer picker, navigation help, animation, timeline,
fullscreen, VR, infoBox, selectionIndicator. `baseLayer: false` (no ion/Bing imagery).
`Ion.defaultAccessToken` is set to an empty string. Globe colour matches the MapLibre neutral
background (`#e8eef4`).

Unmount calls `viewer.destroy()`. A `ResizeObserver` calls `viewer.resize()`. Constructor
failures surface as a labelled WebGL error, not a blank canvas.

## Shared state

URL: `unit`, `lng`, `lat`, `z`, `bearing`, `pitch`, `mode`, `bv`, `layers`. Cesium camera height
is derived from zoom with the approximate formulae in `camera.ts`. Those conversions are **not
exact**.

## Terrain

`GET /api/v1/spatial/terrain/status` tells the renderer which surface to use:

| `surface` | Meaning |
| --- | --- |
| `ellipsoid` | WGS84 ellipsoid. Licensed DEM not published. |
| `preview` | Reduced-resolution tileset, visualisation only. |
| `dem` | Published GLO-30-derived tileset (still a DSM). |

If a tileset URL fails, or `layer.json` / a child `.terrain` tile is not received, the engine
**reverts to the ellipsoid and reports the error**. It does not substitute a look-alike
surface. `data-terrain-state` is `loading` | `real` | `ellipsoid` | `error`.

Heightmap-1.0 has no vertex normals. Cesium 1.146.0 (`GlobeFS.glsl`) turns on slope lighting
only when `enableLighting` and `hasVertexNormals` are both set, and
`CesiumTerrainProvider` requests `octvertexnormals` only if the layer already advertises that
extension. `globe.enableLighting` stays off. Relief is shown with the built-in `ElevationRamp`
material (`materialInput.height`, −100 m to 1,100 m), and only while the real provider is
active. That colour is display-only. It is not land cover and not a hazard layer.

`scene.verticalExaggeration` defaults to 1.0. The map can select 2.0, labelled "display only,
not measured terrain". The value is not written into tiles. `sampleTerrainMostDetailed` returns
the decoded posts, not the exaggerated positions.

The default Bandarban 3D camera, used when the URL pitch is below 20°, sits 0.07° south of the
verified ridge post, at 8,000 m, heading north, MapLibre pitch 48°. A URL that already has pitch
of at least 20° is kept: the engine cancels a district-rectangle flight instead of replacing
that camera. `data-camera` reports longitude, latitude, height, heading, pitch, and roll.

## Overlays in 3D

- Administrative divisions GeoJSON at start; selected unit geometry for highlight. ADM3 is not
  bulk-loaded.
- WorldCover PNG XYZ templates as `UrlTemplateImageryProvider` (Web Mercator) when visible.
- HydroRIVERS is **not** draped. The notice states that explicitly.

## Tests

Unit tests mock `cesium` (jsdom has no WebGL), including viewer destroy, WebGL constructor
failure, real-terrain tile verification, and ellipsoid fallback. Zoom↔height conversions are
**not exact**.

Playwright test `Cesium renders and decodes published Bandarban terrain tiles` runs against the
live internal API. It checks multi-level tile requests, compares the production page's
`data-terrain-samples` (three `sampleTerrainMostDetailed` calls on the active provider) with
posts decoded independently in Node (ridge, lowland, 22°N seam tile), checks the oblique camera
against the ellipsoid reload, and records a `PERF` line. The dev hook
`window.__bdtwinCesium` is still omitted from production; the test uses it only when present.
Results are in `PHASE_2_VALIDATION.md` §8 and §14.

On 30 Oct 2026 the suite ran against `bdtwin-web:prod`
(`sha256:b071af4cee58eb5101e2907f483c9716a791bc9fc78f45780d7e0b82cb4475a4`): 24 passed, 8
skipped. Observed samples were 992.00 m, −60.00 m, and 30.60 m, each within 0.01 m of the Node
decode. WebGL errors and other console errors were empty. Screenshots:
`docs/screenshots/terrain-bandarban-production-real.png` and
`terrain-bandarban-production-ellipsoid.png`.

## Coverage outline

Heightmap-1.0 has no NoData value. The generator writes 0 m (the ellipsoid) outside the source
raster, and measured heights within ±0.1 m also decode as 0 m. After real-terrain verification,
the engine reads `layer.json` `bounds` and draws a non-selectable outline of the measured
coverage (`bdtwin-terrain-coverage`). The container exposes `data-terrain-coverage="w,s,e,n"`.
Whole-world or invalid bounds draw nothing. The terrain notice says the surface outside the
outline is filler, not terrain.

## Attribution

In 3D with `surface` `dem` or `preview`, the map attribution line appends the terrain
attribution from the status API (Copernicus WorldDEM-30 notice). The boundary source is credited
once.
