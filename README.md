# Bangladesh Agricultural Digital Twin

A modular, spatially explicit decision-support platform for Bangladesh's agricultural system.

> **Status: Milestones A–G (Phases 0–7 + Advanced Analytics + Stage 2D-D Orchestrator) implemented on localhost (`127.0.0.1`).**
> All 6 core agricultural intelligence modules (2D/3D Geospatial, Crops & Yield Forecasting,
> Economics & Finance, Water/Climate/Soil, National Food Security Balance, and the Async Policy
> Simulation Laboratory), Phase 7 operational readiness (Model Drift Monitor, Prometheus
> Observability, Rate Limiting, MinIO Artifact Archiving, Backup/Restore Verification, CI Secret
> Scanning, and Institutional Readiness Packets), and 5 P2 Advanced Analytics tools (Early-Warning
> Alerts, Explainable Drivers, 12-Year Timeline, Bounded LP Optimizer, and Latin-Hypercube
> Ensemble Sensitivity) are built and verified (**112 / 145** implemented, **117** tested,
> **18 / 18** cross-field accuracy checks passed).
>
> **Strict scientific & governance boundaries:** **0 / 145** requirements are marked
> `SCIENTIFICALLY_VALIDATED`. Nothing here is government-certified, legally approved
> (`GOV-01 = BLOCKED`), or publicly deployed. Agency-restricted feeds (SRDI salinity, BWDB
> gauges/groundwater, DAM district input costs, MoF iBAS++ budgets) remain explicitly `NULL` or
> `BLOCKED`. All forecasts and policy simulations carry `supports_causal_claims = false`.
> Authoritative status: [docs/REQUIREMENTS_MATRIX.md](docs/REQUIREMENTS_MATRIX.md).

## What exists today

| Area | Implemented |
| --- | --- |
| Monorepo | `apps/web` (Next.js), `services/api` (FastAPI), `models` (`bdtwin_models`), `infra`, `docs`, `scripts`, `data` |
| Database & Security | PostgreSQL 16 + PostGIS 3.5, SQLAlchemy 2, Alembic migrations, least-privilege DB roles (`bdtwin_api_user` read-only / `bdtwin_ingest_user` DML-only, `SEC-06`), persona RBAC (`SEC-08`), append-only PostgreSQL `audit_events` trigger (`AUD-01`), rate limiting & security headers (`SEC-10`) |
| Geospatial (M01) | COD-AB v03 (8 divisions, 64 districts, 507 upazilas), MapLibre 2D with MVT overlays (HydroRIVERS, WorldCover 10 m, self-hosted OSM PMTiles basemap), CesiumJS 3D with internal Bandarban GLO-30 heightmap (`bandarban-2024-1-v2`) & labelled ellipsoid fallback |
| Crops & Forecasting (M02, M10) | 6,912 official BRRI/BBS rice observations (`2012-13`–`2023-24`), 75,264 NASA POWER monthly climate observations, 5 chronologically backtested Boro yield & area models with 80%/95% bootstrap uncertainty, FAOSTAT reconciliation, Model Cards, and live `FCST-08` statistical drift monitoring |
| Economics & Finance (M06, M07, M09) | 20,827 WFP monthly retail/wholesale prices (63/64 districts; Patuakhali kept `NULL`), 124 FAOSTAT national producer prices, `MKT-03` coarse rice retail price forecasts, Gross Margin ±15% tornado sensitivity, and Investment NPV calculators |
| Water, Climate & Soil (M03, M04, M05) | 13,248 FAO-56 Penman–Monteith ET0 / irrigation demand & 30-yr (`1996–2025`) SPI-3/SPEI-3 drought + heat-stress records, 3,008 FAO EVE satellite flood exposure records, 64 ISRIC SoilGrids 2.0 topsoil profiles (`salinity_ec_ds_m = NULL` until SRDI agreement) |
| Food Security & Policy Lab (M08, M11, M12) | 150 FAOSTAT Food Balance Sheet rows (`2010–2024`, 10 staples), deterministic 10-stage FAO-33 & food-balance simulator with 1,000-draw seeded Monte Carlo (`REPRO-01`), Redis async worker (`bdtwin-worker-1`), bilingual `EN / বাংলা` UI, and printable PDF/Markdown district & scenario briefs |
| Operational Readiness (Phase 7) | Prometheus & JSON metrics (`PLAT-15`), W3C `traceparent` tracing, MinIO private artifact archiving (`PLAT-12`), dataset refresh SLA monitor (`PLAT-17`), checksummed external-volume backup & scratch-DB restore verification (`PLAT-16`), Gitleaks CI secret scanning (`SEC-01`), agency & validation packets |
| Quality & CI | pytest (unit + PostGIS integration), `bdtwin_models` pytest, Vitest + Testing Library + axe-core, Playwright E2E (desktop + mobile), Ruff, strict mypy, ESLint, strict `tsc`, OpenAPI contract drift check, pip-audit/npm-audit, Gitleaks, GitHub Actions CI |

