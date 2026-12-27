# Requirements matrix

**Authoritative tracker** for every capability in the blueprint
(`Bangladesh_Agricultural_Digital_Twin_Blueprint.pdf` v1.0, sections 1–16) and the agreed
programme scope (12 modules plus cross-cutting requirements). Last reviewed: 27 Dec 2026, Milestone B (Phase 0 Research Intake).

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

## Summary (Milestone B — Phase 0 Research Intake)

| | Requirements | Implemented | Tested | Scientifically validated |
| --- | --- | --- | --- | --- |
| Cross-cutting | 60 | 32 | 30 | 0 |
| Modules M01–M12 | 84 | 16 | 15 | 0 |
| **Total** | **144** | **48** | **45** | **0** |

"Implemented" counts rows whose implementation status is `IMPLEMENTED`. WorldCover and HydroRIVERS
are ingested as geographical context only. **No crop forecast, hydrological simulation, economic
model or policy optimiser is implemented.** Scientific validation remains `NOT_STARTED` / `BLOCKED`.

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
| PLAT-12 | Object storage for rasters, model artifacts, reports | P1 | 5 | — | — | — | IN_PROGRESS | NOT_STARTED | N/A | MinIO and bucket provisioned; no application code uses it; readiness check only |
| PLAT-13 | Background jobs for long simulations (Redis + RQ/Celery) | P1 | 6 | SIM-01 | — | — | NOT_STARTED | NOT_STARTED | N/A | Redis provisioned; no worker |
| PLAT-14 | Model lifecycle tracking (MLflow) | P2 | 3 | FCST-02 | — | — | NOT_STARTED | NOT_STARTED | N/A | Introduce only with the first trained model |
| PLAT-15 | Observability: metrics, tracing, alerting | P1 | 7 | Deployment target | — | — | NOT_STARTED | NOT_STARTED | N/A | Liveness/readiness endpoints exist |
| PLAT-16 | Backup and restore with tested restores | P1 | 7 | Deployment target | — | — | NOT_STARTED | NOT_STARTED | N/A | — |
| PLAT-17 | Data refresh SLAs and incident response runbooks | P2 | 7 | Data agreements | — | — | NOT_STARTED | NOT_STARTED | N/A | — |
| PLAT-18 | Storage diagnostics and disk-space guidance | P1 | 1.5 | — | — | — | IMPLEMENTED | N/A | N/A | [STORAGE.md](STORAGE.md); cleanup is manual by design |

### Provenance and data integrity (PROV)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PROV-01 | Dataset contract (blueprint §6): source URL, publisher, title, access date, licence, coverage, resolution, units, refresh cadence, download method, checksum, quality, citation | P0 | 1 | — | — | — | IN_PROGRESS | TESTED | N/A | Implemented fields tested. Public catalog redacts operational retrieval/verifier fields; stores them internally. **Missing:** explicit `missingness` and machine-readable `schema` fields; transformation log is only `ingestion_runs.parameters` |
| PROV-02 | Every record labelled observed / estimated / forecast / scenario / reference | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Blueprint "hypothetical" = `scenario`. Applies to datasets; per-value labelling arrives with observations (CROP-01) |
| PROV-03 | Demo data flagged everywhere and never blended with official data | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | DB constraints keep demo units inside demo versions |
| PROV-04 | Licence verification with named verifier before default use | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Enforced for boundaries; generalise to all importers |
| PROV-05 | Ingestion run audit: checksum, code version, parameters, counts | P1 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Operator identity not recorded (no identities yet) |
| PROV-06 | Provenance and units on every chart value / statistic (§9 acceptance) | P0 | 3 | CROP-01 | Any real statistic | — | NOT_STARTED | NOT_STARTED | N/A | No statistics served yet; catalog view shows dataset-level provenance |
| PROV-07 | Unknown values stay NULL; missing data → clear error, never zero-filled (§9 acceptance) | P0 | 1 | — | — | — | IN_PROGRESS | TESTED | N/A | True for current endpoints (nullable fields, 404s). Must be re-verified for observations and model outputs |
| PROV-08 | Boundary crosswalks across administrative changes (§4) | P1 | 2 | D#1, D#11 | Two or more real boundary releases | — | IN_PROGRESS | IN_PROGRESS | N/A | Crosswalk manifest & join audit completed in `data/manifests/prov08_district_crosswalk.json` (ADM2 unchanged since 1984; Mymensingh split 2015; 2 missing rice-panel aliases identified). DB alias migration lands in Milestone C. |
| PROV-09 | Research handoff: verified source inventory and dataset registry (§11, Phase 0) | P0 | 0 | Research report | Source inventory CSV/JSON | — | IMPLEMENTED | TESTED | N/A | Live-verified open source inventory recorded in [PHASE_0_SOURCE_INVENTORY.md](PHASE_0_SOURCE_INVENTORY.md) & `data/manifests/phase0_source_inventory.json`, structurally validated by `test_phase0_inventory.py`. Legal review (`GOV-01`) stays open. |

