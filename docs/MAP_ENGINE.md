# Map engine (Milestone 2B)

## Registry

`apps/web/src/features/map/engines.ts`

| Id | Status | Notes |
| --- | --- | --- |
| `maplibre` | Installed (`maplibre-gl@5.7.3`) | Default engine for `/` and `/map` |
| `placeholder` | Still available | Used in tests and as a fallback |
| `cesium` | Installed (`cesium@1.146.0`, Apache-2.0) | 3D; ellipsoid unless a DEM tileset is published |

`MapViewport` lazy-loads the adapter on the client only. MapLibre CSS and WebGL never run during
SSR. Geometry is not embedded in server-rendered HTML.

## MapLibre adapter

`engines/MapLibreEngine.tsx` creates one `maplibregl.Map` per mount, adds a vector source from
`publication.tile_template`, and removes the map on unmount. Hover and selection are filter-based
(`promoteId: code`). `fitBounds` and `resetSignal` are the only camera commands from React;
pan/zoom updates flow out through `onViewStateChange`.

Style: `map-style.ts` — neutral `#e8eef4` background, no raster basemap, no OSM tile URL.

## National map UI

`NationalMap` (client) composes:

- Accessible combobox search (`AdminSearch`)
- Keyboard-selectable district list (`AdminPicker`) — map interaction is not required
- MapLibre viewport
- `DistrictDrawer` with identity, codes, ADM3 children, provenance, licence, geographic metadata
- Reserved `MetricSlot` components for crop / climate / economic / policy (always unavailable)

URL: `?unit=&lng=&lat=&z=&bv=&layers=` parsed by `map-state.ts`. Browser back/forward updates
the selection. CesiumJS must reuse this state model.

## Attribution

Every map shows the layer attribution from the published dataset and an explicit
“not government-certified” note when that milestone is absent. The MapLibre attribution control
is enabled. No OSM attribution is shown because no OSM tiles are loaded.

## Accessibility

Visible `:focus-visible` outline (global). Combobox supports Arrow / Enter / Escape. Closing the
drawer restores focus to the previously focused control. Mobile uses the same list and search;
the primary nav menu remains the route to the workspace.
