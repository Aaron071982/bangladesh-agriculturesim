# Architecture Decision Records

Status values: **Accepted**, **Superseded**, **Proposed**. Each record states the context, the
decision and its consequences.

## ADR-001 Modular monolith in a monorepo — Accepted (Phase 1)

**Context.** The blueprint warns against Kubernetes and excessive microservices for the MVP. The
team is small and the domains (geography, catalog, crops, economics…) share one database.

**Decision.** One repository; one FastAPI service (`services/api`) organised by domain modules
(`api/v1/<domain>.py` → `services/<domain>.py` → `db/models/<domain>.py`); one Next.js app
(`apps/web`); a separate pure-Python scientific package (`models/`). A simulation worker
(`services/worker`, Redis-backed) is deferred until a long-running job exists.

**Consequences.** Simple deployment and refactoring. Domain boundaries must be kept by
convention: routers never touch ORM models directly; services own queries.

## ADR-002 Scientific code is a separate package — Accepted

**Decision.** `models/` (`bdtwin_models`) has no dependency on the API or frontend. It exposes
pure functions and typed contracts (units, model cards). The API will import it; the frontend
never computes scientific values.

**Consequences.** Models are testable in isolation and reusable from notebooks/workers. Heavy
dependencies (numpy, pandas, geopandas, xarray, scikit-learn, xgboost, statsmodels, scipy) are
added in Phase 2 when first used, so Phase 1 lockfiles stay small.

## ADR-003 PostgreSQL + PostGIS, SQLAlchemy 2, Alembic — Accepted

**Decision.** All schema changes go through Alembic. Migrations are generated from models and
hand-reviewed; `alembic check` and an integration test assert model/migration parity. Geometry is
stored as `MULTIPOLYGON` in EPSG:4326 with GiST indexes.

**Consequences.** Spatial queries (simplification, GeoJSON export) are done in the database.

## ADR-004 Enumerations as VARCHAR + CHECK, not native PG enums — Accepted

**Context.** Native enum changes require special migration handling.
**Decision.** Use SQLAlchemy `Enum(native_enum=False, create_constraint=True)`.
**Consequences.** Adding a value is a simple constraint migration.

## ADR-005 Integrity rules live in the database, not only in code — Accepted

**Decision.** Constraints and a trigger enforce: divisions have no parent and others must; a
child's level is exactly one below its parent's; parent and child share a boundary version;
demo and non-demo units cannot be mixed; one default boundary version; a `verified` licence
requires licence name, verifier and timestamp; numeric variables require a real unit; coverage
dates are ordered; checksums are lowercase SHA-256.

**Consequences.** Bad data cannot enter through any path (API, CLI, ad-hoc SQL).

## ADR-006 Boundary versions are immutable and provenance-linked — Accepted

**Decision.** Each import creates a new `boundary_versions` row tied to a catalogued dataset.
Re-importing the same code is rejected. Imports are a single transaction; failures roll back
completely and are recorded as a failed `ingestion_runs` row with the error message.

**Consequences.** Observations (Phase 2) can reference the exact boundary release they were
reported against; crosswalks between releases become possible.

## ADR-007 Container images — Accepted

- **PostGIS:** `imresamu/postgis:16-3.5` by default (multi-arch, maintained by a docker-postgis
  maintainer). The official `postgis/postgis` image is amd64-only and runs under emulation on
  Apple Silicon. Overridable via `POSTGIS_IMAGE`.
- **MinIO:** upstream MinIO no longer publishes container images on Docker Hub or Quay (verified
  18 Oct 2026: access denied / no manifest). We use Chainguard's free `minio` and
  `minio-client` builds, **pinned by digest** in `.env.example`. These images have no shell, so
  MinIO has no Compose healthcheck; the `minio-init` job retries `mc mb` until MinIO answers,
  and API readiness checks `/minio/health/live`. MinIO is AGPLv3 — legal review is required
  before any deployment beyond local development.
- **Node:** `node:22.23-bookworm-slim`. The arm64 `node:22*-alpine` images failed with
  `exec format error` on this host on 18 Oct 2026.

## ADR-008 One response envelope for every endpoint — Accepted

**Decision.** Success: `{"data", "meta"}`; paginated lists add `total/limit/offset` to `meta`;
errors: `{"error": {"code", "message", "details", "request_id"}}` for 4xx/5xx including
validation, unknown routes and unhandled exceptions (which never leak internals). The GeoJSON
endpoint returns an RFC 7946 FeatureCollection (so map libraries can consume it directly) with
provenance in a `meta` foreign member.

