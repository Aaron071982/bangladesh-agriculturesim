# Changelog

## Milestone I — Map unit profiles & all-district scenarios (2027-01-01)

Every one of the 64 districts and 507 upazilas opens a sourced profile on the map, the map can be
coloured by any metric that holds data, and one scenario can run over all 64 districts. Totals:
**112 / 145** implemented, **117** tested, **0** scientifically validated. The one new row, `SIM-10`,
is not started.

- **Unit metrics:** new table `admin_unit_metrics` and `bdtwin ingest unit-profiles`: WorldCover 2021
  shares, a rule-based landscape type, HydroRIVERS length, density and largest stream order, area,
  and elevation inside the existing Bandarban release. A missing value carries its reason.
- **API:** `GET /admin-units/{code}/profile`, `GET /map/metrics`, `GET /map/metrics/{metric_id}`,
  `GET /scenarios/runs/{run_id}/districts`, `scope` on `POST /scenarios`, `level` on vector tiles.
  Profile and metric responses support `ETag` / `If-None-Match`.
- **Map:** metric, period and level controls, legend, tooltip, breadcrumb, seven-tab profile, and a
  comparison of up to three units, in English and Bangla.
- **Scenarios:** all-district runs on the existing worker, with progress, a results map, a table and
  80% and 95% intervals per district. See [MODEL_CARDS.md](MODEL_CARDS.md) for what the national
  interval assumes.
- **Corrections to earlier behaviour:**
  - The simulator stops with an error when a baseline is missing. It used to substitute a value.
  - A change from a zero baseline is "not defined". It used to be drawn as 0%.
  - Rice price alerts compare the same month a year apart.
  - Unknown heat-stress months stay unknown. They used to count as zero.
  - Scenario reads follow the deployment's publication audience.
  - Layers no longer disappear when the map's `load` event arrives late.
  - The Scenario Lab keeps following a run that takes longer than about 12 seconds.
  - Synthetic demo rows and real rows never mix in profiles, map values or alerts.
  - A single run records the checksums of the data it read, not of the data held when it was requested.
  - Rice price alerts compare prices within one provider's series.
  - The map no longer rewrites its own address without end, which could cancel a clicked link.
  - District reports carry `is_demo`, and leave out rows of the other kind like the profiles do.
  - The newest area chosen on the map wins, and is loaded again when the boundaries change.
  - A scenario reopened on older boundaries keeps its area until the current ones are chosen.
- **Not included:** no new terrain or DEM data, no soil salinity, no upazila crop statistics.

## Milestone G — Advanced Analytics & Decision Support (`DSS-04/06`, `GEO-14`, `SIM-08/09`) (2026-12-30)

Implemented five high-value P2 analytical capabilities across `bdtwin_models`, strictly read-only
FastAPI endpoints (`bdtwin_api_user`), and a new interactive `/analytics` workspace, advancing the
requirements matrix to **112 / 144** implemented, **117** tested, **0** scientifically validated:

- **Early-Warning Threshold Alerts (`DSS-06`):** `GET /api/v1/analytics/alerts` evaluates live
  SPEI-3 drought, peak `T_max` heat stress, FAO EVE satellite flooded cropland, WFP coarse rice
  retail YoY price surges, and `FCST-08` model drift across all 64 districts while explicitly
  listing unmonitored agency gaps (SRDI salinity, BWDB gauges, Patuakhali retail price).
- **Explainable Yield Driver Attribution (`DSS-04`):** `bdtwin_models.explainability` and
  `GET /api/v1/analytics/explain/{admin_code}` decompose district Boro yield deviations into
  additive, unit-labelled drivers plus explicit unexplained residuals, strictly badged
  `supports_causal_claims = false`.
- **Multi-Year Timeline Playback (`GEO-14`):** `GET /api/v1/analytics/timeline` delivers the
  12-year (`2012-13`–`2023-24`) national & per-district crop and irrigation panel with Play/Pause
  scrubber and ECharts trend visualization.
- **Bounded LP Resource Allocation Optimizer (`SIM-08`):** `bdtwin_models.optimization` and
  `GET /api/v1/analytics/optimize` solve the exact KKT bounded Linear Program for water &
  fertilizer subsidy allocation with configurable district equity floors and marginal shadow price.
- **Latin-Hypercube Ensemble Sensitivity (`SIM-09`):** `bdtwin_models.sensitivity` and
  `GET /api/v1/analytics/sensitivity` run seeded Latin-Hypercube ensembles + OAT tornado bounds,
  reporting Spearman rank-correlation variance shares and `p05–p95` outcome intervals.
- **Interactive `/analytics` UI (`EN / বাংলা`):** Added `AdvancedAnalyticsWorkspace.tsx` (5 tabs),
  navigation links, OpenAPI contract sync, and Vitest + pytest coverage.
- **Stage 2D-D Nationwide 3D Terrain Orchestrator:** Added `app/etl/terrain_national.py`,
  `GET /api/v1/spatial/terrain/national-status`, and `bdtwin terrain national-status|national-plan|national-acquire`
  tracking all 27 authoritative COD-AB Bangladesh land cells (`2/27` acquired = `11,051.96 km²`,
  `25/27` = `2.56 GiB` ready for official CDSE credentials) while keeping `bandarban-2024-1-v2` immutable.
- **Cross-Field Simulation & Model Accuracy Suite (`18/18` passed):** Added
  `scripts/run_simulation_accuracy_suite.py` & [SIMULATION_ACCURACY_REPORT.md](SIMULATION_ACCURACY_REPORT.md);
  caught and fixed a zero-shock effective-precipitation baseline discrepancy in both
  `bdtwin_models.simulation` and `app/services/simulation_engine.py` so zero-shock scenarios now
  satisfy exact `0.00%` baseline identity across all metrics.
- **Executive Presentation & Live Demo Package:** Added 14-slide interactive HTML5 deck,
  editable PowerPoint `.pptx`, and 12-minute timed demo script in `presentations/full-system-2026/`.

## Milestone F — Phase 7 pilot & institutional operational readiness (2026-12-30)

Completed Phase 7 engineering, observability, security hardening, and institutional readiness
packets on localhost (`127.0.0.1`), advancing the requirements matrix to **107 / 144**
implemented, **112** tested, while keeping **0 scientifically validated** (`SCI-08` pending)
and **`GOV-01 = BLOCKED`**.