### Scientific validity and uncertainty (SCI)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SCI-01 | Model card for every model: features, target, training period, split, metrics, uncertainty, limitations | P0 | 1 | — | — | All models | IMPLEMENTED | TESTED | N/A | Contract (`bdtwin_models.model_card`) only; no model exists |
| SCI-02 | Explicit units on every quantity | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | `bdtwin_models.units` + non-blank DB unit constraint |
| SCI-03 | Chronological splits, no future leakage (§9 acceptance) | P0 | 3 | FCST-02 | Real series | All forecasting models | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| SCI-04 | Uncertainty shown with every forecast and scenario | P0 | 3 | FCST-05 | — | Interval methods | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| SCI-05 | Predictive correlation never presented as causal policy effect | P0 | 6 | SIM-04 | Evaluated policy studies | Identified response functions | NOT_STARTED | NOT_STARTED | NOT_STARTED | Principle documented (ASSUMPTIONS, README) |
| SCI-06 | Data gaps, calibration limits, forecast error visible to users (§14) | P0 | 3 | — | — | — | IN_PROGRESS | IN_PROGRESS | N/A | Placeholders and demo labels visible; no forecasts yet |
| SCI-07 | Human review of statistical assumptions (§11) | P0 | 3 | Domain reviewers | — | — | NOT_STARTED | N/A | NOT_STARTED | Process requirement; reviewers not named |
| SCI-08 | Independent scientific review (Phase 7 exit) | P1 | 7 | — | — | — | NOT_STARTED | N/A | NOT_STARTED | — |

### Reproducibility (REPRO)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| REPRO-01 | Simulation rerun with same inputs, data, code and seed is identical (§9 acceptance) | P0 | 6 | SIM-03 | Dataset snapshots/hashes | Seeded models | NOT_STARTED | NOT_STARTED | N/A | — |
| REPRO-02 | Run metadata: seed, dataset hashes, code commit, model version, execution time (§8) | P0 | 6 | SIM-01 | — | — | NOT_STARTED | NOT_STARTED | N/A | Ingestion runs already store checksum and code version |
| REPRO-03 | Reproducible demo (§1) | P0 | 1 | — | DEMO grid | — | IMPLEMENTED | TESTED | N/A | Demo is synthetic geography only |

### Security, privacy, auditability (SEC, AUD)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SEC-01 | No credentials or secrets in source control or CI | P0 | 1 | — | — | — | IMPLEMENTED | NOT_STARTED | N/A | Reviewed manually; no automated secret scanning yet (add gitleaks to CI) |
| SEC-02 | API input validation and safe SQL | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | — |
| SEC-03 | Minimal error disclosure outside development | P1 | 1.5 | — | — | — | IMPLEMENTED | TESTED | N/A | — |
| SEC-04 | Restrictive CORS (configured origins, GET only, limited headers) | P1 | 1.5 | — | — | — | IMPLEMENTED | TESTED | N/A | — |
| SEC-05 | Dependency vulnerability audit | P1 | 1.5 | — | — | — | IMPLEMENTED | TESTED | N/A | One accepted dev-only advisory (SECURITY.md) |
| SEC-06 | Least-privilege database roles | P0 | 2 | — | — | — | IMPLEMENTED | TESTED | N/A | Migration `b4e7c9a12f01` creates `bdtwin_owner`, `bdtwin_ingest`, `bdtwin_api` NOLOGIN groups with `ALTER DEFAULT PRIVILEGES`; `bdtwin ensure-db-roles` provisions non-superuser login users; Compose `api` runs as read-only `bdtwin_api_user`; 8 integration tests in `test_db_roles.py` assert privilege boundaries and read-only spatial paths. |
| SEC-07 | Authentication (federated OIDC) | P1 | 6 | Government IdP decision | — | — | NOT_STARTED | NOT_STARTED | N/A | Designed in SECURITY.md. Local-only optional Bearer (`INTERNAL_ACCESS_TOKEN`) is implemented for internal-audience routes; it is **not** OIDC and does not enable shared-network deployment |
| SEC-08 | Role-based access from blueprint personas | P1 | 6 | SEC-07 | — | — | NOT_STARTED | NOT_STARTED | N/A | Designed in SECURITY.md |
| SEC-09 | Admin functions never publicly exposed | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | No write API; CLI only; non-GET returns 405 |
| SEC-10 | TLS, secrets manager, CSP/HSTS, rate limiting | P1 | 7 | Deployment target | — | — | NOT_STARTED | NOT_STARTED | N/A | Basic security headers present |
| SEC-11 | No identifiable farmer data without legal basis (§14) | P0 | 1 | — | — | — | IMPLEMENTED | N/A | N/A | Holds only aggregate admin-level data; enforce by review |
| SEC-12 | Independent security assessment (Phase 7 exit) | P1 | 7 | — | — | — | NOT_STARTED | N/A | N/A | — |
| AUD-01 | Append-only `audit_events` (actor, action, timestamp, details) | P1 | 6 | SEC-07 | — | — | NOT_STARTED | NOT_STARTED | N/A | Designed in SECURITY.md |
| AUD-02 | Request-level traceability (request IDs in logs and responses) | P1 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | — |

