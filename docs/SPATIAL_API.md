# Spatial API (Milestone 2B–2C)

Base path `/api/v1`. Existing envelopes, pagination (`limit` ≤ 500), and error codes apply.
Audience is the process setting `SPATIAL_AUDIENCE`, not a request header. When
`INTERNAL_ACCESS_TOKEN` is set on an internal process, protected routes also require
`Authorization: Bearer <token>` (verified server-side).

## Layers

| Endpoint | Returns |
| --- | --- |
| `GET /spatial/layers` | All registered layers. Restricted layers are listed `availability=restricted` and never include a publication. Unpublished-for-this-audience layers are `planned` or `unpublished` — existence of an internal publication is not leaked to public. |
| `GET /spatial/layers/{slug}` | One layer descriptor |
| `GET /spatial/layers/{slug}/metadata` | Provenance: source, licence, checksum, CRS, `government_certified` (false unless that milestone was granted) |
| `GET /spatial/layers/{slug}/legend` | Legend items plus classification notice (WorldCover: 2021, cropland is not rice) |
| `GET /spatial/layers/{slug}/coverage` | Optional bbox, CRS, clip boundary version |
| `GET /spatial/layers/{slug}/provenance` | Attribution, licence, checksum, processing history, redistribution flags |
| `GET /spatial/terrain` | Terrain descriptor. Unavailable until a licensed DEM is published (Milestone 2D) |

When vector tiles are served, `publication.tile_template` is
`/spatial/tiles/{slug}/{version}/{z}/{x}/{y}`. Raster publications use
`/spatial/raster/{slug}/{version}/{z}/{x}/{y}.png`.

## Administrative search and geometry

Existing `/boundary-versions` and `/admin-units*` remain the canonical geography API. 2B adds
fields and one geometry route; it does not duplicate list/detail/children.

| Endpoint | Notes |
| --- | --- |
| `GET /spatial/admin/search?q=&limit=&boundary_version=` | Ranked hits on English name, historical alias, source codes, parent name/code. `matched_on` is `name_en` \| `alias` \| `code` \| `parent`. Bangla names are returned only when the source supplied them. Limit capped at 50. |
| `GET /admin-units` | Now also accepts `q`. Each unit includes `name_bn_available`, `entity_id`, `bbox` `[west,south,east,north]`, `centroid` `[lng,lat]`, `codes`, `aliases`. |
| `GET /admin-units/{code}/geometry?simplify=` | One FeatureCollection. Same audience gate as list. |

`GET /admin-units/geojson` still requires `level`, `parent_code`, or a single unit code so a
client cannot pull the national ADM3 set in one call.

## Vector tiles

`GET /spatial/tiles/{layer_id}/{version}/{z}/{x}/{y}`

- `z` 0–14; `x`/`y` must fall in the Web Mercator range for that zoom (`400` if not).
- Implemented vector layers: `admin-boundaries` (layer name `admin`) and `rivers` (layer name
  `rivers`). Other slugs, including restricted ones, return `404 not_found` with the same wording
  as an unpublished version. HydroRIVERS is not published for `public` deployments.
- `admin-boundaries` accepts an optional `level=division|district|upazila` and then returns only that
  level at every zoom. Without it the response is unchanged.
- Body: `application/vnd.mapbox-vector-tile`, layer name `admin`.
- Properties: `code`, `name_en`, `name_bn`, `level`, `parent_code`, `boundary_version`,
  `is_demo`, `entity_id`.
- Empty ocean tiles are `200` with an empty or absent layer, not `404`.
- Version is the publication version (today the boundary-version code).

## Raster tiles

`GET /spatial/raster/{layer_id}/{version}/{z}/{x}/{y}.png`

- `z` 0–16. Nearest-neighbour categorical PNG. Nodata is transparent.
- Only published raster layers for this audience (today: `land-cover` when internally approved).
- Empty coverage is `200` with a transparent PNG.
- Raw MinIO/COG paths are not exposed.

## Cache isolation

| Audience / result | `Cache-Control` |
| --- | --- |
| Internal any response | `private, no-store` |
| Public success (non-immutable) | `private, max-age=60` |
| Public immutable versioned tile (if ever published) | `public, max-age=31536000, immutable` |
| Any error | `private, no-store` |

Every spatial response includes `X-Spatial-Audience`. Tile responses also send `X-Tile-Layer`
and `X-Tile-Version`.

## Browser access

The Next.js app exposes `GET /api/v1/*` as a no-store proxy to `API_INTERNAL_URL`. It forwards
an incoming `Authorization` header or, on the server only, attaches `INTERNAL_ACCESS_TOKEN`.
That makes the Next.js process a trusted hop — not an identity provider.
`NEXT_PUBLIC_*` is never consulted. See [GEOSPATIAL_ARCHITECTURE.md](GEOSPATIAL_ARCHITECTURE.md)
and [SECURITY.md](SECURITY.md).