- **Statistical model drift & calibration monitor (`FCST-08`):**
  - Implemented pure drift engine in `models/bdtwin_models/drift.py` and read-only API mirror in
    `services/api/app/services/drift.py` evaluating RMSE ratio, MAE, mean bias, empirical
    80%/95% interval coverage, and quantile-binned target PSI across all active `ModelVersion`
    records (`GET /api/v1/forecasts/drift`, `bdtwin check-drift`). Never invents observations
    (`insufficient_data` when `< 5` realized pairs exist).
- **Observability, W3C tracing & Prometheus alerting (`PLAT-15`, `AUD-02`):**
  - Added thread-safe in-process HTTP telemetry registry (`services/api/app/services/metrics.py`)
    wired into `RequestContextMiddleware` with route-cardinality normalization, p50/p95/p99
    latencies, 4xx/5xx error rates, W3C `traceparent` propagation, `GET /api/v1/system/metrics`,
    Prometheus 0.0.4 scrape endpoint `GET /api/v1/system/metrics/prometheus`, and alert rules in
    `infra/observability/alerts.yml`.
- **Security hardening & CI secret scanning (`SEC-01`, `SEC-10`):**
  - Added sliding-window rate limiter (`services/api/app/services/rate_limit.py`) returning the
    standard `429` JSON error envelope with `Retry-After` & `X-RateLimit-*` headers (auto-active
    in staging/production, opt-in locally via `RATE_LIMIT_ENABLED`), `Permissions-Policy`, and
    production HSTS headers in API & Next.js (`apps/web/next.config.ts`).
  - Added Gitleaks CI job (`secret-scan`) + `.gitleaks.toml` + `make secret-scan` and
    `infra/DEPLOYMENT_HARDENING.md`.
- **Private object storage archiving (`PLAT-12`), backup/restore (`PLAT-16`) & SLAs (`PLAT-17`):**
  - Wired MinIO artifact client (`services/api/app/services/object_storage.py`) with strict key
    validation, SHA-256 verification, `GET /api/v1/system/storage`, and
    `bdtwin storage status|sync-artifacts`.
  - Added external-volume checksummed backup script (`scripts/backup_db.sh`), non-destructive
    ephemeral-DB restore verifier (`scripts/restore_verify.sh`), dataset refresh SLA monitor
    (`GET /api/v1/system/freshness`, `bdtwin ops freshness-check`), and
    `docs/OPERATIONS_RUNBOOK.md`.
- **Web `/system` operational readiness UI & institutional packets:**
  - Upgraded `/system` (`SystemReadinessPanel.tsx`) to display live dependencies, HTTP SLO
    metrics, model drift monitor, dataset freshness SLAs, object storage artifacts, and honest
    institutional gate badges (`GOV-01 BLOCKED`, `SCI-08 PENDING`, `SEC-12 PENDING`).
  - Added [AGENCY_DATA_AGREEMENTS.md](AGENCY_DATA_AGREEMENTS.md) and
    [SCIENTIFIC_VALIDATION_PROTOCOL.md](SCIENTIFIC_VALIDATION_PROTOCOL.md); synced
    [CERTIFICATION_READINESS.md](CERTIFICATION_READINESS.md), [README.md](../README.md), and
    [ROADMAP.md](ROADMAP.md).

## Milestone E — Phase 6 policy laboratory, food balance, RBAC & audit trail (2026-12-28)

Full end-to-end delivery of Phase 6 on localhost (`127.0.0.1`) completing all 6 core intelligence
modules while preserving strict read-only `bdtwin_api_user` isolation (`SEC-06`), RBAC persona
enforcement (`SEC-08`), append-only audit logging (`AUD-01`), and scientific honesty
(`SCIENTIFICALLY_VALIDATED = 0`, `supports_causal_claims = false`, `GOV-01 = BLOCKED`).

- **Schema, append-only audit & least-privilege writes (`SIM-01`, `AUD-01`, `SEC-06`):**
  - Alembic revision `e7a1c4b89f23` creates `food_balance_records`, `scenarios`, `simulation_runs`,
    `simulation_outputs` (with strict 80%/95% uncertainty & `data_nature = 'scenario'` check
    constraints), and `audit_events` protected by PostgreSQL trigger
    `audit_events_immutable_trigger` (`BEFORE UPDATE OR DELETE`) plus `REVOKE UPDATE, DELETE`
    from `bdtwin_ingest`.
  - All `GET` routes continue executing under strictly read-only `bdtwin_api_user`; authenticated
    scenario write routes use `WriteDbSession` (`INGEST_DATABASE_URL`) and enforce persona RBAC
    (`public_viewer` denied `403`, optional strict Bearer enforcement via `SCENARIO_AUTH_REQUIRED`).
- **FAOSTAT Bangladesh Food Balance Sheets (`FOOD-01/02/03`):**
  - Acquired `FoodBalanceSheets_E_Asia.zip` (`CC BY-IGO 3.0`, SHA-256 checksummed on 2 TB drive)
    and ingested **150** annual rows (`2010–2024`) across **10** major Bangladesh staple commodity
    groups via `bdtwin ingest-food-balance` (production, imports, exports, domestic supply,
    `kg/cap/yr`, `kcal/cap/d`, Self-Sufficiency Ratio, and Import Dependency Ratio).
- **Deterministic 10-stage simulation engine & Redis async worker (`SIM-02..07`, `PLAT-13`, `REPRO-01/02`):**
  - Built pure scientific simulator in `bdtwin_models.simulation` & `app/services/simulation_engine.py`
    coupling BRRI/BBS crop baselines, FAO-56 water demand, FAO-33 water/heat response, user-assumed
    farm economics & fiscal subsidy outlays (`FIN-04`), and FAOSTAT national rice food-balance
    propagation with 1,000-draw seeded Monte Carlo 80%/95% uncertainty intervals.
  - Added Redis-backed background worker `bdtwin-worker-1` (`bdtwin run-worker`) in
    `docker-compose.yml` consuming `bdtwin:scenario_jobs`.
- **Interactive UIs & Policy Brief Exports (`/scenarios`, `/food-security`, `/reports/scenario/[runId]`, `/`):**
  - Built [ScenarioLabWorkspace.tsx](apps/web/src/features/scenarios/ScenarioLabWorkspace.tsx) with
    3 policy presets, 64-district/National selector, climate/water/subsidy sliders, deterministic
    seed control, async Redis worker execution & polling, ECharts water & cross-sector trade-off
    charts, 10-metric uncertainty table, saved runs history, and printable PDF/Markdown policy
    brief exports (`DSS-05`, `GOV-04`).
  - Built [FoodSecurityWorkspace.tsx](apps/web/src/features/food-security/FoodSecurityWorkspace.tsx)
    and updated `/` National Overview so all 6 agricultural intelligence cards are live (0
    remaining placeholders on live stack).