### Accessibility and localisation (A11Y)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A11Y-01 | Semantic landmarks, skip link, keyboard navigation, labelled regions | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Unit + e2e checks; jsx-a11y lint |
| A11Y-02 | Responsive layout (desktop and mobile) | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Mobile = Pixel 7 emulation |
| A11Y-03 | WCAG 2.2 AA conformance audit (automated axe + manual screen reader) | P1 | 2 | — | — | — | IN_PROGRESS | IN_PROGRESS | N/A | Listbox structure is fixed and shipped in rebuilt `bdtwin-web:prod` (`sha256:b1d5d173…`), covered by axe-core 4.14 in Vitest. Arrow keys move focus between district options. Live VoiceOver/NVDA was not run. Not a conformance claim |
| A11Y-04 | Bengali localisation of UI and unit names | P1 | 2 | D#2 | Official Bengali names | — | IN_PROGRESS | NOT_STARTED | N/A | `name_bn` column exists; UI is English-only |

### Government deployment readiness (GOV)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GOV-01 | Licensing review: imagery, tiles, boundaries, climate data, crop models, MinIO (AGPL) | P0 | 2 | Legal review | — | — | BLOCKED | N/A | N/A | WorldCover CC BY 4.0 evidence stored, internal only. HydroRIVERS v1 public redistribution **blocked**. MinIO AGPL and remaining sources still need legal review |
| GOV-02 | Hosting, data residency, government ownership, procurement (§14) | P1 | 7 | Government counterparts | — | — | NOT_STARTED | N/A | N/A | — |
| GOV-03 | Pitch claims limited to evaluated results (§15) | P0 | all | — | — | — | IMPLEMENTED | N/A | N/A | Placeholders and demo labels; enforce by review |
| GOV-04 | Downloadable report with source and model metadata (§1, §9) | P0 | 6 | DSS-05 | — | — | NOT_STARTED | NOT_STARTED | N/A | See DSS-05 |

---

## Modules

