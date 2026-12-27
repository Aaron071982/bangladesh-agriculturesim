# Phase 0 — Research Intake, Source Inventory, Pilot Selection & Crosswalk Audit

**Recorded:** 27 December 2026 (Milestone B)  
**Machine-readable manifests:**
- [data/manifests/phase0_source_inventory.json](../data/manifests/phase0_source_inventory.json) (`PROV-09`)
- [data/manifests/prov08_district_crosswalk.json](../data/manifests/prov08_district_crosswalk.json) (`PROV-08`)

> **Governance note:** Every open source below was verified live via HTTP/API metadata on
> 27 December 2026. Phase 0 verification is engineering and provenance intake — it is **not**
> legal approval (`GOV-01`), **not** scientific validation, and **not** government certification.
> All external datasets stay internal-only on localhost (`127.0.0.1`) until `GOV-01` clears them.

---

## 1. Verified Source Inventory by Module (`PROV-09`)

### Verified Open / Downloadable Sources (Live HTTP 200 Confirmed)

| Module(s) | Dataset | Publisher | Licence (verified) | Coverage & Resolution | Period | Data Nature | Gate / Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **M01 / A11Y** | `bangladesh-geocode` (Bangla names + BBS codes) | `nuhil/bangladesh-geocode` | MIT License | 8/8 divisions, 64/64 districts (`BD*` exact match) | Current (2026-12-26) | `reference` | Community compilation of BBS codes; not BBS-signed; internal-only |
| **M01** | Protomaps OSM Vector Basemap (PMTiles Bangladesh extract) | Protomaps / OSM contributors | ODbL 1.0 + BSD-3-Clause | Bangladesh bbox `87.8,20.4,92.9,26.8`, z0–z15 | Daily (2026-12-27) | `reference` | Self-hosted internal-only; `GEO-09` stays open; no satellite imagery |
| **M02 / M10** | Audited 64-District Aus/Aman/Boro Rice Panel (`10.17632/h94z4ftts2.1`) | M. M. Islam (Mendeley Data), audited from BRRI/BBS Yearbooks | CC BY 4.0 (underlying BRRI/BBS terms apply) | All 64 districts (ADM2), 3 rice systems, 1,728 rows | 2015–16 to 2023–24 (9 crop-years) | `observed` | Derived compilation; upstream BRRI PDF verified HTTP 200; 1/1,728 yield-math flag; 18 documented BBS swap corrections |
| **M02 / M08** | FAOSTAT Crops & Livestock Production (`bgd-faostat-crops-livestock-production`) | FAO (via HDX) | CC BY-IGO 3.0 | Bangladesh national (ADM0) | 1961–2024 | `observed` | National paddy totals only; used for `CROP-05` reconciliation cross-check |
| **M02** | BD-AgroMet56 Division Crop-Climate Panel (`10.17632/scz6zzcwn3.2`) | CUET researchers (Mendeley Data) | CC BY 4.0 | 8 divisions (ADM1), 6 crops | 1970–2025 | `estimated` | Upstream authors kNN-imputed missing climate years; secondary reference only — never mix with un-imputed district series |
| **M03** | ISRIC SoilGrids 2.0 (WebDAV COGs) | ISRIC — World Soil Information | CC BY 4.0 | Bangladesh national, 250 m raster (6 depths) | Static baseline (v2.0) | `estimated` | Modelled pH, SOC, sand/silt/clay, BD, N, CEC with uncertainty quantiles; **does not contain soil salinity (ECe)** |
| **M04 / M05 / M10** | NASA POWER Agroclimatology Daily API (v2) | NASA LaRC POWER | NASA Open Data (public domain, attribution required) | 64 district centroids, 0.5°×0.625° / 1.0° | 1981–present (45+ yr daily) | `estimated` | Reanalysis/satellite meteorology (rain, Tmin/Tmax/Tmean, solar, RH, wind); enables 30-yr SPI/SPEI & FAO-56 Penman–Monteith ET0 |
| **M04 / M10** | CHIRPS v3.0 Rainfall (+ district-month CSV in `h94z4ftts2.1`) | UCSB Climate Hazards Center | CC BY 4.0 / CC0 | Bangladesh national, 0.05° (~5.5 km) | 1981–present (2015–2025 ADM2 CSV ready) | `estimated` | Gauge-blended satellite precipitation; not raw BMD station records |
| **M04 / M05 / M10** | ERA5-Land Monthly District Climate (in `h94z4ftts2.1`) | ECMWF / Copernicus C3S | Copernicus C3S Licence | All 64 districts (ADM2), 0.1° aggregated | 2015-01 to 2026-06 (8,832 rows) | `estimated` | Temperature, dewpoint, RH, wind, 4-layer soil moisture, runoff, evaporation |
| **M04** | FAO EVE Satellite Flood Exposure (`fao-eve-flood-exposure`) | FAO (via HDX) | CC BY 4.0 | ADM1/ADM2 (filterable to BGD) | 2025–2026 (+ 2016–2023 HDX flood proxies) | `observed` | Satellite flood exposure indicator; **not** hydraulic flood depth or FFWC forecasts |
| **M04 / M11** | NASA NEX-GDDP-CMIP6 (AWS Open Data) | NASA NCCS / WCRP CMIP6 | Per-GCM CMIP6 licence (select CC BY 4.0 models only) | Bangladesh subset, 0.25° | 1950–2100 (2032–2035 = `scenario` only) | `scenario` | Never present 2032–2035 projections as forecasts; check per-file `cmip6_license` |
| **M05** | FAO-56 Crop Coefficients (`Kc`) + NASA POWER ET0 | FAO (Allen et al., 1998) + NASA POWER | Published scientific constants + NASA Open Data | All 64 districts (ADM2) | 1981–2026 | `estimated` | Computes `ETc = Kc × ET0` and net crop irrigation requirement; actual irrigated area (BADC) remains an agency gap |
| **M06 / M09** | WFP Bangladesh Food Prices & Markets (`wfp-food-prices-for-bangladesh`) | WFP VAM / DAM (via HDX) | CC BY-IGO 3.0 | 63 of 64 districts (`BD1078` Patuakhali absent → `NULL`), Retail & Wholesale | 1998-07 to 2026-11 (38,955 rows) | `observed` | Market retail/wholesale prices (incl. BRRI-28, BRRI-29, BRRI-49, coarse/medium rice), **not** farm-gate prices |
| **M06 / M09** | FAOSTAT Producer Prices & Deflators | FAO (Bulk / HDX) | CC BY-IGO 3.0 / FAOSTAT Terms | Bangladesh national (ADM0) | 1991–2025 | `observed` | National annual producer prices only; internal-only pending `GOV-01` |
| **M08** | FAOSTAT Food Balance Sheets (Asia Bulk) | FAO | FAOSTAT Open Data Terms (verify NC clause in `GOV-01`) | Bangladesh national (ADM0) | 2010–latest | `estimated` | Production, imports, exports, stock variation, food/feed/losses; no district PFDS stocks |