## Milestone D — Phases 4 & 5 economics, finance, water, climate & soil (2026-12-27)

Full end-to-end delivery of Phases 4 and 5 on localhost (`127.0.0.1`) with all raw & processed
datasets stored exclusively on the external 2 TB data volume
(`/Volumes/2TB/Bangladesh-Digital-Twin`), read-only `bdtwin_api_user` enforcement, and strict
scientific honesty (`SCIENTIFICALLY_VALIDATED = 0`, `GOV-01 = BLOCKED`, `ENV-05`/`LAND-02`
SRDI salinity `NULL`/`BLOCKED`, `WATER-04`/`WATER-05` BWDB/groundwater `BLOCKED`, `ECON-02` &
`FIN-01` explicitly disclosed as agency gaps).

- **Schema & migration:** Alembic revision `d4e9b2f73a18` adds `market_prices` (with explicit
  `price_stage`), `water_balance_records`, `hazard_exposure_records`, and `soil_profiles`
  (`salinity_ec_ds_m = NULL` enforced until SRDI agreement), verified by `test_schema_integrity`
  and `test_db_roles`.
- **Open-data acquisition & ETL (`bdtwin ingest-economics`, `bdtwin ingest-water-env`):**
  - **WFP Bangladesh Food Prices (`CC BY-IGO 3.0`):** **20,827** monthly district & national rows
    across **63/64** districts (`0` unmatched; Patuakhali `BD1078` genuinely absent and kept
    `NULL`), strictly tagged `retail` or `wholesale` (100 KG wholesale lots normalized to `BDT/kg`).
  - **FAOSTAT Producer Prices (`CC BY-IGO 3.0`):** **124** annual ADM0 national producer price
    rows (`BDT/t`).
  - **NASA POWER 30-Year (`1996–2025` with `WS2M`) + FAO-56 Water Balance & Drought (`WATER-01..03`,
    `ENV-03/04`):** **13,248** records across all 64 districts (`10,752` monthly 30-yr calibrated
    SPI-3/SPEI-3 & `T_max > 35°C` heat-stress rows + `2,496` seasonal Boro/Aman/Aus irrigation
    records with documented `η = 0.60`; national `2023-24` Boro gross irrigation = `33.76 km³`).
  - **FAO EVE Satellite Flood Exposure (`CC BY 4.0`, `ENV-02`):** **3,008** dekadal ADM2 rows
    across all **64/64** districts matched on exact COD-AB `admin2_pcode`, clearly labelled
    satellite extent exposure (not hydraulic flood depth or BWDB gauges).
  - **ISRIC SoilGrids 2.0 Topsoil (`CC BY 4.0`, `LAND-02` partial / `LAND-04`):** **64** district
    0–30 cm depth-weighted topsoil profiles (`63` valid land centroids, `1` water centroid marked
    `incomplete_data`, all `64` keeping `salinity_ec_ds_m = NULL` / `blocked_srdi_agreement`).
- **Scientific models (`bdtwin_models.water`, `bdtwin_models.economics`):**
  - Pure FAO-56 Penman–Monteith ET0, USDA SCS effective rainfall, 30-yr SPI-3/SPEI-3, Gross
    Margin & ±15% sensitivity (`ECON-03/06`), Investment NPV (`FIN-02`), and `MKT-03` coarse rice
    retail price forecast suite (`rice-price-seasonal-ar-ridge-v1` RMSE `0.8535 BDT/kg` beats
    `rice-price-seasonal-naive-v1` RMSE `3.9115 BDT/kg`, 2,000-draw residual-bootstrap intervals,
    validated Model Cards, `supports_causal_claims = false`).
- **Read-only API & Interactive Web UI (`/economics`, `/water`, `/`):**
  - Added read-only scalar-SQL endpoints `/api/v1/economics/{summary,prices,forecasts}`,
    `/api/v1/water/{summary,balance,drought}`, and `/api/v1/environment/{hazards,soil}` verified
    under `bdtwin_api` role.
  - Built interactive `/economics` (WFP/FAOSTAT price explorer, Patuakhali `NULL` callout,
    `MKT-03` forecast & Model Card viewer, Gross Margin ±15% tornado calculator, and Investment
    NPV 4%–12% curve calculator) and `/water` (pilot chips, FAO-56 irrigation chart, 30-yr
    SPI-3/SPEI-3 drought chart, FAO EVE flood chart, SoilGrids 2.0 topsoil card, and prominent
    SRDI/BWDB blocked banners), localized in `EN / বাংলা`, and wired into `/` National Overview.

## Milestone C — Phase 3 crop intelligence, climate `ENV-01`, forecasting & core UI (2026-12-27)

Full end-to-end Phase 3 delivery on localhost (`127.0.0.1`) backed by real, checksummed open
datasets stored on the external 2 TB data volume (`/Volumes/2TB/Bangladesh-Digital-Twin`),
least-privilege read-only runtime DB enforcement (`bdtwin_api_user`), and zero scientific
overclaiming (`SCIENTIFICALLY_VALIDATED = 0`, `GOV-01 = BLOCKED`, `GEO-09 = BLOCKED`).

- **Schema & migration (`CROP-01`, `FCST-07`):** Alembic revision `c7f2a8e41d09` creates `crops`,
  `observations` (nullable `value`, `postgresql_nulls_not_distinct=True`), `model_versions`
  (JSONB `model_card`, `backtest_metrics`, `dataset_checksums`), and `forecasts` (with strict
  `lower_95 <= lower_80 <= point_estimate <= upper_80 <= upper_95` check constraint).