### M01 Geographical Digital Twin (GEO)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GEO-01 | Versioned administrative boundary schema (division/district/upazila hierarchy, immutable versions) | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Union and lower levels not modelled |
| GEO-02 | Boundary import adapter: manifest, CRS check, repair, checksum, licence gate | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Tested with synthetic fixtures only |
| GEO-03 | Real boundaries: all divisions and 64 districts; upazilas where reliable | P0 | 2 | D#1, GOV-01 | Licensed boundary release with codes and names | — | IMPLEMENTED | TESTED | BLOCKED | COD-AB v03 imported (8/64/507), 0 repairs, QA warning on missing Bangla names. `approved_internal` only; **not** government-certified |
| GEO-04 | Administrative geography API (list, detail, children, summary, GeoJSON) | P0 | 1 | GEO-01 | — | — | IMPLEMENTED | TESTED | N/A | 2B adds search, bbox/centroid/codes/aliases, per-unit geometry; tiles are GEO-10. List-64 no longer hydrates toasted geom (see PHASE_2_VALIDATION) |
| GEO-05 | Interactive 2D map (MapLibre); every district selectable without failures (§9 acceptance) | P0 | 2 | GEO-03, GEO-11 | Boundaries | — | IMPLEMENTED | TESTED | N/A | MapLibre 5.7.3 + list/search selection; overlays on the same instance (GEO-11). Internal audience only |
| GEO-06 | District drawer / details panel | P0 | 2 | GEO-05 | District attributes | — | IMPLEMENTED | TESTED | N/A | Identity, codes, ADM3 children, provenance, licence. No invented agricultural statistics |
| GEO-07 | Legend, time slider, layer controls | P0 | 2 | GEO-05 | Time-indexed layers | — | IMPLEMENTED | TESTED | N/A | Layer panel: visibility, opacity, legend, provenance. Time slider **not** shown for static/reference layers. GEO-14 still open |
| GEO-08 | Upazila drill-down only where data supports it (§1, §4) | P1 | 2 | GEO-03 | Upazila boundaries + statistics | — | IMPLEMENTED | TESTED | N/A | ADM3 geometry and children for all 507 source units; no ADM3 statistics |
| GEO-09 | Basemap with terms permitting government use | P0 | 2 | D#10, GOV-01 | Basemap tiles | — | BLOCKED | NOT_STARTED | N/A | No approved basemap. Neutral background fallback is implemented so the admin map still ships |
| GEO-10 | Vector tile serving for boundaries and overlays | P1 | 2 | GEO-03 | — | — | IMPLEMENTED | TESTED | N/A | Admin MVT + HydroRIVERS MVT (`rivers`). Public river publication blocked (HydroSHEDS v1) |
| GEO-11 | Spatial overlays (deck.gl) | P1 | 2 | GEO-05 | Overlay datasets | — | IMPLEMENTED | TESTED | N/A | MapLibre overlays (rivers + WorldCover). deck.gl deferred, ADR-023 |
| GEO-12 | Optional 3D view (CesiumJS) | P2 | 2 | GEO-05 | Terrain/elevation licence | — | IMPLEMENTED | TESTED | NOT_STARTED | CesiumJS 1.146.0 Apache-2.0; 2D/3D switch; labelled ellipsoid fallback. Bandarban GLO-30 2024_1 cells N21_E092 / N22_E092 acquired (OData HTTP 200). Internal heightmap-1.0 release `bandarban-2024-1-v2` (755 tiles, z0–z12) after EGM2008→ellipsoid (`h = H + N`, PROJ vs GeographicLib ≤ 4.8 mm). Decode QA ≤ 0.1 m, independent QA ≤ 0.25 m, 22°N seam exact. Cesium renders it from real child-tile requests. Production container `bdtwin-web:prod` (`sha256:b071af4c…475a4`, 30 Oct 2026) passed Playwright 24/8 skipped (PHASE_2_VALIDATION §14). Oblique camera and elevation-ramp shading show the existing mesh; samples 992 m, −60 m, 30.6 m within 0.01 m. No vertex normals in heightmap-1.0. Coverage outline marks where 0 m is filler. Not scientifically validated. Not survey/flood/irrigation. Public redistribution blocked |
| GEO-13 | Raster layers at finer resolution without implying model accuracy (§4) | P1 | 5 | PLAT-12 | Licensed rasters | — | IMPLEMENTED | TESTED | NOT_STARTED | WorldCover 10 m 2021 PNG tiles; labelled 2021 reference, not crop mapping. Derived COG skipped (disk reserve); tiles read source COGs |
| GEO-14 | Timelines across years / boundary versions | P1 | 2 | PROV-08 | Multi-year data | — | NOT_STARTED | NOT_STARTED | N/A | — |