### Confirmed Agency / Data Gaps (Honest Blockers — Never Fabricated)

| Module(s) | Requirement(s) | Missing Authoritative Source | Why Needed | Handling Rule |
| --- | --- | --- | --- | --- |
| **M03 / M04** | `LAND-02` (salinity), `ENV-05` | SRDI coastal soil salinity GIS/tables | SoilGrids 2.0 omits salinity (ECe) | Keep salinity `BLOCKED` until SRDI agreement; UI labels gap honestly (or isolated `DEMO` sandbox only if requested) |
| **M05** | `WATER-04`, `WATER-05`, actual irrigated area in `WATER-03` | BWDB river gauges & groundwater levels; BADC *Minor Irrigation Survey* tables | Surface-water constraints, aquifer balance, actual irrigated area | `WATER-01`/`02` & net irrigation depth (`ETc - Peff`) run on open NASA POWER + FAO-56; surface/groundwater constraints stay `BLOCKED` |
| **M06** | `ECON-02` | District-level farm input costs (seed, fertilizer, labor, pump fuel) | Farm gross margins by district | `ECON-03` cost/revenue calculator uses explicitly cited published values or user-entered assumptions (never invented official rates) |
| **M07** | `FIN-01` | Ministry of Finance iBAS++ / MoA annual agricultural budget & subsidy tables | Programme budget dashboards | PDF-only *Budget in Brief*; `FIN-02` NPV calculator runs on user-entered or manually cited flows |
| **M08** | `FOOD-01` (sub-national stocks) | FPMU public grain stock & PFDS distribution machine-readable series | Regional reserve tracking | National FAOSTAT FBS used first; sub-national stocks stay `NULL` |
| **M09** | `MKT-01`, `MKT-02` | Public grain warehouse coordinates & post-harvest loss surveys | Disruption / spoilage modelling | Deferred to Later phase (`P2`) per roadmap |

---

## 2. Pilot Crop & Contrasting Pilot Districts Decision (`CROP-02`)

### Historical Depth Gate Assessment
- **Source verified:** `Rice_Yield_2015_2024_Audited.csv` inside Mendeley `10.17632/h94z4ftts2.1` (`CC BY 4.0`, audited against BRRI/BBS Yearbooks).
- **Coverage:** All **64 districts** × **3 rice systems (Boro, Aman, Aus)** × **9 consecutive crop-years (`2015-16` through `2023-24`)** = **1,728 observations** with **0 missing** `area_ha`, `yield_t_ha`, or `production_mt` values.
- **Gate verdict:** **CONFIRMED (with explicit panel-modelling caveat).** Nine seasons per district provide 576 Boro district-seasons across Bangladesh, enough for time-aware expanding-origin backtesting (`2021-22`, `2022-23`, `2023-24`) when using **chronologically split panel models** (preventing any future leakage across districts). Single-district-only tree models on 9 rows would overfit and are ruled out.

