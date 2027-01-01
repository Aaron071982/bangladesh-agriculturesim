# API reference (v1)

Base path: `/api/v1`. Interactive docs: `/api/docs`. OpenAPI: `/api/v1/openapi.json`. Both are
disabled when `APP_ENV=production`; the committed contract is
`apps/web/src/lib/api/generated/openapi.json` (regenerate with `make openapi`; frontend types in
`schema.ts` next to it are generated from it). Apart from creating and running scenarios (`POST`),
the API is read-only (`GET`).

## Envelopes

Success:

```json
{ "data": { }, "meta": { "request_id": "…", "api_version": "v1", "generated_at": "2026-10-18T21:45:34Z" } }
```

Paginated lists add `"total"`, `"limit"` (1–500, default 100) and `"offset"` to `meta`.

Error (every 4xx/5xx, including validation errors, unknown routes and unhandled exceptions):

```json
{ "error": { "code": "validation_error", "message": "Request parameters are invalid.",
             "details": [{ "field": "query.level", "message": "Input should be 'division', 'district' or 'upazila'", "type": "enum" }],
             "request_id": "…" } }
```

| HTTP | `code` | When |
| --- | --- | --- |
| 400 | `invalid_request` | Semantically invalid combination, e.g. `level=upazila&parent_code=<division>` |
| 404 | `not_found` | Unknown route, unit, dataset, source or boundary version; no default boundary version loaded |
| 405 | `method_not_allowed` | Method not offered by the route |
| 409 | `conflict` | A second all-district run while one is queued or running |
| 422 | `validation_error` | Parameter type/enum/pattern/range violation |
| 500 | `internal_error` | Unhandled error (details are logged, never returned) |
| 503 | — | `/health/ready` only: returns the normal envelope with `status: "not_ready"` |

Every response carries `X-Request-ID` (client-supplied value is echoed if it matches
`[A-Za-z0-9-_.]{1,64}`, otherwise a new id is generated).

## Health

| Endpoint | Description |
| --- | --- |
| `GET /health/live` | Process liveness; never touches dependencies. |
| `GET /health/ready` | Checks `database` (PostGIS version), `migrations` (DB at Alembic head), `redis`, `object_storage`. Unconfigured optional dependencies report `not_configured`. Returns 503 if any check is `error`. `detail` (versions, exception text) is returned only when `APP_ENV` is `development` or `test`; otherwise failures read `unavailable` and successes have `detail: null`. |

## Administrative geography

Served only when a boundary version is published for this deployment's `SPATIAL_AUDIENCE`.
All accept `boundary_version=<code>`; default is the active published version.

| Endpoint | Parameters | Returns |
| --- | --- | --- |
| `GET /boundary-versions` | — | Published boundary releases with dataset slug and demo flag |
| `GET /admin-units` | `level`, `parent_code`, `q` (name/alias/code), `limit`, `offset` | Page of units |
| `GET /admin-units/summary` | — | Unit counts per level for the version |
| `GET /admin-units/{code}` | — | One unit with parent, children count, bbox, centroid, codes, aliases |
| `GET /admin-units/{code}/children` | `limit`, `offset` | Page of direct children |
| `GET /admin-units/{code}/geometry` | `simplify` (degrees, 0–0.1) | One-unit FeatureCollection |
| `GET /admin-units/geojson` | `level` and/or `parent_code` (one required), `simplify` (degrees, 0–0.1, default 0.001) | RFC 7946 FeatureCollection; `meta` member carries `boundary_version`, `dataset_slug`, `is_demo`, `simplify_tolerance_deg` |

Unit fields: `code`, `name_en`, `name_bn`, `name_bn_available`, `level`,
`parent{code,name_en,level}`, `boundary_version`, `has_geometry`, `children_count`, `is_demo`,
`entity_id`, `bbox`, `centroid`, `codes`, `aliases`.

Spatial layers, search and vector tiles are documented in [SPATIAL_API.md](SPATIAL_API.md).

## Unit profiles and map metrics

| Endpoint | Parameters | Returns |
| --- | --- | --- |
| `GET /admin-units/{code}/profile` | `boundary_version` | Every sourced fact held for a district or upazila, by section, with the datasets cited |
| `GET /map/metrics` | `boundary_version` | Metrics the map can show, with unit, levels, source and the periods that hold data |
| `GET /map/metrics/{metric_id}` | `level`, `period`, `boundary_version` | One value, or the reason there is none, for every unit of a level |

- A missing value is `null` with a `null_reason`. It is never `0`.
- A metric held by district only answers `level=upazila` with `null` and that reason for every upazila.
- An upazila profile repeats district figures only as the district's, never as its own.
- Responses carry a weak `ETag` computed over `data` and `Cache-Control: private, no-cache`. Send it
  back in `If-None-Match` to get `304` with no body.

## Scenarios over all districts

| Endpoint | Parameters | Returns |
| --- | --- | --- |
| `POST /scenarios` | body `scope`: `single` (default) or `all_districts` | The scenario and, if asked for, its run |
| `GET /scenarios/runs/{run_id}` | — | For an all-district run also `districts_total`, `districts_done` (failures included), `districts_failed` and `national_null_reason` |
| `GET /scenarios/runs/{run_id}/districts` | — | Results per district. `400` for any other kind of run |

- `delta_pct` is `null` with `delta_pct_null_reason = "baseline_zero"` when the baseline is zero.
- `spans_zero` is true when the 95% interval of the scenario includes the baseline, and `null` when
  the result has no interval.
- If any district fails there is no national total, and `national_null_reason` says so.

## Dataset catalog

| Endpoint | Parameters | Returns |
| --- | --- | --- |
| `GET /sources` | `limit`, `offset` | Page of publishers/sources |
| `GET /sources/{slug}` | — | One source |
| `GET /datasets` | `ingestion_status`, `data_nature`, `license_status`, `source`, `include_demo` (default true), `limit`, `offset` | Page of dataset summaries |
| `GET /datasets/{slug}` | — | Full record: source, licence, geographic and temporal coverage, ingestion state, variables with units, 10 most recent ingestion runs |
