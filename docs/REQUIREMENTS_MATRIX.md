# Requirements matrix

**Authoritative tracker** for every capability in the blueprint
(`Bangladesh_Agricultural_Digital_Twin_Blueprint.pdf` v1.0, sections 1–16) and the agreed
programme scope (12 modules plus cross-cutting requirements). Last reviewed: 30 Dec 2026, Milestone G (Advanced Analytics: DSS-04/06, GEO-14, SIM-08/09).

Sources: the blueprint, master prompt, and the Phase 0 verified open-source inventory
([PHASE_0_SOURCE_INVENTORY.md](PHASE_0_SOURCE_INVENTORY.md),
`data/manifests/phase0_source_inventory.json`). Legal review (`GOV-01`) and government
certification remain separate institutional gates.

## How to read this document

Each requirement has three independent statuses:

| Column | Allowed values | Meaning |
| --- | --- | --- |
| Implementation | `NOT_STARTED`, `BLOCKED`, `IN_PROGRESS`, `IMPLEMENTED` | Code/schema/docs exist and work end to end for the stated scope |
| Test | `NOT_STARTED`, `IN_PROGRESS`, `TESTED`, `N/A` | Automated tests exercise it and pass (partial coverage noted in Limitations). `N/A` = process, legal or documentation requirement that software tests cannot verify. |
| Validation | `N/A`, `NOT_STARTED`, `BLOCKED`, `SCIENTIFICALLY_VALIDATED` | Independent evidence that a *scientific* output is correct, e.g. backtests on real data reviewed by a domain expert. `N/A` = engineering requirement with no scientific claim. |

Rules:

- `TESTED` never implies `SCIENTIFICALLY_VALIDATED`. Passing software tests on synthetic or demo
  data says nothing about real-world accuracy.
- `BLOCKED` names the blocker in **Depends on**. `D#` refers to the numbered gap list in
  DATA_CATALOG.md.
- A requirement is complete only when it is implemented, tested and (where applicable) validated.
- Requirements are never deleted. If scope changes, the row is kept and its status/limitations
  explain why.