### M02 Agricultural Production (CROP)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CROP-01 | `crops`, `variables`, `observations` schema with period, unit, quality flag (§6) | P0 | 3 | — | — | — | NOT_STARTED | NOT_STARTED | N/A | — |
| CROP-02 | Pilot crop and 2–4 pilot districts chosen (Boro rice recommended) | P0 | 0 | D#4 | Data availability assessment | — | IMPLEMENTED | N/A | N/A | Chosen in Phase 0: Boro rice across 4 contrasting districts (Naogaon `BD5064` NW Barind, Sunamganj `BD6090` NE haor, Satkhira `BD4087` SW coastal salinity, Bandarban `BD2003` CHT hill relief), each with 9 verified crop-years (`2015-16`–`2023-24`). |
| CROP-03 | ETL for crop area, production, yield by district and season | P0 | 3 | D#3, PROV-09 | Audited BRRI/BBS 64-district rice panel (`10.17632/h94z4ftts2.1`, CC BY 4.0) | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | Verified open source identified in Phase 0; ETL builds in Milestone C. |
| CROP-04 | At least one real crop series with year/season, production and area, with provenance (§9) | P0 | 3 | CROP-03 | As above | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | Unblocked by Phase 0; ingested in Milestone C. |
| CROP-05 | Production = harvested area × yield; reconciliation to official totals | P1 | 3 | CROP-04 | National/district totals | Accounting identity | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| CROP-06 | Crop intelligence tab with trend charts (ECharts) | P0 | 3 | CROP-04 | — | — | NOT_STARTED | NOT_STARTED | N/A | Labelled placeholder page exists |
| CROP-07 | Seasonal crop area forecasts with ranges | P1 | 3 | FCST-02 | Area series | Forecast model | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| CROP-08 | Process-based crop models (DSSAT / APSIM / AquaCrop) | P2 | L | Licence, calibration data | Field trials, soil, weather | Calibrated crop model | NOT_STARTED | NOT_STARTED | NOT_STARTED | Subject to licence and calibration |

### M03 Land / Soil (LAND)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LAND-01 | Land cover layer | P1 | 5 | GEO-13 | Licensed land cover product | — | IMPLEMENTED | TESTED | NOT_STARTED | ESA WorldCover v200 2021. Class 40 is cropland, not rice. Not scientifically validated for Bangladesh |
| LAND-02 | Soil properties and salinity layers | P1 | 5 | D#6 | SRDI / BARC (unverified) | — | BLOCKED | NOT_STARTED | BLOCKED | — |
| LAND-03 | Erosion indicators | P2 | L | LAND-01 | Erosion data | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| LAND-04 | Soil and crop suitability assessment | P1 | 5 | LAND-02 | Soil + agro-climatic data | Suitability method with documented thresholds | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |

### M04 Environmental / Climate (ENV)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ENV-01 | Rainfall and temperature series ingestion | P0 | 3 | D#5 | NASA POWER daily (1981–2026) + CHIRPS v3 / ERA5-Land ADM2 (2015–2026) | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | Verified open sources in Phase 0; ingested in Milestone C for forecasting features and scenario inputs. |
| ENV-02 | Observed flood exposure overlay | P1 | 5 | D#7 | FAO EVE Flood Exposure ADM2 (HDX, CC BY 4.0) + HDX flood proxies | Overlay only | NOT_STARTED | NOT_STARTED | NOT_STARTED | Satellite flood exposure indicator verified in Phase 0; not hydraulic depth or FFWC river gauges. |
| ENV-03 | Drought indices (SPI / SPEI) | P1 | 5 | ENV-01 | Long precipitation (and PET) series | SPI/SPEI | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| ENV-04 | Heat stress indicators | P2 | 5 | ENV-01 | Temperature series | Documented thresholds | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| ENV-05 | Salinity exposure (shared with LAND-02) | P1 | 5 | LAND-02 | Salinity data | — | BLOCKED | NOT_STARTED | BLOCKED | — |
| ENV-06 | Crop-stage drought impact and soil moisture models | P2 | L | ENV-03 | Soil moisture | Impact model | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| ENV-07 | Calibrated hydraulic flood model (HEC-RAS) | P2 | L | Local hydraulics data | River geometry, gauges | HEC-RAS calibration | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| ENV-08 | Climate projections for 2032–2035 scenarios (CMIP6) | P2 | 6 | Licence | CMIP6 downscaled data | Bias correction | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |

### M05 Water / Irrigation (WATER)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WATER-01 | Crop water requirement: ETc = Kc × ET0 | P1 | 5 | ENV-01 | Kc by crop stage; ET0 inputs | FAO-56 single coefficient | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| WATER-02 | FAO-56 Penman–Monteith ET0 and field water balance | P1 | 5 | WATER-01 | Radiation, wind, humidity, soil | Penman–Monteith | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| WATER-03 | Irrigation needs by district and season | P0 | 5 | WATER-01 | Irrigated area | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | Needed for the MVP irrigation scenario |
| WATER-04 | Surface water constraints | P1 | 5 | D#7 | River flows | — | BLOCKED | NOT_STARTED | BLOCKED | — |
| WATER-05 | Groundwater water balance | P1 | 5 | — | Groundwater levels, abstraction | Water balance | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| WATER-06 | Groundwater model (MODFLOW) after aquifer calibration | P2 | L | WATER-05 | Aquifer properties | Calibrated MODFLOW | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |

### M06 Agricultural Economics (ECON)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ECON-01 | Farm-gate price ingestion | P0 | 4 | D#8 | WFP Bangladesh Food Prices (HDX CC BY-IGO, retail/wholesale, 63 districts) + FAOSTAT Producer Prices (ADM0) | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | Verified in Phase 0; WFP is retail/wholesale (must be labelled clearly, not farm-gate; Patuakhali `NULL`); FAOSTAT is national producer prices. |
| ECON-02 | Input cost data (seed, fertiliser, labour, irrigation, machinery) | P1 | 4 | — | Cited cost sources | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| ECON-03 | Transparent cost and revenue calculator; no invented official prices (§9) | P0 | 4 | ECON-01 | — | Revenue = quantity × price; profit = revenue − costs | NOT_STARTED | NOT_STARTED | N/A | Users may enter their own assumptions, clearly labelled |
| ECON-04 | Gross margins by crop and district | P1 | 4 | ECON-02 | — | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| ECON-05 | Household economics | P2 | L | Survey data, SEC-11 | Household surveys (legal basis needed) | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | Privacy constraints apply |
| ECON-06 | Sensitivity and uncertainty analysis of financial results | P1 | 4 | ECON-03 | — | Sensitivity analysis | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |

### M07 Government Finance (FIN)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FIN-01 | Programme budgets and subsidy data | P1 | 4 | Government data access | Budget documents | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| FIN-02 | Investment NPV calculator: NPV = Σ (benefit_t − cost_t)/(1+r)^t | P1 | 4 | — | User-entered or cited flows | Discounting | NOT_STARTED | NOT_STARTED | N/A | — |
| FIN-03 | Social discounting and distributional analysis | P2 | L | FIN-02 | Distributional data | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| FIN-04 | Investment and subsidy scenarios | P1 | 6 | SIM-01, SCI-05 | — | Identified response functions for causal claims | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| FIN-05 | Auditable finance dashboards (Phase 4 exit gate) | P1 | 4 | FIN-01, PROV-06 | — | — | NOT_STARTED | NOT_STARTED | N/A | — |

### M08 Food Security (FOOD)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FOOD-01 | Availability, consumption, imports, reserves data | P1 | 6 | — | Food balance sources (unidentified) | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | No candidate source in the gap list yet |
| FOOD-02 | Food balance computation in the simulation pipeline (§8) | P1 | 6 | FOOD-01, CROP-05 | — | Food balance accounting | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| FOOD-03 | Food security risk indicators | P2 | 6 | FOOD-02 | — | Documented indicator definitions | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |

### M09 Logistics / Markets (MKT)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MKT-01 | Roads, warehouses, market locations; market access | P2 | L | — | Licensed transport/facility data | Accessibility metric | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| MKT-02 | Transport costs and post-harvest spoilage | P2 | L | MKT-01 | Loss studies | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| MKT-03 | Commodity price forecasts: seasonal naive and SARIMAX | P1 | 4 | ECON-01 | Price series | Seasonal naive, SARIMAX | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| MKT-04 | Advanced price models: XGBoost; partial equilibrium if data permits | P2 | L | MKT-03 | Supply/demand data | XGBoost, PE model | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| MKT-05 | Explicit supply/demand assumptions in scenarios | P1 | 6 | SIM-01 | — | — | NOT_STARTED | NOT_STARTED | N/A | — |