## ADR-009 Structured logging — Accepted

**Decision.** stdlib `logging` with a JSON formatter (no extra dependency). A pure-ASGI middleware
assigns or propagates `X-Request-ID`, emits one access-log line per request and makes the id
available to error responses and every log record.

## ADR-010 Frontend: server components + runtime-validated API client — Accepted

**Decision.** Pages are React Server Components that call the API server-side
(`API_INTERNAL_URL`), so the browser never needs API credentials or CORS in Phase 1. Responses are
validated with Zod schemas that mirror the Pydantic contracts; contract violations render an
explicit error, never partial data. `apiGet` never throws — every caller must handle failure.

**Consequences.** Schemas are maintained in two places (Pydantic, Zod). Superseded in part by
ADR-015: static types are now generated and the Zod schemas are checked against them.

## ADR-011 Engine-agnostic map host — Accepted

**Decision.** Pages describe map content with `MapViewState` and `MapLayerDescriptor` (layer
source endpoint, dataset slug, data nature, demo flag, unit). `MapViewport` lazy-loads an engine
adapter from a registry on the client only. Phase 1 ships a placeholder adapter; MapLibre GL JS,
CesiumJS and deck.gl adapters implement the same `MapEngineProps`.

**Consequences.** Heavy WebGL bundles are code-split and never server-rendered; every map layer
must declare provenance and data nature by type.

## ADR-012 Reproducible dependencies — Accepted

**Decision.** Python: `uv` with committed `uv.lock`, Python 3.12, `uv sync --frozen` in Docker.
Node: exact versions in `package.json` + committed `package-lock.json`, `npm ci` in Docker.
TypeScript is pinned to 5.9 (not 7.x) for tooling compatibility. Images pinned by tag or digest.

## ADR-013 No write API in Phase 1 — Accepted

**Context.** There is no authentication or role model yet.
**Decision.** The HTTP API is read-only (`GET` only, CORS limited to `GET`). Catalog and boundary
writes happen through the operator CLI (`bdtwin`) with manifests reviewed by a data steward.
**Consequences.** Role-based access and audit events are prerequisites for any write endpoint.

## ADR-014 E2E tests run against a production build — Accepted (Phase 1.5)

**Context.** Phase 1 e2e runs against the Next.js dev server timed out on cold starts. Each
route compiled on first request, and under disk pressure Turbopack paused ~22 s for cache
compaction. Raising timeouts would have hidden the cause and made real regressions slower to
detect.
**Decision.** Playwright builds once (`next build`, standalone output) and starts the standalone
server itself (`scripts/start-standalone.mjs`, port 3100). It waits on a web-only `/healthz`
route, and a global setup verifies API readiness and the DEMO seed with actionable errors.
`retries: 0`; default 5 s assertion timeout; trace/video/screenshot retained on failure only.
Desktop and mobile Chromium projects. `test:e2e:dev` remains for local iteration.
**Consequences.** A build step precedes every e2e run (~10 s here). Tests exercise what is
deployed. The suite is stable (55/55 across 5 repetitions). Compose's web healthcheck also uses
`/healthz`, so it no longer depends on the API.

## ADR-015 Frontend API types are generated from OpenAPI — Accepted (Phase 1.5)

**Decision.** `bdtwin export-openapi` writes the schema from `create_app()` without a database
(deterministic, sorted keys). `openapi-typescript` generates `schema.ts`. Both are committed under
`apps/web/src/lib/api/generated/`. Exported frontend types are aliases of generated
types. The Zod runtime schemas remain, because runtime validation of responses is still wanted
(ADR-010). Compile-time `Equal<z.infer<…>, components["schemas"][…]>` assertions fail `tsc` on any
drift. Response models inherit `ApiModel`, which sets
`json_schema_serialization_defaults_required=True` so fields with defaults, which are always
serialised, are marked required in the schema. CI regenerates and diffs.
**Alternatives.** Generating Zod from OpenAPI (e.g. `openapi-zod-client`): fewer hand-written
lines but another code generator in the build and less readable schemas; revisit if the API
surface grows substantially. A shared `packages/shared` contract package (blueprint §13):
unnecessary while there is one consumer.
**Consequences.** One source of truth for shapes (Pydantic). Zod still needs editing when the API
changes, but `tsc` points to exactly what changed.

## ADR-016 CI on GitHub Actions without secrets — Accepted (Phase 1.5)