- Six states stay distinct ([DEVELOPMENT_PRIORITIES.md](DEVELOPMENT_PRIORITIES.md)):
  **implemented** (this table's Implementation column), **tested** (Test column),
  **scientifically validated** (Validation column), **legally approved** (a written review;
  GOV-01 is still `BLOCKED`), **government-certified** (not obtained for any row), and
  **publicly deployed** (the system runs on localhost). The 30 October 2026 priority
  correction did not change a row or the published totals.

Priority: **P0** = blueprint §9 MVP or §9 acceptance test; **P1** = module capability needed for a
pilot; **P2** = advanced or long-term capability.

Phase numbering (see [ROADMAP.md](ROADMAP.md)): 0 Research intake · 1 Foundation (done) · 1.5
Stabilisation (done) · 2 Geographical digital twin · 3 Crop intelligence · 4 Economic
intelligence · 5 Environment and water · 6 Policy laboratory · 7 Pilot · L = later, after pilot.

### Blueprint modules → programme modules

The blueprint (§2) lists twelve modules; the programme groups them slightly differently. Nothing is
dropped:

| Programme module | Blueprint module(s) |
| --- | --- |
| M01 Geographical Digital Twin | National digital twin |
| M02 Agricultural Production | Crop production |
| M03 Land / Soil | Land intelligence |
| M04 Environmental / Climate | Climate and environment |
| M05 Water / Irrigation | Water management |
| M06 Agricultural Economics | Agricultural economics |
| M07 Government Finance | Government finance |
| M08 Food Security | Food security |
| M09 Logistics / Markets | Supply chain **and** Markets |
| M10 Statistical / ML Forecasting | Modelling catalog (§7) forecasting rows; MVP model (§9) |
| M11 Integrated Simulation Laboratory | Policy simulation; simulation pipeline (§8) |
| M12 Government Decision Support | AI decision support; personas and workflow (§3); report (§9) |

## Summary (Milestone I — Map unit profiles & all-district scenarios)

| | Requirements | Implemented | Tested | Scientifically validated |
| --- | --- | --- | --- | --- |
| Cross-cutting | 60 | 49 | 49 | 0 |
| Modules M01–M12 | 85 | 63 | 68 | 0 |
| **Total** | **145** | **112** | **117** | **0** |

Milestone I added one row, `SIM-10` (`NOT_STARTED`). It widened the scope of existing rows but did
not change any status.

"Implemented" counts rows whose implementation status is `IMPLEMENTED`. All 6 core analytical
modules plus Phase 7 engineering readiness (`FCST-08` model drift monitor, `PLAT-12` MinIO
private artifact archiving, `PLAT-15` Prometheus/JSON observability & W3C tracing, `PLAT-16`
external-volume backup & scratch-DB restore verifier, `PLAT-17` dataset refresh SLA monitor &
incident runbook, `SEC-01` CI Gitleaks secret scanning, `SEC-10` rate limiting & security
headers, and agency/scientific readiness packets) are in place on localhost (`127.0.0.1`).
**Agency-restricted data gaps (`ENV-05`/`LAND-02` SRDI salinity, `WATER-04`/`WATER-05` BWDB
gauges & groundwater, `ECON-02` district input costs, `FIN-01` MoF iBAS++ budgets), legal review
(`GOV-01`), public basemap licensing (`GEO-09`), federated IdP integration (`SEC-07`),
independent security assessment (`SEC-12`), sovereign hosting (`GOV-02`), and independent
scientific peer review (`SCI-08`, keeping `SCIENTIFICALLY_VALIDATED = 0`) remain explicitly
tracked and open.**

---

## Cross-cutting requirements

### Platform and engineering (PLAT)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PLAT-01 | Modular monolith monorepo (web, api, models, infra, docs, scripts, data) | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | `services/worker` and `packages/shared` from blueprint §13 deferred until needed (ADR-001) |
| PLAT-02 | Docker Compose stack with health-gated startup | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Local development only; no deployment topology |
| PLAT-03 | Fresh Compose install works (blueprint §9 acceptance) | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Verified manually on one Apple Silicon machine; CI does not yet build images |
| PLAT-04 | Schema migrations for every change (Alembic) | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Integration tests downgrade to base and upgrade to head |
| PLAT-05 | Typed, versioned REST API with one response envelope | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Read-only (ADR-013) |
| PLAT-06 | Generated frontend types from OpenAPI; drift check | P1 | 1.5 | PLAT-05 | — | — | IMPLEMENTED | TESTED | N/A | Zod schemas remain hand-written but are compile-time asserted equal to the generated types |
| PLAT-07 | Strict static checks (mypy strict, TS strict, Ruff, ESLint) | P0 | 1.5 | — | — | — | IMPLEMENTED | TESTED | N/A | — |
| PLAT-08 | CI pipeline (GitHub Actions) for web, api, models, DB integration, contract, audit, e2e | P0 | 1.5 | Git remote | — | — | IMPLEMENTED | TESTED | N/A | Executed and passed all 6 jobs on GitHub Actions (`Aaron071982/bangladesh-agriculturesim`, run `52056148833`). Compose image builds remain manual/local. |
| PLAT-09 | Deterministic e2e tests against a production build (desktop + mobile) | P1 | 1.5 | — | DEMO grid or COD-AB | — | IMPLEMENTED | TESTED | N/A | Chromium only. Rebuilt `bdtwin-web:prod` (`sha256:b1d5d173…`) passed **24 passed / 8 skipped** against live COD-AB + overlays + Bandarban 3D + read-only `bdtwin_api_user`. |
| PLAT-10 | Reproducible dependencies (lockfiles, pinned images and actions) | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | `uv sync --frozen` / `npm ci` in CI |
| PLAT-11 | Structured JSON logging with request IDs | P1 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | No log shipping or retention policy |
| PLAT-12 | Object storage for rasters, model artifacts, reports | P1 | 5 | — | — | — | IMPLEMENTED | TESTED | N/A | MinIO S3 artifact client (`app/services/object_storage.py`), key validation, SHA-256 verification, `GET /api/v1/system/storage`, and `bdtwin storage status|sync-artifacts` tested with mocked S3 client; MinIO AGPL stays under `GOV-01`. |
| PLAT-13 | Background jobs for long simulations (Redis + RQ/Celery) | P1 | 6 | SIM-01 | — | — | IMPLEMENTED | TESTED | N/A | Redis-backed async scenario worker (`bdtwin-worker-1` running `bdtwin run-worker` consuming `bdtwin:scenario_jobs`) live in Compose with inline fallback when `REDIS_URL` is unset in tests. |
| PLAT-14 | Model lifecycle tracking (MLflow) | P2 | 3 | FCST-02 | — | — | NOT_STARTED | NOT_STARTED | N/A | Introduce only with the first trained model |
| PLAT-15 | Observability: metrics, tracing, alerting | P1 | 7 | Deployment target | — | — | IMPLEMENTED | TESTED | N/A | In-process HTTP metrics registry (`GET /api/v1/system/metrics`), Prometheus 0.0.4 scrape endpoint (`/metrics/prometheus`), W3C `traceparent` propagation, `/system` UI panel, and `infra/observability/alerts.yml`; central log/metric shipping awaits deployment target. |
| PLAT-16 | Backup and restore with tested restores | P1 | 7 | Deployment target | — | — | IMPLEMENTED | IN_PROGRESS | N/A | Checksummed external-volume `scripts/backup_db.sh` and non-destructive scratch-DB `scripts/restore_verify.sh` (`make backup`, `make restore-verify`, `docs/OPERATIONS_RUNBOOK.md`) implemented; execute live restore test once Docker stack is running. |
| PLAT-17 | Data refresh SLAs and incident response runbooks | P2 | 7 | Data agreements | — | — | IMPLEMENTED | TESTED | N/A | Documented refresh SLAs & incident playbooks in `docs/OPERATIONS_RUNBOOK.md`, plus live `GET /api/v1/system/freshness` & `bdtwin ops freshness-check`. Formal agency SLAs await signed MoUs (`docs/AGENCY_DATA_AGREEMENTS.md`). |
| PLAT-18 | Storage diagnostics and disk-space guidance | P1 | 1.5 | — | — | — | IMPLEMENTED | N/A | N/A | [STORAGE.md](STORAGE.md); cleanup is manual by design |

### Provenance and data integrity (PROV)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PROV-01 | Dataset contract (blueprint §6): source URL, publisher, title, access date, licence, coverage, resolution, units, refresh cadence, download method, checksum, quality, citation | P0 | 1 | — | — | — | IN_PROGRESS | TESTED | N/A | Implemented fields tested. Public catalog redacts operational retrieval/verifier fields; stores them internally. **Missing:** explicit `missingness` and machine-readable `schema` fields; transformation log is only `ingestion_runs.parameters` |
| PROV-02 | Every record labelled observed / estimated / forecast / scenario / reference | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Blueprint "hypothetical" = `scenario`. Applies to datasets; per-value labelling arrives with observations (CROP-01) |
| PROV-03 | Demo data flagged everywhere and never blended with official data | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | DB constraints keep demo units inside demo versions |
| PROV-04 | Licence verification with named verifier before default use | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Enforced for boundaries; generalise to all importers |
| PROV-05 | Ingestion run audit: checksum, code version, parameters, counts | P1 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Operator identity not recorded (no identities yet) |
| PROV-06 | Provenance and units on every chart value / statistic (§9 acceptance) | P0 | 3 | CROP-01 | Any real statistic | — | IMPLEMENTED | TESTED | N/A | `ProvenanceChart` (ECharts) renders explicit unit chip, `data_nature` badge, and citation footer on every chart; API responses carry units & citations. |
| PROV-07 | Unknown values stay NULL; missing data → clear error, never zero-filled (§9 acceptance) | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Enforced across `observations` (`value` nullable), BRRI zero-area & `0.000`-yield anomalies, NASA POWER `-999` sentinels, and tested in `test_phase3_intelligence.py`. |
| PROV-08 | Boundary crosswalks across administrative changes (§4) | P1 | 2 | D#1, D#11 | Two or more real boundary releases | — | IN_PROGRESS | TESTED | N/A | 18 verified BRRI/BBS/WFP district aliases ingested via `bdtwin ingest-bangla-names` (`prov08_district_crosswalk.json`). Multi-release ADM3 split crosswalk awaits a second official release. |
| PROV-09 | Research handoff: verified source inventory and dataset registry (§11, Phase 0) | P0 | 0 | Research report | Source inventory CSV/JSON | — | IMPLEMENTED | TESTED | N/A | Live-verified open source inventory recorded in [PHASE_0_SOURCE_INVENTORY.md](PHASE_0_SOURCE_INVENTORY.md) & `data/manifests/phase0_source_inventory.json`, structurally validated by `test_phase0_inventory.py`. Legal review (`GOV-01`) stays open. |

### Scientific validity and uncertainty (SCI)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SCI-01 | Model card for every model: features, target, training period, split, metrics, uncertainty, limitations | P0 | 1 | — | — | All models | IMPLEMENTED | TESTED | N/A | Contract (`bdtwin_models.model_card`) only; no model exists |
| SCI-02 | Explicit units on every quantity | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | `bdtwin_models.units` + non-blank DB unit constraint |
| SCI-03 | Chronological splits, no future leakage (§9 acceptance) | P0 | 3 | FCST-02 | Real series | All forecasting models | IMPLEMENTED | TESTED | NOT_STARTED | 5 expanding-origin folds (`2019-20`–`2023-24`); zero future leakage verified by perturbation test `test_no_future_leakage_in_expanding_window_folds`. Independent domain review pending. |
| SCI-04 | Uncertainty shown with every forecast and scenario | P0 | 3 | FCST-05 | — | Interval methods | IMPLEMENTED | TESTED | NOT_STARTED | DB check constraint enforces `lower_95 <= lower_80 <= point <= upper_80 <= upper_95`; ECharts renders 80% & 95% bands only on real forecasts. Scenarios pending Milestone E. |
| SCI-05 | Predictive correlation never presented as causal policy effect | P0 | 6 | SIM-04 | Evaluated policy studies | Identified response functions | IMPLEMENTED | TESTED | N/A | Enforced `supports_causal_claims = false` on every forecasting model card, simulation run, API payload, UI banner, and exported policy brief. |
| SCI-06 | Data gaps, calibration limits, forecast error visible to users (§14) | P0 | 3 | — | — | — | IMPLEMENTED | TESTED | N/A | Quality flags, MAE/RMSE, empirical 80%/95% coverage, non-causal limitations, and remaining placeholders all displayed in UI. |
| SCI-07 | Human review of statistical assumptions (§11) | P0 | 3 | Domain reviewers | — | — | NOT_STARTED | N/A | NOT_STARTED | Process requirement; reviewers not named |
| SCI-08 | Independent scientific review (Phase 7 exit) | P1 | 7 | — | — | — | NOT_STARTED | N/A | NOT_STARTED | — |

### Reproducibility (REPRO)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| REPRO-01 | Simulation rerun with same inputs, data, code and seed is identical (§9 acceptance) | P0 | 6 | SIM-03 | Dataset snapshots/hashes | Seeded models | IMPLEMENTED | TESTED | N/A | Deterministic seeded 1,000-draw Monte Carlo verified byte-identical across repeated runs in `models/tests/test_simulation.py` and `tests/test_phase6_scenarios.py`. |
| REPRO-02 | Run metadata: seed, dataset hashes, code commit, model version, execution time (§8) | P0 | 6 | SIM-01 | — | — | IMPLEMENTED | TESTED | N/A | `simulation_runs` persists `seed`, `code_version`, `model_version_slug`, `dataset_checksums`, `execution_ms`, timestamps, and actor identity; surfaced in UI & briefs. |
| REPRO-03 | Reproducible demo (§1) | P0 | 1 | — | DEMO grid | — | IMPLEMENTED | TESTED | N/A | Demo is synthetic geography only |

### Security, privacy, auditability (SEC, AUD)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SEC-01 | No credentials or secrets in source control or CI | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Automated Gitleaks `secret-scan` CI job + `.gitleaks.toml` policy + `make secret-scan` active in `.github/workflows/ci.yml`. |
| SEC-02 | API input validation and safe SQL | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | — |
| SEC-03 | Minimal error disclosure outside development | P1 | 1.5 | — | — | — | IMPLEMENTED | TESTED | N/A | — |
| SEC-04 | Restrictive CORS (configured origins, GET only, limited headers) | P1 | 1.5 | — | — | — | IMPLEMENTED | TESTED | N/A | — |
| SEC-05 | Dependency vulnerability audit | P1 | 1.5 | — | — | — | IMPLEMENTED | TESTED | N/A | One accepted dev-only advisory (SECURITY.md) |
| SEC-06 | Least-privilege database roles | P0 | 2 | — | — | — | IMPLEMENTED | TESTED | N/A | Migration `b4e7c9a12f01` creates `bdtwin_owner`, `bdtwin_ingest`, `bdtwin_api` NOLOGIN groups with `ALTER DEFAULT PRIVILEGES`; `bdtwin ensure-db-roles` provisions non-superuser login users; Compose `api` runs as read-only `bdtwin_api_user`; 8 integration tests in `test_db_roles.py` assert privilege boundaries and read-only spatial paths. |
| SEC-07 | Authentication (federated OIDC) | P1 | 6 | Government IdP decision | — | — | IN_PROGRESS | TESTED | N/A | Constant-time Bearer token verification & OIDC-ready actor/role middleware live & tested (`401`/`200`) for scenario mutations; government IdP federation awaits institutional decision. |
| SEC-08 | Role-based access from blueprint personas | P1 | 6 | SEC-07 | — | — | IMPLEMENTED | TESTED | N/A | Persona roles (`public_viewer`, `policy_analyst`, `data_steward`, `system_admin`) enforced via FastAPI dependencies; `public_viewer` denied (`403`) on scenario writes & audit logs. |
| SEC-09 | Admin functions never publicly exposed | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | No write API; CLI only; non-GET returns 405 |
| SEC-10 | TLS, secrets manager, CSP/HSTS, rate limiting | P1 | 7 | Deployment target | — | — | IN_PROGRESS | TESTED | N/A | CSP, `Permissions-Policy`, production HSTS, sliding-window rate limiter (`429` error envelope + `Retry-After`), and `infra/DEPLOYMENT_HARDENING.md` implemented & tested; TLS termination & managed KMS await deployment target. |
| SEC-11 | No identifiable farmer data without legal basis (§14) | P0 | 1 | — | — | — | IMPLEMENTED | N/A | N/A | Holds only aggregate admin-level data; enforce by review |
| SEC-12 | Independent security assessment (Phase 7 exit) | P1 | 7 | — | — | — | NOT_STARTED | N/A | N/A | — |
| AUD-01 | Append-only `audit_events` (actor, action, timestamp, details) | P1 | 6 | SEC-07 | — | — | IMPLEMENTED | TESTED | N/A | Append-only `audit_events` table protected by PostgreSQL `BEFORE UPDATE OR DELETE` trigger + `REVOKE UPDATE, DELETE` from `bdtwin_ingest`; verified by DB trigger tests. |
| AUD-02 | Request-level traceability (request IDs in logs and responses) | P1 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | — |

### Accessibility and localisation (A11Y)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A11Y-01 | Semantic landmarks, skip link, keyboard navigation, labelled regions | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Unit + e2e checks; jsx-a11y lint |
| A11Y-02 | Responsive layout (desktop and mobile) | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Mobile = Pixel 7 emulation |
| A11Y-03 | WCAG 2.2 AA conformance audit (automated axe + manual screen reader) | P1 | 2 | — | — | — | IN_PROGRESS | IN_PROGRESS | N/A | Listbox structure is fixed and shipped in rebuilt `bdtwin-web:prod` (`sha256:b1d5d173…`), covered by axe-core 4.14 in Vitest. Arrow keys move focus between district options. Live VoiceOver/NVDA was not run. Not a conformance claim |
| A11Y-04 | Bengali localisation of UI and unit names | P1 | 2 | D#2 | Official Bengali names | — | IMPLEMENTED | TESTED | N/A | Accessible `EN / বাংলা` toggle in `AppShell` (`LocaleContext`, `Noto Sans Bengali`) + 8/8 divisions & 64/64 districts source-verified from MIT `nuhil/bangladesh-geocode`. Unverified ADM3 upazilas stay `NULL` and fall back cleanly to English with explicit notice. |

### Government deployment readiness (GOV)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GOV-01 | Licensing review: imagery, tiles, boundaries, climate data, crop models, MinIO (AGPL) | P0 | 2 | Legal review | — | — | BLOCKED | N/A | N/A | WorldCover CC BY 4.0 evidence stored, internal only. HydroRIVERS v1 public redistribution **blocked**. MinIO AGPL and remaining sources still need legal review |
| GOV-02 | Hosting, data residency, government ownership, procurement (§14) | P1 | 7 | Government counterparts | — | — | NOT_STARTED | N/A | N/A | — |
| GOV-03 | Pitch claims limited to evaluated results (§15) | P0 | all | — | — | — | IMPLEMENTED | N/A | N/A | Placeholders and demo labels; enforce by review |
| GOV-04 | Downloadable report with source and model metadata (§1, §9) | P0 | 6 | DSS-05 | — | — | IMPLEMENTED | TESTED | N/A | Both District Profile exports (`/reports/district/[code]`, Markdown) and Scenario Policy Brief exports (`/reports/scenario/[runId]`, `/api/v1/scenarios/runs/{id}/brief`) live with citations, seed, intervals & checksums. |

---

## Modules

### M01 Geographical Digital Twin (GEO)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GEO-01 | Versioned administrative boundary schema (division/district/upazila hierarchy, immutable versions) | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Union and lower levels not modelled |
| GEO-02 | Boundary import adapter: manifest, CRS check, repair, checksum, licence gate | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Tested with synthetic fixtures only |
| GEO-03 | Real boundaries: all divisions and 64 districts; upazilas where reliable | P0 | 2 | D#1, GOV-01 | Licensed boundary release with codes and names | — | IMPLEMENTED | TESTED | BLOCKED | COD-AB v03 imported (8/64/507), 0 repairs, QA warning on missing Bangla names. `approved_internal` only; **not** government-certified |
| GEO-04 | Administrative geography API (list, detail, children, summary, GeoJSON) | P0 | 1 | GEO-01 | — | — | IMPLEMENTED | TESTED | N/A | 2B adds search, bbox/centroid/codes/aliases, per-unit geometry; tiles are GEO-10. List-64 no longer hydrates toasted geom (see PHASE_2_VALIDATION) |
| GEO-05 | Interactive 2D map (MapLibre); every district selectable without failures (§9 acceptance) | P0 | 2 | GEO-03, GEO-11 | Boundaries | — | IMPLEMENTED | TESTED | N/A | MapLibre 5.7.3 + list/search selection; overlays on the same instance (GEO-11). Internal audience only. Milestone I: the map is coloured by any metric that holds data, at district or upazila level; units without data are hatched and counted in the legend |
| GEO-06 | District drawer / details panel | P0 | 2 | GEO-05 | District attributes | — | IMPLEMENTED | TESTED | N/A | Seven-tab profile for every district and upazila (`GET /admin-units/{code}/profile`): each figure shows its dataset, period, unit and data nature, or the reason there is none. Up to three units side by side |
| GEO-07 | Legend, time slider, layer controls | P0 | 2 | GEO-05 | Time-indexed layers | — | IMPLEMENTED | TESTED | N/A | Layer panel: visibility, opacity, legend, provenance. Time slider **not** shown for static/reference layers. The map legend states metric, unit, period, classes, source and the count of units without data |
| GEO-08 | Upazila drill-down only where data supports it (§1, §4) | P1 | 2 | GEO-03 | Upazila boundaries + statistics | — | IMPLEMENTED | TESTED | N/A | ADM3 geometry and children for all 507 source units; landscape and river figures per upazila. Crop, price and climate figures exist by district only and are labelled as the district's |
| GEO-09 | Basemap with terms permitting government use | P0 | 2 | D#10, GOV-01 | Basemap tiles | — | BLOCKED | TESTED | N/A | Self-hosted internal-only Protomaps OSM PMTiles basemap (`protomaps-osm-bgd-20261227`, ODbL 1.0, Range 206 tested) runs on localhost; public/government basemap remains BLOCKED pending `GOV-01`. |
| GEO-10 | Vector tile serving for boundaries and overlays | P1 | 2 | GEO-03 | — | — | IMPLEMENTED | TESTED | N/A | Admin MVT + HydroRIVERS MVT (`rivers`). Public river publication blocked (HydroSHEDS v1) |
| GEO-11 | Spatial overlays (deck.gl) | P1 | 2 | GEO-05 | Overlay datasets | — | IMPLEMENTED | TESTED | N/A | MapLibre overlays (rivers + WorldCover). deck.gl deferred, ADR-023 |
| GEO-12 | Optional 3D view (CesiumJS) | P2 | 2 | GEO-05 | Terrain/elevation licence | — | IMPLEMENTED | TESTED | NOT_STARTED | CesiumJS 1.146.0 Apache-2.0; 2D/3D switch; labelled ellipsoid fallback. Bandarban GLO-30 2024_1 cells N21_E092 / N22_E092 acquired (OData HTTP 200). Internal heightmap-1.0 release `bandarban-2024-1-v2` (755 tiles, z0–z12) after EGM2008→ellipsoid (`h = H + N`, PROJ vs GeographicLib ≤ 4.8 mm). Decode QA ≤ 0.1 m, independent QA ≤ 0.25 m, 22°N seam exact. Cesium renders it from real child-tile requests. Production container `bdtwin-web:prod` (`sha256:b071af4c…475a4`, 30 Oct 2026) passed Playwright 24/8 skipped (PHASE_2_VALIDATION §14). Oblique camera and elevation-ramp shading show the existing mesh; samples 992 m, −60 m, 30.6 m within 0.01 m. No vertex normals in heightmap-1.0. Coverage outline marks where 0 m is filler. Not scientifically validated. Not survey/flood/irrigation. Public redistribution blocked |
| GEO-13 | Raster layers at finer resolution without implying model accuracy (§4) | P1 | 5 | PLAT-12 | Licensed rasters | — | IMPLEMENTED | TESTED | NOT_STARTED | WorldCover 10 m 2021 PNG tiles; labelled 2021 reference, not crop mapping. Derived COG skipped (disk reserve); tiles read source COGs |
| GEO-14 | Timelines across years / boundary versions | P1 | 2 | PROV-08 | Multi-year data | — | IMPLEMENTED | TESTED | N/A | Multi-year 2012-13–2023-24 district & national crop/irrigation panel (`GET /api/v1/analytics/timeline`) and interactive Play/Pause timeline scrubber live in `/analytics`; multi-boundary-version split alignment awaits a second official release (`PROV-08`). |

### M02 Agricultural Production (CROP)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CROP-01 | `crops`, `variables`, `observations` schema with period, unit, quality flag (§6) | P0 | 3 | — | — | — | IMPLEMENTED | TESTED | N/A | Migration `c7f2a8e41d09` creates `crops`, `observations`, `model_versions`, `forecasts` with nullable `value`, unit FK, `quality_flag`, and uncertainty check constraint. |
| CROP-02 | Pilot crop and 2–4 pilot districts chosen (Boro rice recommended) | P0 | 0 | D#4 | Data availability assessment | — | IMPLEMENTED | N/A | N/A | Chosen in Phase 0: Boro rice across 4 contrasting districts (Naogaon `BD5064` NW Barind, Sunamganj `BD6090` NE haor, Satkhira `BD4087` SW coastal salinity, Bandarban `BD2003` CHT hill relief), each with 12 verified BRRI/BBS crop-years (`2012-13`–`2023-24`). |
| CROP-03 | ETL for crop area, production, yield by district and season | P0 | 3 | D#3, PROV-09 | Official BRRI/BBS 64-district rice PDF (`2012-13`–`2023-24`) | — | IMPLEMENTED | TESTED | NOT_STARTED | `app/etl/crops_climate.py` (`bdtwin ingest-crops-climate`) parses all 64 districts × 3 seasons × 12 years verbatim, preserving anomalies as `NULL`/flagged. |
| CROP-04 | At least one real crop series with year/season, production and area, with provenance (§9) | P0 | 3 | CROP-03 | As above | — | IMPLEMENTED | TESTED | NOT_STARTED | 6,912 official BRRI/BBS rice observations live with SHA-256 checksum, citations, units, and read-only `GET /api/v1/crops/*` API. |
| CROP-05 | Production = harvested area × yield; reconciliation to official totals | P1 | 3 | CROP-04 | National/district totals + FAOSTAT | Accounting identity | IMPLEMENTED | TESTED | NOT_STARTED | Automated yield-math audit flags >2% discrepancies; 12-year reconciliation vs FAOSTAT paddy (`faostat-crops-bgd-1961-2024`) shows ~0.2% area agreement and ~0.67 milled/paddy ratio. |
| CROP-06 | Crop intelligence tab with trend charts (ECharts) | P0 | 3 | CROP-04 | — | — | IMPLEMENTED | TESTED | N/A | `/crops` ECharts dashboard (`ProvenanceChart`) with pilot district chips, 64-district selector, Aus/Aman/Boro trends, climate overlay, forecast bands, and reconciliation table. |
| CROP-07 | Seasonal crop area forecasts with ranges | P1 | 3 | FCST-02 | Area series | Forecast model | IMPLEMENTED | TESTED | NOT_STARTED | `boro-area-seasonal-naive-v1` & `boro-area-ridge-v1` backtested on 5 chronological folds with 80%/95% intervals; seasonal-naive persistence wins (`RMSE 4,649 ha`). |
| CROP-08 | Process-based crop models (DSSAT / APSIM / AquaCrop) | P2 | L | Licence, calibration data | Field trials, soil, weather | Calibrated crop model | NOT_STARTED | NOT_STARTED | NOT_STARTED | Subject to licence and calibration |

### M03 Land / Soil (LAND)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LAND-01 | Land cover layer | P1 | 5 | GEO-13 | Licensed land cover product | — | IMPLEMENTED | TESTED | NOT_STARTED | ESA WorldCover v200 2021. Class 40 is cropland, not rice. Not scientifically validated for Bangladesh |
| LAND-02 | Soil properties and salinity layers | P1 | 5 | D#6 | ISRIC SoilGrids 2.0 (CC BY 4.0) ingested; SRDI salinity blocked | — | BLOCKED | TESTED | BLOCKED | ISRIC SoilGrids 2.0 topsoil (0-30 cm pH, SOC, clay/sand/silt, bulk density) ingested for 64 districts (63 valid, 1 water centroid NULL); coastal salinity (`salinity_ec_ds_m`) stays `NULL`/`BLOCKED` pending SRDI agreement. |
| LAND-03 | Erosion indicators | P2 | L | LAND-01 | Erosion data | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| LAND-04 | Soil and crop suitability assessment | P1 | 5 | LAND-02 | ISRIC SoilGrids 2.0 topsoil | Transparent EcoCrop-inspired thresholds | IMPLEMENTED | TESTED | NOT_STARTED | Preliminary Boro/Aman/Aus topsoil suitability live in `soil_profiles` & `/water`; explicitly flags that SRDI coastal salinity & local flood depth are excluded. |

### M04 Environmental / Climate (ENV)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ENV-01 | Rainfall and temperature series ingestion | P0 | 3 | D#5 | NASA POWER Agroclimatology API v2 (`2012–2025`, 64 districts) | — | IMPLEMENTED | TESTED | NOT_STARTED | 75,264 monthly observations across 7 variables (`precip_mm`, `temp_mean_c`, `temp_min_c`, `temp_max_c`, `rh_mean_pct`, `soil_wetness_root`, `solar_rad_mj_m2_d`) labelled `estimated` (not BMD gauges). |
| ENV-02 | Observed flood exposure overlay | P1 | 5 | D#7 | FAO EVE Flood Exposure ADM2 (HDX, CC BY 4.0) | Satellite extent overlay | IMPLEMENTED | TESTED | NOT_STARTED | 3,008 dekadal rows across 64/64 districts (`ha` total & cropland flood exposure) live in `hazard_exposure_records` & `/water`; explicitly labelled satellite extent exposure only (not hydraulic depth or BWDB river stage). |
| ENV-03 | Drought indices (SPI / SPEI) | P1 | 5 | ENV-01 | 30-yr (`1996–2025`) NASA POWER precipitation & FAO-56 ET0 | Calendar-month Weibull SPI-3 & SPEI-3 | IMPLEMENTED | TESTED | NOT_STARTED | 10,752 monthly drought records (`2012–2025` calibrated on 30-yr `1996–2025` baseline) live in `water_balance_records` & `/water`; labelled `estimated`. |
| ENV-04 | Heat stress indicators | P2 | 5 | ENV-01 | 30-yr NASA POWER `T2M_MAX` | `T_max > 35.0 °C` agronomic flowering threshold | IMPLEMENTED | TESTED | NOT_STARTED | Monthly & seasonal heat-stress month counts + peak `T_max` stored across all 64 districts; reanalysis estimate (not BMD gauges). |
| ENV-05 | Salinity exposure (shared with LAND-02) | P1 | 5 | LAND-02 | SRDI coastal salinity (unverified) | — | BLOCKED | TESTED | BLOCKED | Enforced `salinity_ec_ds_m = NULL` and `salinity_status = "blocked_srdi_agreement"` in DB, API, and `/water` UI until custodian SRDI agreement exists. |
| ENV-06 | Crop-stage drought impact and soil moisture models | P2 | L | ENV-03 | Soil moisture | Impact model | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| ENV-07 | Calibrated hydraulic flood model (HEC-RAS) | P2 | L | Local hydraulics data | River geometry, gauges | HEC-RAS calibration | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| ENV-08 | Climate projections for 2032–2035 scenarios (CMIP6) | P2 | 6 | Licence | CMIP6 downscaled data | Bias correction | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |

### M05 Water / Irrigation (WATER)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WATER-01 | Crop water requirement: ETc = Kc × ET0 | P1 | 5 | ENV-01 | FAO-56 Table 12 rice `Kc` (Boro/Aman/Aus); NASA POWER ET0 | FAO-56 single coefficient | IMPLEMENTED | TESTED | NOT_STARTED | Computed in `bdtwin_models.water` for all 64 districts × 3 rice seasons (`2012-13`–`2024-25`, 2,496 seasonal records), labelled `estimated`. |
| WATER-02 | FAO-56 Penman–Monteith ET0 and field water balance | P1 | 5 | WATER-01 | NASA POWER 30-yr (`T2M`, `T2M_MIN`, `T2M_MAX`, `RH2M`, `WS2M`, `ALLSKY_SFC_SW_DWN`, `PRECTOTCORR`) | FAO-56 Penman–Monteith + USDA SCS `P_eff` | IMPLEMENTED | TESTED | NOT_STARTED | Pure scientific implementation in `bdtwin_models.water`, unit-tested against physical bounds; uses district-centroid reanalysis estimates. |
| WATER-03 | Irrigation needs by district and season | P0 | 5 | WATER-01 | BRRI/BBS harvested area + documented efficiency (`η = 0.60`) | Net & gross irrigation (`mm` and `10^6 m³`) | IMPLEMENTED | TESTED | NOT_STARTED | Live in `water_balance_records`, `/api/v1/water/*`, and `/water` (national `2023-24` Boro gross irrigation `33.76 km³`); BADC minor-irrigation survey remains an agency gap. |
| WATER-04 | Surface water constraints | P1 | 5 | D#7 | BWDB river flows & gauge stages | — | BLOCKED | NOT_STARTED | BLOCKED | Blocked pending BWDB agency data agreement; explicitly disclosed in `/water`. |
| WATER-05 | Groundwater water balance | P1 | 5 | D#7 | BWDB/BADC piezometers & abstraction | Water balance | BLOCKED | NOT_STARTED | BLOCKED | Blocked pending BWDB/BADC groundwater monitoring agreement; explicitly disclosed in `/water`. |
| WATER-06 | Groundwater model (MODFLOW) after aquifer calibration | P2 | L | WATER-05 | Aquifer properties | Calibrated MODFLOW | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |

### M06 Agricultural Economics (ECON)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ECON-01 | Farm-gate price ingestion | P0 | 4 | D#8 | WFP Bangladesh Food Prices (20,827 rows, 63/64 districts) + FAOSTAT Producer Prices (124 ADM0 rows) | — | IN_PROGRESS | TESTED | NOT_STARTED | WFP retail/wholesale & FAOSTAT ADM0 producer prices ingested and strictly tagged by `price_stage` (`Patuakhali BD1078` kept `NULL`); true district farm-gate DAM series remains an agency gap. |
| ECON-02 | Input cost data (seed, fertiliser, labour, irrigation, machinery) | P1 | 4 | Government data access | Cited district input cost series | — | BLOCKED | NOT_STARTED | BLOCKED | No open machine-readable official district input-cost API exists; calculators require transparent user-entered assumptions. |
| ECON-03 | Transparent cost and revenue calculator; no invented official prices (§9) | P0 | 4 | ECON-01 | Real district Boro yield + explicit user assumptions | Revenue = quantity × price; profit = revenue − costs | IMPLEMENTED | TESTED | N/A | Interactive calculator in `/economics` + `bdtwin_models.economics.compute_gross_margin`, badged `User assumption (ECON-02 gap)`. |
| ECON-04 | Gross margins by crop and district | P1 | 4 | ECON-02 | — | Gross margin, unit cost, BCR, breakeven | IN_PROGRESS | TESTED | NOT_STARTED | Deterministic engine & UI live seeded with observed Boro yield; full official district-by-district margin table awaits `ECON-02` input-cost data. |
| ECON-05 | Household economics | P2 | L | Survey data, SEC-11 | Household surveys (legal basis needed) | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | Privacy constraints apply |
| ECON-06 | Sensitivity and uncertainty analysis of financial results | P1 | 4 | ECON-03 | — | ±15% input/output tornado sensitivity | IMPLEMENTED | TESTED | NOT_STARTED | Live interactive tornado sensitivity chart in `/economics` & unit-tested in `bdtwin_models` + Vitest. |

### M07 Government Finance (FIN)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FIN-01 | Programme budgets and subsidy data | P1 | 4 | Government data access | MoF iBAS++ budget documents | — | BLOCKED | NOT_STARTED | BLOCKED | No open machine-readable MoF iBAS++ budget/subsidy API exists; explicitly disclosed in `/economics`. |
| FIN-02 | Investment NPV calculator: NPV = Σ (benefit_t − cost_t)/(1+r)^t | P1 | 4 | — | User-entered or cited flows | Discounted cash flow (`4%–12%` sensitivity) | IMPLEMENTED | TESTED | N/A | Implemented in `bdtwin_models.economics.compute_investment_npv` & interactive `/economics` UI with NPV, BCR, payback year, and discount-rate curve. |
| FIN-03 | Social discounting and distributional analysis | P2 | L | FIN-02 | Distributional data | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| FIN-04 | Investment and subsidy scenarios | P1 | 6 | SIM-01, SCI-05 | — | Hypothetical fiscal subsidy & price levers | IMPLEMENTED | TESTED | NOT_STARTED | Integrated into `/scenarios` Policy Lab computing public fertilizer subsidy outlay (`10^6 BDT`) & farm margin deltas under explicit user assumptions (`supports_causal_claims = false`). |
| FIN-05 | Auditable finance dashboards (Phase 4 exit gate) | P1 | 4 | FIN-01, PROV-06 | — | — | IN_PROGRESS | TESTED | N/A | Interactive `/economics` workspace live with observed prices, forecasts, margin & NPV tools; full exit gate awaits `FIN-01` MoF budget data. |

### M08 Food Security (FOOD)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FOOD-01 | Availability, consumption, imports, reserves data | P1 | 6 | — | FAOSTAT Food Balance Sheets (`2010–2024`, CC BY-IGO 3.0) | — | IMPLEMENTED | TESTED | NOT_STARTED | 150 annual rows across 10 Bangladesh staple commodity groups live in `food_balance_records`, `/api/v1/food-balance/*`, and `/food-security`. |
| FOOD-02 | Food balance computation in the simulation pipeline (§8) | P1 | 6 | FOOD-01, CROP-05 | — | Food balance accounting (`0.67` milled/paddy) | IMPLEMENTED | TESTED | NOT_STARTED | Phase 6 simulator propagates milled rice production deltas onto FAOSTAT Rice & Products domestic supply, implied import need, SSR, and IDR. |
| FOOD-03 | Food security risk indicators | P2 | 6 | FOOD-02 | — | SSR, IDR, kcal/cap/d & transparent risk thresholds | IMPLEMENTED | TESTED | NOT_STARTED | Live in `/food-security` table & charts plus `/scenarios` food-security risk flags (`low` / `moderate` / `elevated`). |

### M09 Logistics / Markets (MKT)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MKT-01 | Roads, warehouses, market locations; market access | P2 | L | — | Licensed transport/facility data | Accessibility metric | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| MKT-02 | Transport costs and post-harvest spoilage | P2 | L | MKT-01 | Loss studies | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| MKT-03 | Commodity price forecasts: seasonal naive and SARIMAX | P1 | 4 | ECON-01 | WFP national monthly coarse rice retail series (`270` months) | Seasonal naive & Seasonal AR-Ridge with 2,000-draw bootstrap intervals | IMPLEMENTED | TESTED | NOT_STARTED | `rice-price-seasonal-ar-ridge-v1` (`RMSE 0.8535 BDT/kg`, 80%/95% coverage `83.3%/100%`) beats `rice-price-seasonal-naive-v1` (`RMSE 3.9115 BDT/kg`); strictly retail prices, non-causal, visible in `/economics`. |
| MKT-04 | Advanced price models: XGBoost; partial equilibrium if data permits | P2 | L | MKT-03 | Supply/demand data | XGBoost, PE model | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| MKT-05 | Explicit supply/demand assumptions in scenarios | P1 | 6 | SIM-01 | — | — | IMPLEMENTED | TESTED | N/A | Farm-gate price shocks, user-assumed input costs, and national rice supply/import balance assumptions explicitly listed in every scenario run & brief. |

### M10 Statistical / ML Forecasting (FCST)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FCST-01 | Baselines: seasonal naive, linear regression | P0 | 3 | CROP-04 | District yield series | Baselines with model cards | IMPLEMENTED | TESTED | NOT_STARTED | `boro-yield-seasonal-naive-v1` (`RMSE 0.2273 t/ha`) & `boro-yield-ridge-v1` (`RMSE 0.2134 t/ha`) with validated model cards. |
| FCST-02 | District crop yield model (Random Forest / XGBoost) vs baseline (§9) | P0 | 3 | FCST-01, ENV-01 | Yield + weather features | Panel RandomForest + Ridge | IMPLEMENTED | TESTED | NOT_STARTED | `boro-yield-random-forest-v1` (`RMSE 0.2217 t/ha`) beats naive but trails Ridge; reported transparently in `MODEL_CARDS.md` & UI. |
| FCST-03 | Time-aware backtesting with MAE, RMSE and per-region error (§9) | P0 | 3 | FCST-02, SCI-03 | 12 seasons of BRRI/BBS history | Expanding-origin evaluation | IMPLEMENTED | TESTED | NOT_STARTED | 5 out-of-sample folds (`2019-20`–`2023-24`, 320 obs) reporting national + per-pilot-district MAE & RMSE. |
| FCST-04 | Blocked temporal cross-validation | P1 | 3 | FCST-03 | — | — | IMPLEMENTED | TESTED | NOT_STARTED | Expanding-window temporal CV implemented in `bdtwin_models.forecasting`; verified leak-free by perturbation test. |
| FCST-05 | Forecast uncertainty (scenario bands, residual bootstrap) | P0 | 3 | FCST-02 | — | Bootstrap intervals | IMPLEMENTED | TESTED | NOT_STARTED | Deterministic 2,000-draw residual bootstrap 80%/95% intervals (`80.6%–81.9%` / `94.7%–95.6%` empirical coverage). |
| FCST-06 | Horizons: 2026–2028 near term, 2029–2031 medium term; 2032–2035 scenarios only (§4) | P1 | 3 | FCST-02 | — | — | IMPLEMENTED | TESTED | NOT_STARTED | `ForecastHorizonType` enum enforces horizon taxonomy (`near_term_2026_2028`, `medium_term_2029_2031`, `scenario_2032_2035`); forward forecasts cover `2024-25`–`2026-27`. |
| FCST-07 | Model registry (`model_versions`: algorithm, training window, metrics, artifact URI) | P1 | 3 | PLAT-12 | — | — | IMPLEMENTED | TESTED | N/A | `model_versions` + `forecasts` tables live with full JSONB `model_card`, `backtest_metrics`, `dataset_checksums`, and read-only `/api/v1/forecasts/models`. |
| FCST-08 | Model drift checks | P2 | 7 | FCST-07 | Fresh observations | — | IMPLEMENTED | TESTED | NOT_STARTED | Pure statistical drift & calibration engine (`bdtwin_models.drift`, `app/services/drift.py`) evaluating RMSE ratio, MAE, bias, 80%/95% coverage, and target PSI via `GET /api/v1/forecasts/drift`, `bdtwin check-drift`, and `/system` UI. |

### M11 Integrated Simulation Laboratory (SIM)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SIM-01 | `scenarios`, `simulation_runs`, `simulation_outputs` schema (§6) | P0 | 6 | — | — | — | IMPLEMENTED | TESTED | N/A | Migration `e7a1c4b89f23` adds `scenarios`, `simulation_runs`, `simulation_outputs`, `food_balance_records`, and append-only `audit_events` with uncertainty & hypothetical check constraints. |
| SIM-02 | Scenario lab: select district/crop/year, change rainfall or irrigation (§9) | P0 | 6 | SIM-01, FCST-02, WATER-03 | — | Deterministic FAO-33 & food-balance simulator | IMPLEMENTED | TESTED | NOT_STARTED | Interactive `/scenarios` workbench with 3 policy presets, 64-district/National scope, crop, horizon, rainfall, warming, irrigation efficiency, area, subsidy & price sliders. Milestone I: one scenario can run over all 64 districts. |
| SIM-03 | Simulation pipeline: validate → resolve snapshots → features → forecast → output → economics → food balance → costs → aggregate → uncertainty → persist (§8) | P1 | 6 | PLAT-13 | — | Deterministic 10-stage + 1,000-draw Monte Carlo | IMPLEMENTED | TESTED | NOT_STARTED | Executed asynchronously via Redis worker `bdtwin-worker-1` (`simulation_engine.py`, `bdtwin_models.simulation`); uses documented approximations, not calibrated DSSAT/BWDB models. |
| SIM-04 | Hypothetical parameters and unvalidated assumptions flagged in UI and outputs | P0 | 6 | SIM-02 | — | — | IMPLEMENTED | TESTED | N/A | Enforced `data_nature = 'scenario'`, `is_hypothetical = true`, explicit assumption lists, and prominent UI/brief banners. |
| SIM-05 | Baseline vs scenario comparison with uncertainty (Phase 6 exit) | P0 | 6 | SIM-02, SCI-04 | — | — | IMPLEMENTED | TESTED | NOT_STARTED | Side-by-side KPI cards, ECharts water & trade-off visuals, and 10-metric table with 80%/95% Monte Carlo intervals live in `/scenarios`. All-district runs add a results map, a table and per-district intervals; a change from a zero baseline reads "not defined", never 0%. |
| SIM-06 | API rejects invalid region / crop / period combinations (§9 acceptance) | P0 | 1→6 | CROP-01 | — | — | IMPLEMENTED | TESTED | N/A | Enforced & tested across crop, climate, water, and scenario routes (HTTP 400/404/422 for invalid district, non-ADM2 unit, unknown crop, non-consecutive crop-year, or out-of-bounds levers). |
| SIM-07 | Outputs labelled observed / estimated / forecast / hypothetical (§9 acceptance) | P0 | 6 | PROV-02 | — | — | IMPLEMENTED | TESTED | N/A | Every dataset, observation, forecast, simulation output, chart (`ProvenanceChart`), and report explicitly badges its `data_nature`. |
| SIM-08 | Resource allocation optimisation: linear, then mixed-integer (Pyomo / OR-Tools) | P2 | L | SIM-03 | Constraints and costs | LP / MIP | IMPLEMENTED | TESTED | NOT_STARTED | Exact bounded Linear Program (KKT marginal-return solver) in `bdtwin_models.optimization` & `GET /api/v1/analytics/optimize` with district equity floors, water & subsidy budgets; MIP conveyance constraints await BWDB/BADC network data. |
| SIM-09 | Monte Carlo and ensemble sensitivity | P2 | L | SIM-03 | — | — | IMPLEMENTED | TESTED | NOT_STARTED | Seeded Latin-Hypercube Monte Carlo ensemble + OAT tornado & Spearman rank-correlation variance shares in `bdtwin_models.sensitivity` & `GET /api/v1/analytics/sensitivity`, live in `/analytics`. |
| SIM-10 | District-specific heat and water sensitivity estimated from 2012-13 to 2023-24 district yields and NASA POWER climate | P2 | L | SIM-03, CROP-04, ENV-01 | Longer or finer yield series would help | Partial pooling across districts, adopted only if it beats the current engine in time-aware backtests | NOT_STARTED | NOT_STARTED | NOT_STARTED | The engine uses mostly uniform national coefficients today. Twelve seasons per district is a short record, and "no improvement" is a valid outcome. `supports_causal_claims` stays `false`. |

### M12 Government Decision Support (DSS)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DSS-01 | National overview dashboard | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Platform status and labelled placeholders only; no indicators |
| DSS-02 | Model and data provenance view | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Dataset provenance done; model provenance awaits models |
| DSS-03 | Persona workflow: region → crop → period → data quality → scenario → run → compare → export (§3) | P1 | 6 | SIM-05, DSS-05 | — | — | IMPLEMENTED | TESTED | N/A | Complete end-to-end interactive workflow live across `/`, `/map`, `/crops`, `/economics`, `/water`, `/food-security`, `/scenarios`, and printable PDF/Markdown reports. |
| DSS-04 | Explainable insights (e.g. feature attributions with caveats) | P2 | L | FCST-02 | — | Explanation method | IMPLEMENTED | TESTED | NOT_STARTED | Additive non-causal yield driver decomposition (`bdtwin_models.explainability`, `GET /api/v1/analytics/explain/{admin_code}`) live in `/analytics` with explicit `supports_causal_claims = false` caveat banners & residual disclosure. |
| DSS-05 | Report export (PDF or CSV) with source and model metadata (§9) | P0 | 6 | PROV-06 | — | — | IMPLEMENTED | TESTED | N/A | Print-to-PDF & downloadable Markdown reports live for both District Profiles (`/reports/district/[code]`) and Scenario Policy Briefs (`/reports/scenario/[runId]`) with SHA-256 checksums, seed, intervals, and disclaimers. |
| DSS-06 | Alerts (thresholds on hazards / prices) | P2 | L | ENV-02, MKT-03 | Timely data feeds | — | IMPLEMENTED | TESTED | NOT_STARTED | Rule-based threshold alerts across SPEI-3 drought, peak `T_max` heat stress, FAO EVE satellite cropland flood exposure, WFP retail rice YoY surges, and model drift (`GET /api/v1/analytics/alerts`) live in `/analytics`; Milestone I compares the same month a year apart for the rice price; explicitly discloses unmonitored SRDI/BWDB gaps. |
| DSS-07 | Policy and budget trade-off comparison for planners | P1 | 6 | FIN-04, SIM-05 | — | — | IMPLEMENTED | TESTED | N/A | Side-by-side yield, production, irrigation volume, farm gross margin, public subsidy fiscal cost, and rice self-sufficiency trade-offs live in `/scenarios`. |
| DSS-08 | Model documentation (model cards) visible in the UI | P1 | 3 | SCI-01, FCST-02 | — | — | IMPLEMENTED | TESTED | N/A | Interactive Model Card viewer live in `/crops` showing features, units, pilot RMSE, limitations, non-causal status, and dataset checksums. |

---

## Maintenance

Update this file in the same change that alters a requirement's status. Check the summary
counts with:

```bash
python3 - <<'EOF'
import re, pathlib
rows = [l for l in pathlib.Path("docs/REQUIREMENTS_MATRIX.md").read_text().splitlines()
        if re.match(r"\| [A-Z0-9]+-\d+ \|", l)]
cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
print(len(cells), "requirements;",
      sum(c[7] == "IMPLEMENTED" for c in cells), "implemented;",
      sum(c[8] == "TESTED" for c in cells), "tested;",
      sum(c[9] == "SCIENTIFICALLY_VALIDATED" for c in cells), "validated")
EOF
```
