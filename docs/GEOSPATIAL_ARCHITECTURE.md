# Geospatial architecture (Milestone 2B–2C)

The geographical twin is a **publication-gated** PostGIS store plus a versioned HTTP API.
MapLibre is the 2D engine. CesiumJS 1.146.0 is the 3D engine (ellipsoid fallback until a licensed DEM is published).

```mermaid
flowchart LR
  Browser -->|same-origin /api/v1| Web[Next.js proxy<br/>no-store]
  Web -->|API_INTERNAL_URL| API[FastAPI]
  API -->|audience gate| Pub[layer_publications]
  Pub --> BV[boundary_versions]
  BV --> Units[admin_units + admin_unit_simplified]
  API -->|ST_AsMVT| Tiles[MVT admin + rivers]
  API -->|PNG| Raster[WorldCover tiles]
  Browser -->|MapLibre| Tiles
  Browser -->|MapLibre| Raster
```

## Audience and trusted boundary

`SPATIAL_AUDIENCE` is a **process-wide** setting (`internal` or `public`). Compose defaults to
`internal` and binds every published port to `127.0.0.1`. The application default (unset) is
`public`. When `INTERNAL_ACCESS_TOKEN` is set, FastAPI verifies `Authorization: Bearer` on
geography, tiles and catalog routes. A frontend environment variable is never a control.

**Security blocker for any shared network:** an internal process on a reachable interface, or a
Next.js `/api/v1` hop that injects the server token, exposes approved_internal COD-AB geometry
to whoever can hit that port. Do not deploy this stack beyond localhost until federated
identity (SEC-07) exists. See [SECURITY.md](SECURITY.md).

Public requests receive the standard `{error:{code:"not_found",...}}` envelope. Error responses
carry `Cache-Control: private, no-store` and `X-Spatial-Audience`. Internal successes also use
`private, no-store`. Do not rely on `Vary`.

## Geometry path

1. Steward imports a boundary release (`bdtwin import-boundaries`).
2. Governance milestones: `license_reviewed`, `technically_validated`, `approved_internal`
   (and `approved_public` only if the steward grants it). `government_certified` is never inferred.
3. `bdtwin` publish writes `layer_publications` for `admin-boundaries`.
4. Simplified Web Mercator copies live in `admin_unit_simplified` (1200 / 300 / 75 / 0 m).
5. Tiles are rendered with `ST_AsMVT` from those copies. Source polygons are not rewritten.

ADM0 (national outline, code `BGD`) is a **tile-only** union of divisions. It is not an official
`admin_units` row.

## Zoom bands

| Zoom | Tolerance | Features |
| --- | --- | --- |
| 0–4 | 1200 m | National outline |
| 5–6 | 1200 m | Divisions + national outline |
| 7–8 | 300 m | Divisions + districts |
| 9–10 | 75 m | Districts + ADM3 |
| 11–14 | 0 m | ADM3 only |

The browser never downloads all 507 ADM3 polygons at startup.

## Map state (shared with future CesiumJS)

`MapViewState` (center, zoom, bearing, pitch), `MapSelection`, and `MapUrlState`
(`unit`, `lng`, `lat`, `z`, `bv`, `layers`) are engine-agnostic. Milestone 2D must reuse them.
Do not put MapLibre types in that contract.

## Basemap

No licensed MapLibre-compatible basemap is configured. Administrative boundaries render on a
neutral background. Public OpenStreetMap standard tile servers are not referenced.