- **Verified open-data ingestion (`CROP-03`, `CROP-04`, `CROP-05`, `ENV-01`, `A11Y-04`, `PROV-08`):**
  - `bdtwin ingest-bangla-names`: loaded verified Bangla names for 8/8 divisions & 64/64 districts
    (`nuhil/bangladesh-geocode`, MIT; ADM3 left `NULL`) + 18 BRRI/BBS/WFP `PROV-08` spelling aliases.
  - `bdtwin ingest-crops-climate`: parsed official BRRI/BBS 64-district Aus/Aman/Boro rice PDF
    (`2012-13`–`2023-24`, **6,912** observations; zero-area & printed `0.000` yield anomalies
    preserved as `NULL` with explicit quality flags), ingested NASA POWER monthly agroclimatology
    (`2012–2025`, 64 districts × 7 variables = **75,264** `estimated` observations), and computed
    12-year `CROP-05` reconciliation against FAOSTAT paddy rice (~0.2% area agreement, ~0.67
    milled/paddy ratio).
  - `bdtwin ingest-basemap`: extracted & registered self-hosted Protomaps OSM PMTiles basemap
    (`bangladesh-osm-20261227.pmtiles`, z0–z12, 54 MB, ODbL 1.0 archived evidence, internal-only;
    `GEO-09` stays open).
- **Chronological Boro forecasting suite (`FCST-01`–`FCST-07`, `CROP-07`, `SCI-03`, `SCI-04`):**
  - Implemented `bdtwin_models.forecasting` (`numpy` + `scikit-learn`) with 5 strictly
    expanding-origin folds (`2019-20`–`2023-24`, 320 OOS evaluations, verified leak-free by
    perturbation test) and deterministic 2,000-draw residual-bootstrap 80%/95% intervals
    (`80.6%–81.9%` / `94.7%–95.6%` empirical coverage).
  - Loaded 5 models (**2,560** forecasts) via `bdtwin ingest-forecasts`: Ridge (`RMSE 0.2134 t/ha`,
    beats naive by 6.1%), Random Forest (`RMSE 0.2217 t/ha`, beats naive, trails Ridge), Seasonal
    Naive (`RMSE 0.2273 t/ha`), plus Boro harvested-area models (`CROP-07`). Documented honestly
    in [MODEL_CARDS.md](MODEL_CARDS.md) (`supports_causal_claims = false`).
- **Read-only API & OpenAPI:** Added strictly `GET`/`HEAD` routes `/api/v1/crops/*`,
  `/api/v1/climate/observations`, `/api/v1/forecasts/*`, `/api/v1/reports/district/{code}[/markdown]`,
  and HTTP Range-capable `/api/v1/spatial/basemap/{version}/tiles.pmtiles`, all verified under
  read-only `bdtwin_api` role (`SEC-06`) with scalar-only SQL (zero PostGIS geom hydration).
- **Interactive UI, Bangla toggle & exports (`CROP-06`, `DSS-08`, `A11Y-04`, `PROV-06`):**
  - Built `/crops` ECharts dashboard (`ProvenanceChart` with units, `data_nature`, citations),
    4 CROP-02 pilot district chips, 64-district selector, forecast uncertainty bands, Model Card
    viewer, and FAOSTAT reconciliation table.
  - Added accessible `EN / বাংলা` toggle (`LocaleContext`) with clean fallback notice for
    unverified Bangla place names, wired self-hosted PMTiles basemap into `MapLibreEngine`, added
    live metrics + export buttons to `DistrictDrawer` & National Overview `/`, and added
    print-to-PDF `/reports/district/[code]` + downloadable Markdown reports with citations/checksums.

## Milestone B — Phase 0 research intake (2026-12-27)

Research and provenance intake only — no ETL code or agricultural data ingestion yet.

- **Verified open-source inventory (`PROV-09` → `IMPLEMENTED` / `TESTED`):** Live HTTP/API
  verification across all modules recorded in [PHASE_0_SOURCE_INVENTORY.md](PHASE_0_SOURCE_INVENTORY.md)
  and `data/manifests/phase0_source_inventory.json`. Verified open datasets for Crops (Mendeley
  `10.17632/h94z4ftts2.1` audited 64-district BRRI/BBS rice panel + FAOSTAT national cross-check),
  Climate (NASA POWER 1981–2026, CHIRPS v3.0, ERA5-Land ADM2, FAO EVE flood exposure, NEX-GDDP-CMIP6),
  Soil (ISRIC SoilGrids 2.0), Water (FAO-56 Kc + NASA POWER ET0), Prices (WFP HDX 1998–2026 across 63
  districts + FAOSTAT producer prices), Food Balance (FAOSTAT FBS), Bengali names (`nuhil/bangladesh-geocode`,
  MIT, 8/8 & 64/64 `BD*` match), and self-hosted OSM PMTiles basemap (Protomaps ODbL). True agency gaps
  (SRDI salinity, BWDB gauges/groundwater, BADC minor irrigation, MoF iBAS++ budgets, district input costs)
  are explicitly kept `BLOCKED` / flagged.
- **Pilot crop & contrasting districts (`CROP-02` → `IMPLEMENTED`):** Confirmed Boro rice across 4
  contrasting districts (**Naogaon `BD5064`**, **Sunamganj `BD6090`**, **Satkhira `BD4087`**,
  **Bandarban `BD2003`**), each with 9 verified crop-years (`2015-16`–`2023-24`, 0 missing values),
  using chronologically split 64-district panel models to avoid 9-row overfitting.
- **Boundary crosswalk audit (`PROV-08` → `IN_PROGRESS`):** Recorded ADM1/ADM2 history and exact
  dataset join audit in `data/manifests/prov08_district_crosswalk.json` (2 missing rice-panel
  aliases identified: `Chapainawabganj` → `BD5070`, `Jhalakathi` → `BD1042`; Patuakhali `BD1078`
  genuinely absent from WFP prices and remains `NULL`).
- **Validation tests:** Added `services/api/tests/test_phase0_inventory.py` verifying manifest
  completeness, licences, `CROP-02` pilot districts, and `PROV-08` crosswalk invariants.

## Milestone A — Phase 2 engineering close-out (2026-12-26)

Code-only close-out of Phase 2 engineering backlog on localhost (`127.0.0.1`). No new datasets
acquired; `bandarban-2024-1-v2` untouched. `GEO-09`, `GOV-01`, and `GEO-12` scientific
validation remain tracked and open.

- **Least-privilege DB roles (`SEC-06`):** Alembic migration `b4e7c9a12f01` creates `NOLOGIN`
  groups `bdtwin_owner`, `bdtwin_ingest`, and `bdtwin_api` with `ALTER DEFAULT PRIVILEGES`.
  `bdtwin ensure-db-roles` and `infra/postgres/initdb/30-bdtwin-roles.sh` provision non-superuser
  login users. Compose `api` now connects as read-only `bdtwin_api_user`, while write CLI
  commands use `INGEST_DATABASE_URL` (`bdtwin_ingest_user`).