**Decision.** One workflow with independent jobs (web, api, contract, models, audit, e2e). PostGIS
(`imresamu/postgis:16-3.5`, same as Compose) and Redis run as service containers with throwaway
credentials. Tools run natively (uv, npm) rather than building the Compose images, for speed and
clearer failures. `permissions: contents: read`; no `secrets.*`; actions pinned to commit SHAs.
**Consequences.** CI does not exercise the Dockerfiles or Compose wiring. A later job should
`docker compose build` and run the stack (PLAT-03). Object storage is not configured in e2e
(readiness reports `not_configured`). Pinned SHAs need automated updates once a remote exists.

## ADR-017 Security hardening now, authentication later — Accepted (Phase 1.5)

**Decision.** Apply low-cost hardening that does not presuppose a user model: readiness
details only in development/test, API docs and OpenAPI disabled in production, narrowed CORS
headers, a dependency audit in CI. Do **not** add authentication, user tables or RBAC until the
identity provider, personas' real permissions and legal requirements are known. The intended
architecture (federated OIDC, roles from blueprint personas, append-only audit events) is
documented in SECURITY.md.
**Consequences.** The API must stay read-only and non-sensitive until auth exists (ADR-013).
Least-privilege database roles are an open finding to close before any shared deployment.

## ADR-018 Phase renumbering — Accepted (Phase 1.5)

**Context.** The blueprint's Phase 1 exit gate ("64-district interactive map") cannot be met
without a verified boundary licence. The project therefore split geography into its own phase.
**Decision.** Project phases: 0 Research intake · 1 Foundation · 1.5 Stabilisation ·
2 Geographical digital twin · 3 Crop intelligence · 4 Economic intelligence · 5 Environment and
water · 6 Policy laboratory · 7 Pilot. Blueprint phases 2–6 map to project phases 3–7. No scope
was removed; see the mapping in ROADMAP.md.

## ADR-019 Vector tiles from PostGIS `ST_AsMVT` — Accepted (Milestone 2B)

**Decision.** Serve administrative boundaries as Mapbox Vector Tiles generated at request time
from `admin_unit_simplified` (EPSG:3857). Zoom bands drop ADM3 until z≥9. Feature ids are the
stable source `code` property (text codes are not PostGIS FIDs). Tile URLs are versioned by
publication version.
**Alternatives.** PMTiles / pre-cut MBTiles: deferred until a public publication exists.
**Consequences.** Tile CPU cost is bounded by clip + simplify; tested by decoding MVT in pytest.

## ADR-020 Deployment audience is the only geometry gate today — Accepted (Milestone 2B)

**Decision.** Keep `SPATIAL_AUDIENCE` as a process setting. Bind Compose to `127.0.0.1`. Treat
that bind as the trusted boundary. Report the missing authenticated internal requester as a
blocker before any shared-network deployment.
**Consequences.** A Next.js `/api/v1` proxy inherits the API audience. It is not a second lock.

## ADR-021 Neutral basemap until a licensed source exists — Accepted (Milestone 2B)

**Decision.** Do not call public OSM standard tile servers. Render COD-AB (or DEMO) polygons on a
plain background and show dataset attribution.
**Consequences.** GEO-09 stays BLOCKED; the administrative map still ships (GEO-05).

## ADR-022 Engine-agnostic map URL state — Accepted (Milestone 2B)

**Decision.** Persist selection, center, zoom, boundary version and layer visibility in the query
string via pure functions in `map-state.ts`. CesiumJS (2D) must consume the same `MapViewState` /
`MapSelection` types. Do not implement Cesium in 2B.

## ADR-023 Defer deck.gl — Accepted (Milestone 2C)

**Context.** The original technology blueprint lists deck.gl for spatial overlays. Milestone 2C
adds a river line network and a categorical land-cover raster.
**Decision.** Do not install deck.gl. MapLibre GL JS already composites versioned MVT lines and
raster PNG tiles with opacity, legends and attribution. deck.gl remains an option for later
high-volume point clouds, dense aggregations, or animated simulation output.
**Consequences.** GEO-11 overlays ship on MapLibre. A future module may add deck.gl without
changing the layer registry or publication gates.

## ADR-024 On-demand categorical PNG tiles — Accepted (Milestone 2C)

**Context.** Options were TiTiler, pre-generated XYZ, or a small rasterio/Pillow path inside
FastAPI.
**Decision.** Serve WorldCover as 256 px PNG from rasterio nearest-neighbour windows. Empty
windows are transparent 200s. Audience and publication gates match vector tiles.
**Consequences.** No extra service. Memory stays per-request. A full 10 m Bangladesh mosaic is
optional; source COGs can back the same endpoint when disk cannot hold the derived COG.

