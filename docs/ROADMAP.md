# Roadmap

Estimates follow the blueprint and are illustrative, not commitments. Each phase ends with tests,
a change summary and **explicit approval before the next phase starts**. Requirement-level status
lives in [REQUIREMENTS_MATRIX.md](REQUIREMENTS_MATRIX.md), which is authoritative. This page is the
phase overview.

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
  P6 --> P7[7 Pilot]
```

| Phase | Blueprint phase | Scope | Depends on | Exit gate | Status |
| --- | --- | --- | --- | --- | --- |
| 0 Research intake | 0 | Verify 10–20 priority datasets, boundary licence, pilot crop/districts | — | Dataset registry + risk assessment | **Done (Milestone B, 27 Dec 2026)** — [PHASE_0_SOURCE_INVENTORY.md](PHASE_0_SOURCE_INVENTORY.md), `phase0_source_inventory.json`, `prov08_district_crosswalk.json`, `CROP-02` pilot decided (Boro rice in 4 contrasting districts). Awaiting approval to start Phase 3 (Milestone C). |
| 1 Foundation | 1 (platform part) | Repo, DB, migrations, admin + catalog schemas, API, dashboard shell, tests, Compose | — | Tests green; docs set | Done |
| 1.5 Stabilisation | — | Storage diagnostics, deterministic production-build e2e, ESLint, OpenAPI type generation, CI, security review, requirements matrix, Phase 2 readiness | 1 | All checks green; [PHASE_2_READINESS.md](PHASE_2_READINESS.md) | Done; awaiting approval |
| 2 Geographical digital twin (M01) | 1 (map part) | Verified boundary import, MapLibre engine, district drawer, legend/time/layer controls, vector tiles, optional CesiumJS/deck.gl | Phase 0 #1 (boundary licence), basemap choice | All 64 districts selectable without map failures; provenance shown | **2A–2E recorded** on localhost. CesiumJS 3D with labelled ellipsoid fallback and an internal Bandarban GLO-30 heightmap pilot (release `bandarban-2024-1-v2`). deck.gl deferred. Phase 2 remains **PARTIALLY_IMPLEMENTED — BLOCKED** (no approved basemap, no legal review, no scientific validation, no government certification). Stage 2D-D is an unfinished priority: catalogue research is recorded, acquisition has not started |
| 3 Crop intelligence (M02, M10) | 2 | `crops`, `variables`, `observations`; crop ETL; ECharts; baseline + XGBoost with chronological backtesting and uncertainty | Phase 0 #3–4, 2 | Backtested district forecast with metrics and model card | Not started |
| 4 Economic intelligence (M06, M07, M09 prices) | 3 | Cost/revenue and NPV calculators with cited prices; price baselines | 3, price sources | Auditable finance dashboards | Not started |
| 5 Environment and water (M03, M04, M05) | 4 | Climate series, hazard overlays, irrigation requirement, soil/salinity, rasters in object storage | Licensed climate/soil/water data | Validated selected overlays | Not started |
| 6 Policy laboratory (M08, M11, M12) | 5 | Scenarios, simulation runs (worker), food balance, reproducibility, report export, auth + audit before any write API | 3–5 | Baseline vs scenario comparison with uncertainty; reproducible runs | Not started |
| 7 Pilot | 6 | Stakeholder validation, independent scientific and security review, deployment readiness | 6 | Independent review | Not started |
| Later | — | Logistics network, process-based crop/hydraulic/groundwater models, optimisation, explainable insights, alerts | Pilot outcome | — | Not started |

Phase numbers changed in 1.5 (ADR-018). Blueprint phases 2–6 are project phases 3–7; no scope was
removed.

### Milestone 2E — Validation and stabilization

Defined in Part 23 of the 18 October 2026 Phase 2 specification. It is the validation pass after
2A–2D: automated tests, real-data import checks, licensing gates, mobile and accessibility,
performance, documentation, and a completion report. The 30 October 2026 record is
[PHASE_2_COMPLETION.md](PHASE_2_COMPLETION.md). A same-day follow-up rejects stored-path
escapes in the API and corrects the district listbox and the "Phase 1 prototype" banner in
source. The production web image was not rebuilt: internal free space was 6.37 GiB and swap
was nearly full. Milestone 2E does not authorize Phase 3. Phase 2 remains
**PARTIALLY_IMPLEMENTED — BLOCKED**.

### Stage 2D-D — Regional or national terrain preview

Stage 2D-D is a work package inside Milestone 2D. Milestone 2E remains the Part 23 validation
pass. The 30 October 2026 priority correction
([DEVELOPMENT_PRIORITIES.md](DEVELOPMENT_PRIORITIES.md)) makes 2D-D an active workstream.
Catalogue research is in [NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md): 38
latest-edition GLO-30 cells intersect the buffered COD-AB rectangle, and no cell has been
downloaded by that research. Acquisition waits on the polygon intersection, a processing
plan, and safe machine resources. `bandarban-2024-1-v2` stays immutable. See
[TERRAIN_ARCHITECTURE.md](TERRAIN_ARCHITECTURE.md).

Cross-cutting backlog, tracked in the matrix: least-privilege DB roles (SEC-06) before any shared
deployment, CSP/HSTS, automated secret scanning, WCAG audit, Bengali localisation,
Compose-image build in CI, first CI run (needs an approved initial commit and a remote),
backup/restore tests, observability.