## Quick start

Requires Docker Desktop (or Docker Engine + Compose v2), **≥ 10 GiB free disk** ([why](docs/STORAGE.md)), `make`, `openssl`; Node ≥ 22.12 and `uv` for local checks.

```bash
make env          # writes .env with random local passwords (gitignored)
# Set HOST_DATA_ROOT and DATA_VOLUME_UUID in .env for the external HDD
make demo-up      # verify HDD UUID, start without forced rebuild, check readiness
open http://127.0.0.1:3000/           # National Overview (6/6 modules live)
open http://127.0.0.1:3000/map        # Interactive 2D/3D map
open http://127.0.0.1:3000/scenarios  # Policy Simulation Laboratory
open http://127.0.0.1:3000/analytics  # Advanced Analytics (Alerts, Drivers, Timeline, LP, Sensitivity)
open http://127.0.0.1:3000/system     # Operational readiness, metrics & model drift
open http://127.0.0.1:8000/api/docs   # Interactive API docs (development)
```

Run checks & operational tools:

```bash
make check            # ruff, eslint, mypy, tsc, pytest, vitest
make ci               # full local CI including OpenAPI drift check & Playwright e2e
make drift-check      # evaluate forecast model drift & calibration (FCST-08)
make freshness-check  # evaluate dataset refresh SLAs (PLAT-17)
make storage-sync     # archive model cards & run manifests to private MinIO (PLAT-12)
make backup           # checksummed PostgreSQL dump on external volume (PLAT-16)
make restore-verify   # non-destructive restore test into ephemeral DB (PLAT-16)
```

## Documentation

- [docs/REQUIREMENTS_MATRIX.md](docs/REQUIREMENTS_MATRIX.md) — **authoritative requirement status** (145 requirements across 12 modules + cross-cutting)
- [docs/ROADMAP.md](docs/ROADMAP.md) — milestone progression and dependencies
- [docs/OPERATIONS_RUNBOOK.md](docs/OPERATIONS_RUNBOOK.md) — backup/restore verification, dataset refresh SLAs, drift & incident response
- [docs/AGENCY_DATA_AGREEMENTS.md](docs/AGENCY_DATA_AGREEMENTS.md) — institutional intake packets (SRDI, BWDB, BADC, DAM, MoF, BCC/a2i)
- [docs/SCIENTIFIC_VALIDATION_PROTOCOL.md](docs/SCIENTIFIC_VALIDATION_PROTOCOL.md) — independent scientific peer-review protocol (`SCI-07`, `SCI-08`)
- [docs/CERTIFICATION_READINESS.md](docs/CERTIFICATION_READINESS.md) — certification preparation ledger (not a certification)
- [infra/DEPLOYMENT_HARDENING.md](infra/DEPLOYMENT_HARDENING.md) — staging/production TLS, HSTS, CSP, rate-limit & secrets hardening
- [docs/MODEL_CARDS.md](docs/MODEL_CARDS.md) — complete forecasting & simulation model cards
- [docs/DATA_CATALOG.md](docs/DATA_CATALOG.md) & [docs/PHASE_0_SOURCE_INVENTORY.md](docs/PHASE_0_SOURCE_INVENTORY.md) — verified source registry & agency gaps
- [docs/SECURITY.md](docs/SECURITY.md) — security architecture, DB roles, RBAC & audit trail
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/DECISIONS.md](docs/DECISIONS.md), [docs/API.md](docs/API.md), [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)
- [docs/NATIONAL_TERRAIN_RESEARCH.md](docs/NATIONAL_TERRAIN_RESEARCH.md) & [docs/TERRAIN_TRIAL_RUNBOOK.md](docs/TERRAIN_TRIAL_RUNBOOK.md) — Stage 2D-D national 3D terrain track
- [docs/SIMULATION_ACCURACY_REPORT.md](docs/SIMULATION_ACCURACY_REPORT.md) — cross-field model & simulation accuracy verification ledger (`18/18` passed)
- [presentations/full-system-2026/deck.html](presentations/full-system-2026/deck.html) & [LIVE_DEMO_SCRIPT.md](presentations/full-system-2026/LIVE_DEMO_SCRIPT.md) — 14-slide executive presentation (HTML + PPTX) & 12-minute live demo script
- [docs/CHANGELOG.md](docs/CHANGELOG.md)

## Scientific integrity rules

1. Unknown values stay `NULL`; nothing is zero-filled or invented.
2. Every dataset records source, licence status, coverage and units; every variable has a unit.
3. Data nature is always visible: observed, estimated, forecast, scenario or reference.
4. Synthetic data is flagged `is_demo` at the source, dataset and record level and is badged in
   the UI; the database refuses to mix demo and non-demo units in one hierarchy.
5. No model output is served without a complete model card; correlation is never presented as
   a causal policy effect.
