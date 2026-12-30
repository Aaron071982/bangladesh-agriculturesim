# Roadmap

Estimates follow the blueprint and are illustrative, not commitments. Requirement-level status
lives in [REQUIREMENTS_MATRIX.md](REQUIREMENTS_MATRIX.md), which is authoritative. This page is
the phase overview.

```mermaid
flowchart LR
  P0[0 Research intake<br/>verify sources & licences] --> P2
  P1[1 Foundation] --> P15[1.5 Stabilisation]
  P15 --> P2[2 Geographical<br/>digital twin]
  P2 --> P3[3 Crop intelligence]
  P3 --> P4[4 Economic intelligence]
  P3 --> P5[5 Environment & water]
  P4 --> P6[6 Policy laboratory]
  P5 --> P6
  P6 --> P7[7 Pilot & readiness]
  P7 --> P8[Later · P2 analytics<br/>& national 3D terrain]
```

| Phase | Blueprint phase | Scope | Depends on | Exit gate | Status |
| --- | --- | --- | --- | --- | --- |
| 0 Research intake | 0 | Verify 10–20 priority datasets, boundary licence, pilot crop/districts | — | Dataset registry + risk assessment | **Done (Milestone B, 27 Dec 2026)** — [PHASE_0_SOURCE_INVENTORY.md](PHASE_0_SOURCE_INVENTORY.md), `CROP-02` pilot decided (Boro rice in 4 districts). |
| 1 Foundation | 1 (platform part) | Repo, DB, migrations, admin + catalog schemas, API, dashboard shell, tests, Compose | — | Tests green; docs set | **Done** |
| 1.5 Stabilisation | — | Storage diagnostics, deterministic e2e, ESLint, OpenAPI generation, CI, security review, requirements matrix | 1 | All checks green | **Done** |
| 2 Geographical digital twin (M01) | 1 (map part) | COD-AB boundaries, MapLibre 2D, district drawer, layers, vector tiles, self-hosted OSM PMTiles, CesiumJS 3D Bandarban pilot | Phase 0 #1 | All 64 districts selectable; provenance shown | **2A–2E implemented on localhost** (`bandarban-2024-1-v2`). Legal/basemap clearance (`GOV-01`, `GEO-09`) stays `BLOCKED`. Stage 2D-D national 3D terrain is an active side track. |
| 3 Crop intelligence (M02, M10) | 2 | `crops`, `observations`, BRRI/BBS rice + NASA POWER climate ETL, ECharts, chronological Boro yield/area forecasting + uncertainty + Bangla UI | Phase 0, 2 | Backtested district forecast with metrics & model card | **Done on localhost (Milestone C, 27 Dec 2026)** — 6,912 crop + 75,264 climate obs, 5 models, 2,560 forecasts. Independent review (`SCI-08`) pending. |
| 4 Economic intelligence (M06, M07, M09 prices) | 3 | WFP + FAOSTAT prices, `MKT-03` coarse rice price forecasts, Gross Margin ±15% & Investment NPV calculators | 3 | Auditable finance dashboards | **Done for open-data scope (Milestone D, 27 Dec 2026)** — `ECON-02` input costs & `FIN-01` MoF budgets tracked as agency gaps. |
| 5 Environment and water (M03, M04, M05) | 4 | 30-yr NASA POWER FAO-56 ET0 & irrigation, SPI-3/SPEI-3 drought, heat stress, FAO EVE floods, ISRIC SoilGrids 2.0 topsoil | 3 | Validated selected overlays | **Done for open-data scope (Milestone D, 27 Dec 2026)** — SRDI salinity & BWDB gauges/groundwater explicitly `BLOCKED`. |
| 6 Policy laboratory (M08, M11, M12) | 5 | FAOSTAT Food Balance Sheets, 10-stage FAO-33 + Monte Carlo simulator, Redis async worker, RBAC, append-only audit, PDF/Markdown policy briefs | 3–5 | Baseline vs scenario comparison with uncertainty; reproducible runs | **Done on localhost (Milestone E, 28 Dec 2026)** — 6/6 analytical modules live with `REPRO-01` reproducibility. |
| 7 Pilot & institutional readiness | 6 | Model drift monitoring (`FCST-08`), Prometheus observability (`PLAT-15`), MinIO artifacts (`PLAT-12`), backup/restore (`PLAT-16`), refresh SLAs & runbooks (`PLAT-17`), CI secret scanning (`SEC-01`), rate limiting/headers (`SEC-10`), agency & scientific validation packets | 6 | Operational readiness green; independent scientific, legal & security reviews initiated | **Engineering readiness done (Milestone F, 30 Dec 2026)**. Independent scientific peer review (`SCI-08`), legal clearance (`GOV-01`), security pen-test (`SEC-12`), and sovereign hosting (`GOV-02`) remain institutional gates. |
| Later (P2 & Side Tracks) | — | Explainable insights (`DSS-04`), hazard/price alerts (`DSS-06`), multi-year map timeline (`GEO-14`), LP/MIP allocation optimizer (`SIM-08`), ensemble sensitivity (`SIM-09`), Stage 2D-D nationwide 3D terrain | 7 | Verified tests & documentation | **Next active workstream** |