### Selected Pilot Crop & 4 Contrasting Pilot Districts
- **Pilot crop:** **Boro rice** (irrigated dry-season winter rice; December–May growing window).
- **4 contrasting pilot districts** (evaluated individually for MAE, RMSE, and bootstrap uncertainty against seasonal-naive and linear-regression baselines in Milestone C):

| District (COD-AB P-code) | Division | Agro-Ecological Regime | Verified Boro Seasons | Mean Boro Area (ha) | Boro Yield Range (t/ha) | Mean Yield (t/ha) |
| --- | --- | --- | --- | --- | --- | --- |
| **Naogaon (`BD5064`)** | Rajshahi | Groundwater-irrigated northwest (Barind Tract) | 9 (`2015-16`–`2023-24`) | 191,255 | 4.09 – 4.53 | 4.33 |
| **Sunamganj (`BD6090`)** | Sylhet | Northeast haor basin (early pre-monsoon flash-flood risk) | 9 (`2015-16`–`2023-24`) | 195,269 | 3.56 – 4.46 | 3.91 |
| **Satkhira (`BD4087`)** | Khulna | Southwest coastal belt (dry-season soil/water salinity) | 9 (`2015-16`–`2023-24`) | 75,594 | 3.73 – 4.08 | 3.92 |
| **Bandarban (`BD2003`)** | Chattogram | Chittagong Hill Tracts upland relief (overlaps 3D terrain `bandarban-2024-1-v2`) | 9 (`2015-16`–`2023-24`) | 5,839 | 3.03 – 3.95 | 3.71 |

**Expansion rule:** Forecast publication expands from these 4 pilot districts to all 64 districts **only after** the pilot panel model beats both seasonal-naive and regression baselines in time-aware backtests and ships with a complete model card (`FCST-02`, `FCST-03`, `SCI-01`). Aman and Aus follow next; other crops later.

---

## 3. Boundary Crosswalk Audit (`PROV-08`)

- **ADM2 (64 Districts):** Territorially unchanged since 1984 (zero splits/merges during `2015–2024`). Every mismatch is a spelling or transliteration variant.
- **ADM1 (8 Divisions):** Rangpur (`BD55`) split from Rajshahi (`BD50`) in 2010; Mymensingh (`BD45`: Jamalpur, Mymensingh, Netrakona, Sherpur) split from Dhaka (`BD30`) on 14 September 2015. Joining observations at ADM2 (`BD*`) rolls up cleanly to COD-AB v03's 8 divisions across the entire series.
- **Empirical join check against live COD-AB v03:**
  - **Audited Rice Panel (`h94z4ftts2.1`):** 62/64 exact matches; **2 aliases to add in Milestone C** (`Chapainawabganj` → `BD5070` `Chapainababganj`, `Jhalakathi` → `BD1042` `Jhalokati`) → **64/64 exact join**.
  - **WFP Food Prices (`wfp_food_prices_bgd.csv`):** 55 exact + 8 via existing `admin_name_aliases` = **63/64 matched (0 unmatched)**. `BD1078` (**Patuakhali**) is genuinely absent from WFP markets and stays `NULL`.
  - **`nuhil/bangladesh-geocode` (MIT):** **8/8 divisions** and **64/64 districts** match COD-AB v03 by `bbs_code` (`BD*`) and English name, supplying `bn_name` for Milestone C's English/Bangla toggle.

---

## 4. Risks & Governance Guardrails Entering Milestone C

1. **Licensing (`GOV-01`):** None of the Phase 0 sources have undergone written legal review yet; all ingested datasets remain `approved_internal` on `127.0.0.1`.
2. **Derived academic compilation risk (`h94z4ftts2.1`):** Underlying BRRI/BBS source rights remain with the custodian; we retain `source_url`, `source_page`, `verified_source_correction`, and audit flags per row and cross-check national paddy totals against FAOSTAT (`CROP-05`).
3. **Imputation discipline:** `BD-AgroMet56` is excluded from primary model training because upstream authors kNN-imputed missing climate years. Primary weather features come directly from un-imputed NASA POWER, CHIRPS v3, and ERA5-Land.
4. **No silent gap-filling:** Missing districts (e.g. Patuakhali in WFP prices) or missing agency layers (SRDI salinity, BWDB gauges) stay `NULL` / `BLOCKED`.
