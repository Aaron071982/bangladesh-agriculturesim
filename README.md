# Bangladesh Agricultural Digital Twin

A modular, spatially explicit decision-support platform for Bangladesh's agricultural system.

> **Status: Milestone 2E (validation and stabilization) recorded 30 Oct 2026. Phase 2 remains
> PARTIALLY_IMPLEMENTED — BLOCKED.** Milestones 2A–2D are in place on localhost, including an
> internal Bandarban terrain release (`bandarban-2024-1-v2`). No agricultural observations,
> forecasts, or scenarios exist yet. Nothing here is government-certified, legally approved,
> or scientifically validated, and nothing is publicly deployed. WorldCover is not a crop map.
> HydroRIVERS is not a routing model. Stage 2D-D is in catalogue research; national DEM
> acquisition has not started. Priorities:
> [docs/DEVELOPMENT_PRIORITIES.md](docs/DEVELOPMENT_PRIORITIES.md). Milestone record:
> [docs/PHASE_2_COMPLETION.md](docs/PHASE_2_COMPLETION.md).

## What exists today

| Area | Implemented |
| --- | --- |
| Monorepo | `apps/web` (Next.js), `services/api` (FastAPI), `models` (scientific package), `infra`, `docs`, `scripts`, `data` |
| Database | PostgreSQL 16 + PostGIS 3.5, SQLAlchemy 2 models, Alembic migrations |
| Schemas | Administrative geography (division → district → upazila, versioned boundaries); dataset catalog (source, licence, coverage, units, ingestion status and runs) |
| API | Versioned REST under `/api/v1`: health (live/ready), admin units (list, detail, children, summary, GeoJSON), boundary versions, sources, datasets |
| Cross-cutting | JSON structured logging with request IDs; one error envelope for every failure; input validation |
| ETL | Manifest-driven boundary importer (atomic, checksummed, provenance-recorded); synthetic DEMO seed |
| Frontend | Responsive layout; national overview; administrative-unit browser; dataset provenance; system status; MapLibre national map; CesiumJS 3D with an internal Bandarban heightmap and a labelled ellipsoid fallback; labelled placeholders for crops and scenarios |
| Quality | pytest (unit + PostGIS integration), Vitest + Testing Library, Playwright e2e against a production build (desktop + mobile), Ruff, mypy (strict), ESLint, `tsc` (strict), OpenAPI-generated frontend types with drift check, dependency audit, GitHub Actions CI (not yet run: no remote) |
| Infra | Docker Compose: PostGIS, Redis, MinIO, one-shot migrate + bucket init, API, web |

## Quick start

Requires Docker Desktop (or Docker Engine + Compose v2), **≥ 10 GiB free disk** ([why](docs/STORAGE.md)), `make`, `openssl`; Node ≥ 22.12 and uv for the frontend checks and e2e.

```bash
make env          # writes .env with random local passwords (gitignored)
# Set HOST_DATA_ROOT and DATA_VOLUME_UUID in .env for the external HDD
make demo-up      # verify HDD UUID, start without forced rebuild, check readiness
open http://127.0.0.1:3000/map        # national map (demo entry)
open http://127.0.0.1:8000/api/docs   # interactive API docs (development)
```

First-time image build (heavier; needs ≥10 GiB internal free): `make up`.
Do not run `make seed-demo` on a machine that already holds COD-AB.
Demo docs: [docs/DEMO.md](docs/DEMO.md).

Run checks:

```bash
make check        # ruff, eslint, mypy, tsc, pytest (unit + integration), vitest
make test-e2e     # production build + Playwright (after seed-demo)
make ci           # everything CI runs, including the API contract drift check
```

If port 5432 (or another) is already in use locally, change `POSTGRES_PORT` etc. in `.env`.
Full instructions, including running services outside Docker: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Documentation

- [docs/REQUIREMENTS_MATRIX.md](docs/REQUIREMENTS_MATRIX.md) — **authoritative requirement status** (12 modules + cross-cutting)
- [docs/PHASE_2_READINESS.md](docs/PHASE_2_READINESS.md) — geography phase plan, blockers
- [docs/SECURITY.md](docs/SECURITY.md) — security review, dependency audit, future auth design
- [docs/STORAGE.md](docs/STORAGE.md) — disk and Docker diagnostics, safe cleanup
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — components, data flow, repository layout
- [docs/DECISIONS.md](docs/DECISIONS.md) — architecture decision records
- [docs/API.md](docs/API.md) — endpoints, envelopes, error codes
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — setup, commands, testing, boundary import
- [docs/DATA_CATALOG.md](docs/DATA_CATALOG.md) — dataset contract and source/gap checklist
- [docs/PHASE_0_SOURCE_INVENTORY.md](docs/PHASE_0_SOURCE_INVENTORY.md) — Phase 0 live-verified source inventory, `CROP-02` pilot decision, and `PROV-08` crosswalk audit
- [docs/MODEL_CARDS.md](docs/MODEL_CARDS.md) — model card requirements (no models yet)
- [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) — explicit assumptions
- [docs/ROADMAP.md](docs/ROADMAP.md) — milestones and dependencies
- [docs/DEMO.md](docs/DEMO.md) — local demonstration pack (quick start, script, status)
- [docs/DEMO_RELIABILITY.md](docs/DEMO_RELIABILITY.md) — pre-pitch preflight & mid-pitch fallback checklist
- [docs/DEVELOPMENT_PRIORITIES.md](docs/DEVELOPMENT_PRIORITIES.md) — current work order; public hosting stays last
- [docs/NATIONAL_TERRAIN_RESEARCH.md](docs/NATIONAL_TERRAIN_RESEARCH.md) — Stage 2D-D Copernicus DEM catalogue research
- [docs/CERTIFICATION_READINESS.md](docs/CERTIFICATION_READINESS.md) — preparation list; not a certification
- [docs/PHASE_2_COMPLETION.md](docs/PHASE_2_COMPLETION.md) — Milestone 2E validation record and Phase 2 exit checks
- [docs/CHANGELOG.md](docs/CHANGELOG.md)
- [docs/SPATIAL_DATASETS.md](docs/SPATIAL_DATASETS.md) — WorldCover / HydroRIVERS sources and checksums
- [docs/LAYER_SYSTEM.md](docs/LAYER_SYSTEM.md) — map layer panel and temporal metadata

## Scientific integrity rules

1. Unknown values stay `NULL`; nothing is zero-filled or invented.
2. Every dataset records source, licence status, coverage and units; every variable has a unit.
3. Data nature is always visible: observed, estimated, forecast, scenario or reference.
4. Synthetic data is flagged `is_demo` at the source, dataset and record level and is badged in
   the UI; the database refuses to mix demo and non-demo units in one hierarchy.
5. No model output is served without a complete model card; correlation is never presented as
   a causal policy effect.