### M10 Statistical / ML Forecasting (FCST)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FCST-01 | Baselines: seasonal naive, linear regression | P0 | 3 | CROP-04 | District yield series | Baselines with model cards | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| FCST-02 | District crop yield model (Random Forest / XGBoost) vs baseline (§9) | P0 | 3 | FCST-01, ENV-01 | Yield + weather features | XGBoost with model card | NOT_STARTED | NOT_STARTED | NOT_STARTED | Phase 3 exit gate |
| FCST-03 | Time-aware backtesting with MAE, RMSE and per-region error (§9) | P0 | 3 | FCST-02, SCI-03 | ≥ several seasons of history | Rolling-origin evaluation | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| FCST-04 | Blocked temporal cross-validation | P1 | 3 | FCST-03 | — | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| FCST-05 | Forecast uncertainty (scenario bands, residual bootstrap) | P0 | 3 | FCST-02 | — | Bootstrap intervals | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| FCST-06 | Horizons: 2026–2028 near term, 2029–2031 medium term; 2032–2035 scenarios only (§4) | P1 | 3 | FCST-02 | — | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | Long-term outputs must be labelled scenarios |
| FCST-07 | Model registry (`model_versions`: algorithm, training window, metrics, artifact URI) | P1 | 3 | PLAT-12 | — | — | NOT_STARTED | NOT_STARTED | N/A | — |
| FCST-08 | Model drift checks | P2 | 7 | FCST-07 | Fresh observations | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |

### M11 Integrated Simulation Laboratory (SIM)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SIM-01 | `scenarios`, `simulation_runs`, `simulation_outputs` schema (§6) | P0 | 6 | — | — | — | NOT_STARTED | NOT_STARTED | N/A | — |
| SIM-02 | Scenario lab: select district/crop/year, change rainfall or irrigation (§9) | P0 | 6 | SIM-01, FCST-02, WATER-03 | — | Scenario-capable models | NOT_STARTED | NOT_STARTED | NOT_STARTED | Labelled stub page exists |
| SIM-03 | Simulation pipeline: validate → resolve snapshots → features → forecast → output → economics → food balance → costs → aggregate → uncertainty → persist (§8) | P1 | 6 | PLAT-13 | — | All upstream models | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| SIM-04 | Hypothetical parameters and unvalidated assumptions flagged in UI and outputs | P0 | 6 | SIM-02 | — | — | NOT_STARTED | NOT_STARTED | N/A | — |
| SIM-05 | Baseline vs scenario comparison with uncertainty (Phase 6 exit) | P0 | 6 | SIM-02, SCI-04 | — | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| SIM-06 | API rejects invalid region / crop / period combinations (§9 acceptance) | P0 | 1→6 | CROP-01 | — | — | IN_PROGRESS | IN_PROGRESS | N/A | Region combinations (level/parent) enforced and tested; crop and period do not exist yet |
| SIM-07 | Outputs labelled observed / estimated / forecast / hypothetical (§9 acceptance) | P0 | 6 | PROV-02 | — | — | NOT_STARTED | NOT_STARTED | N/A | Labelling exists for datasets |
| SIM-08 | Resource allocation optimisation: linear, then mixed-integer (Pyomo / OR-Tools) | P2 | L | SIM-03 | Constraints and costs | LP / MIP | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| SIM-09 | Monte Carlo and ensemble sensitivity | P2 | L | SIM-03 | — | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |

### M12 Government Decision Support (DSS)

| ID | Feature | Pri | Phase | Depends on | Data requirements | Model requirements | Implementation | Test | Validation | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DSS-01 | National overview dashboard | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Platform status and labelled placeholders only; no indicators |
| DSS-02 | Model and data provenance view | P0 | 1 | — | — | — | IMPLEMENTED | TESTED | N/A | Dataset provenance done; model provenance awaits models |
| DSS-03 | Persona workflow: region → crop → period → data quality → scenario → run → compare → export (§3) | P1 | 6 | SIM-05, DSS-05 | — | — | NOT_STARTED | NOT_STARTED | N/A | — |
| DSS-04 | Explainable insights (e.g. feature attributions with caveats) | P2 | L | FCST-02 | — | Explanation method | NOT_STARTED | NOT_STARTED | NOT_STARTED | Must not imply causality |
| DSS-05 | Report export (PDF or CSV) with source and model metadata (§9) | P0 | 6 | PROV-06 | — | — | NOT_STARTED | NOT_STARTED | N/A | — |
| DSS-06 | Alerts (thresholds on hazards / prices) | P2 | L | ENV-02, MKT-03 | Timely data feeds | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| DSS-07 | Policy and budget trade-off comparison for planners | P1 | 6 | FIN-04, SIM-05 | — | — | NOT_STARTED | NOT_STARTED | NOT_STARTED | — |
| DSS-08 | Model documentation (model cards) visible in the UI | P1 | 3 | SCI-01, FCST-02 | — | — | NOT_STARTED | NOT_STARTED | N/A | — |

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