## ADR-025 CesiumJS without ion; ellipsoid until licensed DEM — Accepted (Milestone 2D)

**Context.** Stakeholders want a 3D geographical view. Cesium ion world terrain and imagery
require tokens and hosted terms. Copernicus GLO-30 download on CDSE requires CCM registration.
**Decision.** Pin `cesium@1.146.0` (Apache-2.0). Load it only on an explicit 3D toggle. Clear
`Ion.defaultAccessToken`. Use `baseLayer: false` and `EllipsoidTerrainProvider` until an
internal publication of self-hosted quantized-mesh (or a documented preview) exists. Label the
ellipsoid. Do not download GLO-30 without credentials. Do not set `approved_public`.
**Consequences.** 3D visualisation works on localhost without pretending elevation data exist.
A later legal/CCM decision can attach a tileset without changing the viewer contract. The
Bandarban 2024_1 internal heightmap tileset (ADR-026) is that attachment: ellipsoid remains
the fallback when the tileset is unpublished or a child tile fails.

## ADR-026 Heightmap-1.0 Bandarban pilot; official EGM2008 grid — Accepted (Milestone 2D)

**Context.** Two GLO-30 DGED 2024_1 cells were acquired. Cesium Terrain Builder is AGPL and
was not installed. PROJ without `us_nga_egm08_25.tif` silently selects a ballpark no-op.
**Decision.** Generate a pinned in-process Cesium heightmap-1.0 tileset (`bdtwin-heightmap`
1.0.0) from a Bandarban `BD2003` + 0.05° clip. Convert heights with the official NGA/PROJ
EGM2008 2.5′ grid (`h = H + N`). Refuse publication if the grid is missing or the transform
is a no-op. Do not require Cesium ion. Do not overwrite source objects or previous releases.
**Consequences.** Internal 3D relief is real terrain, still a DSM, not scientifically
validated. Quantized-mesh remains the intended production format.

## ADR-027 Development priorities — Accepted (30 Oct 2026)

**Context.** Notes written during Milestone 2E said national DEM acquisition was out of
scope and left production engineering, certification preparation, and nationwide terrain
as later concerns. The programme objective is still the full 12-module, 144-requirement
digital twin. The localhost demo is an intermediate deliverable.
**Decision.** Follow [DEVELOPMENT_PRIORITIES.md](DEVELOPMENT_PRIORITIES.md). Keep public
hosting unauthorized until a separate instruction. Treat Stage 2D-D as active research
([NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md)) and keep
`bandarban-2024-1-v2` immutable. Prepare certification records
([CERTIFICATION_READINESS.md](CERTIFICATION_READINESS.md)) without claiming certification,
legal approval, or scientific validation. Keep the six statuses distinct: implemented,
tested, scientifically validated, legally approved, government-certified, publicly
deployed. Production image builds are allowed only when [STORAGE.md](STORAGE.md) says the
machine can afford them.
**Consequences.** ADR-018 phase numbers, Part 23, and ADR-026 are unchanged. Requirement
IDs and the 45 / 42 / 0 matrix totals are unchanged by this decision. GOV-01 stays
blocked. GEO-12 validation stays not started.

## ADR-028 Per-unit metrics table and level tiles — Accepted (Milestone I)

**Context.** Profiles and map colours need one figure per unit for 571 units. Zonal statistics over
10 m rasters take far too long for a request, and the boundary tiles switch level with the zoom, so a
metric could not be shown at a fixed level.
**Decision.** Compute the figures once with a CLI command into `admin_unit_metrics` (unit, metric,
period, value or reason, dataset, method). Keep crop, climate, price and hazard figures in their own
tables and read them through one registry in the API. Add an optional `level` to the boundary tile
route, and send metric values separately from geometry. The browser joins them as feature states.
**Consequences.** Changing a metric loads a few kilobytes and no tiles. Default tile responses stay
byte-identical. The figures must be recomputed when a boundary or raster release changes; the profile
API serves only figures that match the active boundary version.

## ADR-029 All-district scenarios as parent and child runs — Accepted (Milestone I)

**Context.** Comparing districts needs 64 results from one set of inputs, on the worker already in use.
**Decision.** One parent run with 64 child runs, baselines frozen from one snapshot, an advisory lock
per run and a periodic reconcile step. No new queue or service. The national figure is the sum of the
districts, draw by draw, and is withheld if any district fails.
**Consequences.** One all-district run at a time. An interrupted run continues by itself. Each run adds
65 run rows that are kept for audit.
