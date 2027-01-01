# Map layer system

Layers are registered in `spatial_layers` (see `app/geo/registry.py`) and shown only when a
`layer_publications` row is visible to `SPATIAL_AUDIENCE`.

## Controls (MapLibre, no remount)

The map workspace `LayerPanel` provides, per primary layer:

- visibility checkbox (disabled when unpublished / restricted / planned)
- opacity slider
- description, source, version, attribution
- availability and temporal coverage
- official classification legend (WorldCover)
- limitations / uncertainty notice

URL state `?layers=` stores visibility. Opacity is session state (does not reload MapLibre).
Toggling overlays adds/removes MapLibre sources; the map instance is created once.

## Colouring units by a metric

Colouring is not a layer. It fills the units of `admin-boundaries` with values from
`GET /map/metrics/{metric_id}`:

- One tile source per level (`level=` on the tile route). Colours are set as MapLibre feature
  states, so changing the metric, period or classes loads no tiles.
- Five classes by equal count or equal width. Metrics marked `diverging` use two hues around zero.
- A unit without a value is hatched and counted in the legend. It never takes the lowest colour.
- The results map of an all-district scenario uses the same parts. Stripes over the colour mark a
  change that cannot be told from zero.
- URL state: `metric`, `period`, `level`, `cls`, `pin`.

## Initial layers

| Slug | Kind | Status in internal Compose |
| --- | --- | --- |
| `admin-boundaries` | vector MVT | served (COD-AB v03, not government-certified) |
| `rivers` | vector MVT | served internally; public publication blocked |
| `land-cover` | raster PNG | served internally; 2021 reference; public not auto-approved |

Planned/restricted rows (soil, terrain, climate, crops, …) remain listed so the UI can explain
why they are unavailable. No fake crop, soil, irrigation or climate overlays are drawn.

## Temporal metadata

Each layer has `temporal_type`, `reference_date`, observation start/end, `update_frequency`,
and optional `available_timestamps`.

- WorldCover: `reference_year` 2021. **No time slider.**
- HydroRIVERS: `static`. **No time slider.**
- Time series / forecast / scenario types exist for future modules only.

## deck.gl

Not installed. MapLibre handles the current line and raster overlays. See ADR-023.