- **Removed hidden DB writes on GET routes:** Removed `sync_layers` mutations from read-only
  spatial/tile/raster GET services (moved `bdtwin geo sync-layers` into `migrate`, with a
  read-only fallback for unseeded DBs). Added 8 integration tests in `tests/test_db_roles.py`.
- **Production image rebuild & e2e:** Fixed `apps/web/.dockerignore` (shrinking context from
  623 MB to <1 MB), fixed a URL-selection race in `NationalMap.tsx` and React 19 hydration hook
  in `AdminSearch.tsx`, rebuilt `bdtwin-web:prod` (`sha256:b1d5d173…`), and passed **24/24**
  Playwright desktop + mobile e2e tests (8 skipped by design).
- **Cross-platform CI readiness:** Added Linux `/proc/meminfo` fallback and `BLOCKED` precedence
  in `terrain_preflight.py`; cleared ruff lint/format and strict mypy checks across all 96 API
  files (**233 passed, 1 skipped**), 62 web unit tests, and 7 `models` tests.
- **Docs & demo reliability:** Rewrote stale `docs/ARCHITECTURE.md` for Phase 2 + `SEC-06`,
  added `docs/DEMO_RELIABILITY.md`, enhanced `scripts/demo_up.sh` with swap/migration/banner
  preflight checks, and added a one-click **Return to 2D map** fallback alert on 3D/tile errors.

## Stage 2D-D Step 1F — resource recovery prep (2026-10-31)

Operator-controlled Mac restart preparation only. **No reboot by agent. No DEM download.**
Documents safe `make demo-web-dev-down` + `make down` (keeps volumes). Adds
`scripts/post_restart_acquisition_check.sh`. Fixes `terrain show-config` AttributeError when
`--data-root` is absent. Processing remains separately blocked (peak RAM UNKNOWN).

## Stage 2D-D Step 1D — one-cell terrain CLI (2026-10-31)

Implementation and mocked tests only. **No DEM download. No DEM processing. No publish.**
`bandarban-2024-1-v2` untouched.

- `bdtwin terrain acquire --cell GRID` — catalogue-pinned CDSE download via `.part`,
  integrity finalize, provenance without secrets.
- `bdtwin terrain verify --cell GRID` — size/MD5/BLAKE3/zip/DEM-member report; nonzero exit on fail.
- `bdtwin terrain process --cell GRID` — experimental trial processing; refuses auto-publish
  and immutable Bandarban release; `--gates-only` available.
- Operation-specific preflight: `--operation acquire|process` (shared hard swap/disk/volume
  floors; acquire skips peak-RAM/geoid).
- Dependency: `blake3` for catalogue BLAKE3 verification.
- Tests: `services/api/tests/test_terrain_cell_cli.py` (fixtures/mocks only).
- Docs: [TERRAIN_TRIAL_RUNBOOK.md](TERRAIN_TRIAL_RUNBOOK.md), architecture/processing/research/storage.

## Local demo — host Next.js for current source UI (2026-10-31)

No production web rebuild. No DEM work. External volume checks unchanged.

- `make demo-web-dev` / `scripts/demo_web_dev.sh`: serve `apps/web` on the host against the
  existing Compose API stack; stop outdated `web-prod` only to free `:3000`.
- Confirms banner **Phase 2 — Engineering Validated** (not Phase 1 prototype).
- `make demo-web-dev-down` stops the host frontend only.
- `make demo-up` left intact. Docs: [DEMO_QUICKSTART.md](DEMO_QUICKSTART.md),
  [DEMO_TROUBLESHOOTING.md](DEMO_TROUBLESHOOTING.md).

## Stage 2D-D Step 1B — terrain pipeline preparation (2026-10-31)

Low-resource preparation only. **No DEM download. No processing. No publish.**
`bandarban-2024-1-v2` untouched.

- Parameterized `TerrainJobConfig` + `process_terrain_job`; Bandarban
  `process_terrain_preview` remains the pilot default.
