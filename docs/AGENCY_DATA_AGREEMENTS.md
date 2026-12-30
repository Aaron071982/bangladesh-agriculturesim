# Agency Data-Agreement & Institutional Intake Packets (`GOV-01`, `GOV-02`, `SEC-07`)

Recorded 30 December 2026 (Milestone F — Phase 7 Pilot & Institutional Readiness).

This document defines the exact data schemas, spatial/temporal granularity, licensing terms, and
security prerequisites required to unblock each remaining institutional gap. Until formal
written agreements exist, the platform keeps all restricted agency fields explicitly `NULL` or
`BLOCKED` and never fabricates proxy numbers.

---

## 1. Blocked Scientific & Economic Agency Feeds

| Agency | Requirement IDs | Missing Data | Minimum Required Schema & Granularity | Current Honest Platform Handling |
| --- | --- | --- | --- | --- |
| **SRDI** (Soil Resource Development Institute) | `LAND-02`, `ENV-05` | Coastal soil salinity (`ECe`, dS/m) & soil nutrient maps | District/Upazila or geo-referenced polygon/raster layers (`dS/m`, seasonal dry/wet, measurement year, CRS EPSG:4326) | ISRIC SoilGrids 2.0 topsoil loaded; `salinity_ec_ds_m` strictly `NULL` with `salinity_status = "blocked_srdi_agreement"` |
| **BWDB** (Bangladesh Water Development Board) | `WATER-04`, `WATER-05`, `ENV-07` | River discharge/stage gauges, flood warning levels, piezometer groundwater levels | Station ID, lat/lon, daily/monthly water level (`m PWD`), discharge (`m³/s`), aquifer depth (`m bgl`) | FAO-56 demand & FAO EVE satellite extent loaded; surface/groundwater supply constraints explicitly `BLOCKED` |
| **BADC** (Bangladesh Agricultural Development Corporation) | `WATER-03`, `WATER-05` | Minor irrigation survey (DTW, STW, LLP counts, command area, diesel/electric energy) | District/Upazila seasonal counts & irrigated area (`ha`), groundwater vs surface share | FAO-56 irrigation demand uses documented `η = 0.60` assumption; BADC survey flagged as agency gap |
| **DAM** (Department of Agricultural Marketing) | `ECON-01`, `ECON-02`, `ECON-04` | Official district farm-gate prices & crop production input costs (seed, urea/TSP/MoP, labour, irrigation, machinery) | District × crop × season (`BDT/kg` farm-gate, `BDT/ha` itemized input costs) | WFP retail/wholesale & FAOSTAT national producer prices loaded with explicit `price_stage`; calculators require user-entered assumptions (`ECON-02` gap) |
| **MoF / iBAS++** (Ministry of Finance) | `FIN-01`, `FIN-05` | Agricultural subsidy disbursements (fertilizer, power/diesel, procurement) & ADP programme budgets | Fiscal year × programme × district/national (`10^6 BDT`, revised vs actual) | Investment NPV & scenario subsidy calculators live with explicit user assumptions; `FIN-01` marked `BLOCKED` |

---

## 2. Licensing & Legal Clearance Packet (`GOV-01`, `GEO-09`)

Written legal review is required before moving off `127.0.0.1` localhost:
1. **OCHA COD-AB v03 boundaries** (`approved_internal` only; confirm government redistribution terms or replace with Survey of Bangladesh / BBS official digital boundaries).
2. **HydroRIVERS v1** (current HydroSHEDS licence explicitly blocks public redistribution; obtain redistribution waiver or replace with BWDB / WARPO official river network).
3. **ESA WorldCover v200 (CC BY 4.0)**, **ISRIC SoilGrids 2.0 (CC BY 4.0)**, **FAOSTAT / WFP (CC BY-IGO 3.0)**, **FAO EVE (CC BY 4.0)**, **NASA POWER**, **BRRI/BBS Rice Statistics PDF**: confirm attribution & government hosting compatibility.
4. **Copernicus DEM GLO-30 (`COP-DEM-GLO-30-F`)**: stored licence PDF hash recorded in [COPERNICUS_DEM.md](COPERNICUS_DEM.md); review redistribution terms before public 3D terrain serving.
5. **Protomaps OSM PMTiles basemap (`ODbL 1.0`)**: internal localhost only (`GEO-09` stays `BLOCKED` until approved basemap terms for government use are confirmed).
6. **MinIO (`AGPL-3.0`)**: confirm compliance under government hosting or swap to an Apache-2.0/MIT S3-compatible endpoint (e.g. sovereign cloud object store or Garage/SeaweedFS — `object_storage.py` uses standard S3 APIs).

---

## 3. Government Identity, Certification & Hosting Packet (`GOV-02`, `SEC-07`, `SEC-12`)

- **Federated Identity (`SEC-07`):** Integrate government OIDC IdP (e.g., BCC National Data Center / a2i SSO) mapping directory groups to `public_viewer`, `policy_analyst`, `data_steward`, and `system_admin`. Enable `SCENARIO_AUTH_REQUIRED=true`.
- **Competent Certification Authorities (`CERTIFICATION_READINESS.md`):**
  - Topographic/boundary layers: **Survey of Bangladesh (SoB)** & **BBS**.
  - Agronomic/crop models & forecasts: **BARC** (Bangladesh Agricultural Research Council), **BRRI**, and **DAE**.
  - Sovereign hosting & cybersecurity sign-off (`GOV-02`, `SEC-12`): **Bangladesh Computer Council (BCC)** / National Data Center Tier-IV & accredited independent penetration tester.