- Prepared `n20_e092_trial_config()` (full MD5/BLAKE3, Cox's Bazar context).
- National catalogue snapshot writer: `national_inventory_2024_1.json` (preserves pilot
  `products.json`).
- External scratch enforcement (`scratch/terrain/2d-d-trial/`) with GDAL/PROJ/Python temp
  redirection; refuse internal SSD fallback.
- `bdtwin terrain preflight|credentials|show-config|write-national-catalogue`.
- Lightweight tests: `services/api/tests/test_terrain_pipeline_prep.py`.
- Operator runbook: [TERRAIN_TRIAL_RUNBOOK.md](TERRAIN_TRIAL_RUNBOOK.md).

## Stage 2D-D Step 1 — one-cell trial blocked (2026-10-31)

Inventory verified (27 land cells; 25 missing). Trial cell **`N20_E092`** live-checked
against CDSE. Acquisition and processing **not started**: swap ~8.6/9.2 GiB used, free
RAM ~0.17 GiB, and `CDSE_USERNAME`/`CDSE_PASSWORD` absent from `.env`.
`bandarban-2024-1-v2` untouched. Status:
`/Volumes/2TB/Bangladesh-Digital-Twin/scratch/terrain/2d-d-trial/STEP1_STATUS.json`.
Bulk acquisition is **not** safe to authorize. See
[NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md).

## Demo readiness sprint — 30 Oct 2026

Local demo launch path and documentation pack. Not a release and not a commit. Phase 2
remains **PARTIALLY_IMPLEMENTED — BLOCKED**. Public deployment was not authorized.
`bandarban-2024-1-v2` was not modified. No nationwide DEM download.

- `make demo-up` / `scripts/demo_up.sh`: verify Volume UUID
  `EEE2F25F-3236-361A-B097-6FFF7AF72E97`, start without forced rebuild, confirm readiness.
- Demo pack: [DEMO.md](DEMO.md) and the linked quick start, script, feature status, data
  sources, architecture, and troubleshooting pages.
- Stage 2D-D research updated with a PostGIS land intersection: **27** GLO-30 cells
  contain Bangladesh land; licence COP-DEM-GLO-30-F Art. 4–6 summarized from the official
  PDF. Acquisition remains unauthorized tonight.
- Focused API regression: path containment + Copernicus suite passed (38 tests in that
  batch). Production web image still shows the older “Phase 1 prototype” banner.

## Development priorities — 30 Oct 2026

Priority correction. Not a release and not a commit. Phase 2 remains
**PARTIALLY_IMPLEMENTED — BLOCKED**. Public deployment was not authorized. The production
web image was not rebuilt. `bandarban-2024-1-v2` was not modified.

- [DEVELOPMENT_PRIORITIES.md](DEVELOPMENT_PRIORITIES.md) and ADR-027 restore nationwide
  terrain, production engineering, and certification preparation as active work. Milestone
  definitions and requirement IDs are unchanged. The six statuses stay distinct.
- Stage 2D-D catalogue research: 304 Copernicus GLO-30 products, 38 latest-edition
  (`2024_1`) cells, confirmed by `@odata.count` 304. Record:
  [NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md). No product bytes were
  downloaded. Seven `E087` cells meet only the 0.05° buffer.
- `enumerate_catalogue` now fails if a page cap is hit while `@odata.nextLink` remains.
- Certification preparation list: [CERTIFICATION_READINESS.md](CERTIFICATION_READINESS.md).
  No certification is claimed. Internal free space was about 7 GiB; swap was 7,227 MB used
  of 8,192 MB, so a national processing job and a web image rebuild were not started.

## 0.2.0-m2e.1 — Path containment and production wording (2026-10-30)

Source follow-up after Milestone 2E. Phase 2 remains **PARTIALLY_IMPLEMENTED — BLOCKED**.
No commit or push. The Bandarban release was not modified. The production web image was
**not** rebuilt (`sha256:b071af4c…475a4` remains the running image).

- `resolve_data_path` rejects `..`, absolute paths other than the `/data/` container prefix,
  malformed keys, a missing data root, broken symlinks, and symlinks that leave the root.
  Terrain reads use `O_NOFOLLOW`. Parent-directory TOCTOU and Rasterio opens remain a
  documented residual.
- API tests: 168 passed, 1 skipped. The new file is `tests/test_path_containment.py` (22
  tests), including the mounted release and WorldCover keys.
- District listbox options sit on `role="presentation"` items. Arrow keys move focus.
  Vitest axe-core 4.14 reports no violations on that component. Live screen reader: not run.
- The shell banner now says "Phase 2 — Engineering Validated." It does not claim
  certification, scientific validation, or a completed Phase 2. Playwright's assertion
  matches that sentence in source. It was not re-run against the old image.
- Internal free space 6.37 GiB; swap about 8.6 GiB used of 10.2 GiB. Below the 10 GiB
  rebuild comfort line, so the web image build was not started.

## 0.2.0-m2e — Milestone 2E: Validation and stabilization (2026-10-30)

Phase 2 remains **PARTIALLY_IMPLEMENTED — BLOCKED**. Milestone 2E is the Part 23 validation
pass, not Stage 2D-D. No commit or push. The production image was not rebuilt
(`sha256:b071af4c…475a4`). GEO-12 scientific validation remains NOT_STARTED. GOV-01 remains
BLOCKED. Full record: [PHASE_2_COMPLETION.md](PHASE_2_COMPLETION.md).

- Import recheck: 8 divisions, 64 districts, 507 ADM3. WorldCover, HydroRIVERS, both GLO-30
  GeoTIFFs, and the EGM2008 grid match their pinned SHA-256 values. Release
  `bandarban-2024-1-v2` is 755 tiles of 8,452 bytes; `layer.json` SHA-256 unchanged. `v1`
  stays unpublished (`QA_FAILED.json`).
- Tests: models 7 passed; API 146 passed, 1 skipped; web unit 52 passed; production Playwright
  24 passed, 8 skipped. API mypy passed after annotating two volume-test fixtures. Web lint
  passed after moving two pitch refs into effects.
- WCAG 2.2 AA audit (axe-core 4.14 plus manual keyboard, focus, reflow, target size, reduced
  motion, and the accessibility tree). Not a conformance claim. Live screen reader not run.
  District listbox roles fixed in source only.
- Warm performance recorded against the current image. No new performance targets.

## 0.2.0-m2d.1 — Milestone 2D: Bandarban real-terrain pilot (2026-10-24, awaiting approval)

### Visualization validation (2026-10-30) — VALIDATED

- Root cause of the flat production view: a near-nadir district-rectangle camera, plus no
  vertex normals in heightmap-1.0. Cesium 1.146 slope lighting does not run without them.
  The viewer now uses an oblique 8 km camera over the verified ridge and a display-only
  elevation colour ramp. Exaggeration stays 1.0 unless the user picks the labelled 2× mode.
- Production image `sha256:b071af4c…475a4` (117 MB). Playwright 24 passed, 8 skipped.
  Samples 992.00 m, −60.00 m, 30.60 m, each within 0.01 m of the Node decode. Real and
  ellipsoid screenshots share that camera. The release files were not modified. GEO-12
  scientific validation remains NOT_STARTED.

### Production verification (2026-10-30) — PASSED

- `bdtwin-web:prod` built in 251 s (`sha256:47ea5f17…3956f`, 117 MB) and started healthy.
- Playwright against that container: 24 passed, 8 skipped. Cesium requested 14 terrain tiles at
  levels 0, 1, 2, 6, and 12. The production bundle still omits `window.__bdtwinCesium`, so
  in-page height sampling was not repeated.
- Release `bandarban-2024-1-v2` integrity re-checked, 8/8, bytes unchanged.
- Storage cutover check accepts the repository living on `/Volumes/2TB` beside the data root.

### Production verification attempt (2026-10-25) — BLOCKED

- Root cause of the web 500: Compose `web` is the dev target with `node_modules` frozen in a
  2026-10-18 image that lacks `maplibre-gl`/`cesium`. Added Compose `web-prod` (profile
  `prod`, existing `prod` Dockerfile target). The dependency layer drops the npm cache.
- The bounded build was cancelled by the 2.0 GiB internal-disk watchdog after 36 s, because swap
  grew under Docker VM memory pressure. No production image, container, or Playwright result.
- Docker Desktop lost removable-volume access to `/Volumes/2TB` after restart. The API failed
  closed (readiness 503, terrain 404).
- Release `bandarban-2024-1-v2` integrity re-verified read-only (8/8 checks). Per-tile SHA-256
  values recorded outside the release.
- Viewer safeguard: 3D outline of measured terrain coverage from `layer.json` bounds, and a
  notice that the 0 m outside it is ellipsoid filler. Vitest 51/51.
- Removed regenerable artefacts: `.next`, Python caches, stale `bdtwin-web:latest`.

### Real terrain (2026-10-25)

- Official EGM2008 grid `us_nga_egm08_25.tif` downloaded from the PROJ CDN and pinned
  (SHA-256 `4191d471…f17a`, Public Domain US NGA). PROJ agrees with GeographicLib to 4.8 mm.
- Explicit `vgridshift` pipeline selection plus a numeric probe; no-op/ballpark transforms are
  refused.
- Generator fixes: out-of-range heights raise instead of clipping, pixel-centre bilinear
  sampling, posts outside the raster are 0 m, both z0 roots are written, neighbour edges are
  exact, and the merge is snapped to the source lattice.
- Staged releases with structural, decode and independent GDAL+PROJ QA before the atomic move
  into `releases/`. Release `bandarban-2024-1-v2` (755 tiles) published internally.
  `v1` failed QA and is retained, unpublished, with `QA_FAILED.json`.
- Terrain tiles are served as `application/octet-stream`. OpenAPI client regenerated.
- 3D attribution credits Copernicus terrain. Fixed the duplicated boundary credit.
- Playwright: real-terrain decode/render test. Screenshots
  `docs/screenshots/terrain-bandarban-oblique-{real,ellipsoid}.png`.
- Production-build e2e not run (stale `bdtwin-web` image). GEO-12 not scientifically validated.

### Storage (2026-10-25)

- Hybrid data root: `HOST_DATA_ROOT` bind-mounts into container `/data`; raw and manifests stay `:ro`.
- Fail-closed `DATA_VOLUME_UUID` + `.volume-identity.json`. Missing or different disks do not
  recreate the tree on the internal SSD. `assert_space` probes the output/scratch filesystems
  and does not create directories. 2 GiB reserve unchanged.
- Copy of originals to `/Volumes/2TB` is **blocked** until that volume accepts writes. Originals
  were not deleted. Milestone 2E had not started on this date. GEO-12 not scientifically validated.

### Added

- Manifest-authoritative Copernicus grid mapping for official `N21_00_E092_00` filenames.
- EGM2008 → WGS84 ellipsoid transform (`h = H + N`) using `us_nga_egm08_25.tif`.
- Pinned `bdtwin-heightmap` 1.0.0 generator and versioned derived tilesets.
- Internal ingest/publish path `bdtwin ingest copernicus --skip-acquire`.
- Cesium real-terrain load state; ellipsoid fallback if tiles are not actually received.

### Known limits

- Heightmap-1.0 visualisation tileset, not quantized-mesh, not survey-grade, not 2D-D.
- `approved_public` is not granted. GEO-12 scientific validation is not started.
- No commit or push. Milestone 2E had not started when this note was written; see the 2E entry above.

## 0.2.0-m2d — Milestone 2D: CesiumJS 3D (2026-10-19, awaiting approval)

### Added

- CesiumJS **1.146.0** (Apache-2.0) client-only engine, 2D/3D switch, shared URL state (`mode`).
- Explicit WGS84 ellipsoid fallback with terrain status API. No Cesium ion.
- Copernicus GLO-30 catalogue enumeration + licence evidence path. Product download blocked
  without CDSE/CCM credentials.
- Terrain tile/layer.json routes that 404 for unpublished and public audiences.
- Docs: `CESIUM_INTEGRATION`, `COPERNICUS_DEM`, `TERRAIN_ARCHITECTURE`, `TERRAIN_PROCESSING`,
  `TERRAIN_SECURITY`. ADR-025.

### Known limits

- Original 2D entry: no DEM GeoTIFFs yet; see 0.2.0-m2d.1 for the Bandarban pilot.
- HydroRIVERS is not draped in 3D.
- Tests (19 Oct 2026): API 106 passed / 1 skipped; Vitest 47 passed; Playwright **19 passed / 5 skipped**.

## 0.2.0-m2c — Milestone 2C: environmental and geographical layers (2026-10-19, awaiting approval)

### Added

- ESA WorldCover 2021 v200 acquisition (official product grid + six Bangladesh-intersecting Map
  COGs), CC BY 4.0 evidence, internal land-cover PNG tiles, official 11-class legend.
- HydroRIVERS v1 Asia acquisition (official ZIP), HydroSHEDS v1 evidence, 25,341 intersecting
  reaches, dual geometries, internal MVT, public publication blocked.
- Layer panel: visibility, opacity, attribution, legends, temporal labels, restricted state.
- CLI `bdtwin acquire|ingest worldcover|hydrorivers`.
- Docs: `SPATIAL_DATASETS`, `RASTER_PIPELINE`, `RIVER_NETWORK`, `LAYER_SYSTEM`, `SPATIAL_INGESTION`.
- ADR-023 (defer deck.gl), ADR-024 (on-demand PNG tiles).

### Changed

- Alembic `c2e0a11a7e25`: temporal layer fields, raster processing metadata, river source/display
  geoms. API image installs rasterio and `libexpat1`.
- Spatial API: legend / coverage / provenance; raster route
  `/spatial/raster/{layer}/{version}/{z}/{x}/{y}.png`.
- River coverage bbox uses `ST_SetSRID(ST_Extent(...), 3857)` before `ST_Transform` (box2d SRID 0).
- Production-build Playwright: 18 passed, 4 skipped (layer-panel exact titles).

### Security

- Overlay metadata, raster tiles and river tiles use the existing audience gate.
- HydroRIVERS source archive is not a public download. WorldCover `approved_public` is not automatic.
- Compose remains `127.0.0.1`. Optional Bearer token is still not end-user auth.

### Known limits

- Full-resolution derived WorldCover COG not stored (disk reserve). Tiles read source COGs.
- No crop, soil, irrigation, climate, DEM or deck.gl layers.

## 0.2.0-m2b — Milestone 2B: spatial API and interactive national map (2026-10-19, awaiting approval)

### Hardening (same day, awaiting approval)

- District list no longer hydrates toasted `geom` (~7.5 MB for 64 COD-AB districts). Bounding
  boxes come from a single `Box2D` expression; centroids stay on stored `label_point`.
- Optional server-side `INTERNAL_ACCESS_TOKEN` (Bearer) on internal-audience geography, tiles
  and catalog. Unset keeps the localhost-only trust model. No committed credential.
- Next.js `/api/v1` proxy forwards `Authorization` or attaches the server-only hop token.
  `NEXT_PUBLIC_*` is never used for authorization.
- Public `/datasets` and `/sources` hide restricted, confidential, rejected-licence and planned
  records; operational fields (`download_method`, verifier identity, quality notes, ingestion
  messages) are redacted. Public checksums of open datasets remain.
- Security regression tests for public denial, token auth, tiles/geometry, cache headers and
  catalog visibility. Production-build Playwright (16 passed, 4 skipped) against live COD-AB.
- Docs: `PHASE_2_VALIDATION.md`; SECURITY / matrix / spatial API trust-boundary updates.
- Frontend ESLint on map components: derived search/URL state, `childUnits` prop, MapLibre
  handler refs in `useLayoutEffect`. No rules disabled. Lint, `tsc`, 40 unit tests, and
  production-build e2e (16 passed / 4 skipped) re-run.

### Added

- Spatial API: `/spatial/layers`, metadata/provenance, `/spatial/admin/search`, per-unit
  geometry, `ST_AsMVT` tiles at `/spatial/tiles/{layer}/{version}/{z}/{x}/{y}`.
- MapLibre GL JS 5.7.3 national map, district drawer, accessible search, URL state, ADM3 drill-down.
- Same-origin no-store `/api/v1` proxy for browser tiles (not an authentication boundary).
- Docs: `GEOSPATIAL_ARCHITECTURE.md`, `SPATIAL_API.md`, `MAP_ENGINE.md`, `BOUNDARY_DATA.md`.
- Tests: MVT decode, audience/cache isolation, search (name/alias/code/parent), map/drawer/search
  unit tests, data-driven e2e.

### Changed

- Admin unit responses include `bbox`, `centroid`, `codes`, `aliases`, `name_bn_available`.
- Error responses carry `Cache-Control: private, no-store` and `X-Spatial-Audience`.
- Map workspace is no longer a placeholder.

### Security

- COD-AB remains `approved_internal` only. Public deployments receive `404 not_found`.
- Optional `INTERNAL_ACCESS_TOKEN` is a local-development Bearer control, not OIDC.
- **Blocker:** shared-network exposure. Unset token ⇒ localhost bind only. Set token ⇒ API is
  gated, but the Next.js hop still inherits access. Do not bind the stack off `127.0.0.1`.

## 0.1.5 — Phase 1.5: engineering stabilisation and Phase 2 readiness (2026-10-18, awaiting approval)

### Added

- `docs/REQUIREMENTS_MATRIX.md`: authoritative tracker of 144 requirements across the 12 modules
  and cross-cutting concerns, with separate implementation, test and scientific-validation status.
- `docs/PHASE_2_READINESS.md`, `docs/SECURITY.md` (review, dependency audit, future auth
  architecture), `docs/STORAGE.md` (disk/Docker diagnostics and safe cleanup list; nothing deleted).
- Production-build e2e: `scripts/start-standalone.mjs`, web-only `/healthz` route, Playwright
  global setup that checks API readiness and the DEMO seed with actionable errors.
- ESLint 10 flat config (`eslint-config-next` core-web-vitals + TypeScript, jsx-a11y rules).
- OpenAPI contract export (`bdtwin export-openapi`, no database needed), generated TypeScript
  types (`openapi-typescript`), compile-time Zod ↔ contract assertions, drift check.
- GitHub Actions CI (`.github/workflows/ci.yml`): web, api (with PostGIS), contract, models, audit,
  e2e. No secrets; SHA-pinned actions.
- Make targets: `lint-web`, `lint-api`, `lint-models`, `openapi`, `openapi-check`, `audit`, `ci`.
  npm scripts: `lint`, `lint:fix`, `start:standalone`, `test:e2e:dev`, `gen:api`.
- Tests: OpenAPI export determinism and freshness, production error disclosure, docs disabled in
  production, CORS behaviour.
- ADR-014 to ADR-018.

### Changed

- `make test-e2e` builds the web app and tests the production server; `retries: 0`, default 5 s
  assertion timeout, artifacts on failure only.
- Compose web healthcheck uses `/healthz` (no longer depends on the API).
- Response models inherit `ApiModel` so always-serialised fields are required in the schema.
- Readiness `detail` is hidden outside development/test; `/api/docs` and the OpenAPI route are
  disabled in production; CORS allowed headers narrowed.
- `SideNav` and `MapViewport` no longer set state synchronously inside effects (React lint).
- Phases renumbered (ADR-018): geography is Phase 2; blueprint phases 2–6 are project phases 3–7.
- Disk prerequisite raised to 10 GiB free.

## 0.1.0 — Phase 1: platform foundation (2026-10-18)

### Added

- Monorepo: `apps/web`, `services/api`, `models`, `infra`, `docs`, `scripts`, `data`.
- Docker Compose stack: PostGIS 16/3.5, Redis 7.4, MinIO (Chainguard, digest-pinned), one-shot
  `migrate` and `minio-init` jobs, API and web with health checks; ports bound to localhost.
- `.env.example` and `make env` (random local passwords); `Makefile` for all workflows.
- Alembic migration `d330fe2fa5d9`: PostGIS extension; `sources`, `datasets`,
  `dataset_variables`, `ingestion_runs`, `boundary_versions`, `admin_units`; CHECK constraints,
  partial unique index for the default boundary version, hierarchy trigger.
- API `/api/v1`: health (live, ready), boundary versions, admin units (list, summary, detail,
  children, GeoJSON), sources, datasets; consistent success/error envelopes; request-id
  middleware; JSON structured logs.
- `bdtwin` CLI: `import-boundaries <manifest>` (atomic, checksummed, provenance-recorded) and
  `seed-demo` (synthetic DEMO grid); boundary manifest template.
- `bdtwin_models`: unit registry with dimension-checked conversions; model card contract.
- Web: responsive accessible shell (skip link, landmarks, mobile menu), national overview
  dashboard with live status cards and labelled placeholders, administrative-unit browser,
  dataset catalog and provenance pages, system status, crop and scenario stubs, engine-agnostic
  map host with placeholder engine.
- Tests: 53 API (unit + PostGIS integration), 7 models, 19 web unit, 12 Playwright e2e
  (desktop + mobile).
- Documentation: README, ARCHITECTURE, DECISIONS, API, DEVELOPMENT, DATA_CATALOG, MODEL_CARDS,
  ASSUMPTIONS, ROADMAP, screenshots.
