# Live Demonstration Script — Bangladesh National Agricultural Digital Twin (12 Minutes)

Updated 30 December 2026 (Milestones A–G complete: Phases 0–7 + Advanced Analytics + Stage 2D-D).

---

## Pre-Demo Preflight (5 Minutes Before Presenting)

1. Confirm external 2 TB HDD is mounted (`/Volumes/2TB/Bangladesh-Digital-Twin`) and Docker Desktop is running.
2. Launch the localhost stack (no forced rebuild, verifies Volume UUID & readiness):
   ```bash
   make demo-up
   ```
3. Run quick operational & accuracy checks (optional terminal proof):
   ```bash
   make drift-check
   make freshness-check
   make storage-sync
   ```
4. Open these browser tabs in order on `http://127.0.0.1:3000`:
   - Tab 1: `http://127.0.0.1:3000/` (National Overview)
   - Tab 2: `http://127.0.0.1:3000/map` (2D/3D Map Workspace)
   - Tab 3: `http://127.0.0.1:3000/crops` (Crops & Forecasting)
   - Tab 4: `http://127.0.0.1:3000/scenarios` (Policy Simulation Laboratory)
   - Tab 5: `http://127.0.0.1:3000/analytics` (Advanced Analytics)
   - Tab 6: `http://127.0.0.1:3000/system` (Operational Readiness & Drift)
   - Slide deck backup: open `presentations/full-system-2026/deck.html` in a browser tab (press `N` for speaker notes, `←`/`→` to navigate).

---

## Timed Walkthrough (12 Minutes)

### 0:00 – 1:00 · National Overview (`/`)
- Point out the top transparency banner: every number is traceable to a checksummed dataset, labelled `observed`, `estimated`, `forecast`, or `scenario`, and honestly marked **not scientifically validated (`SCI-08`) or government-certified**.
- Click **`EN / বাংলা`** in the header to demonstrate live bilingual localization across navigation and verified Bangla division/district names (`8/8` divisions, `64/64` districts).
- Highlight **6 / 6 core intelligence cards live** with zero remaining placeholders.

### 1:00 – 3:30 · Interactive 2D/3D National Map (`/map`)
- Select **Naogaon (`BD5064`)** from the accessible district picker or directly on the MapLibre canvas; show the District Drawer (identity, ADM3 upazilas, provenance, licence status).
- Toggle **ESA WorldCover 10 m (2021)** and **HydroRIVERS v1** overlays; note explicit legend disclaimers ("cropland class ≠ rice map; HydroRIVERS public redistribution blocked under GOV-01").
- Switch to **3D View (CesiumJS)** and fly to **Bandarban (`BD2003`)** to showcase the real `bandarban-2024-1-v2` Copernicus GLO-30 heightmap (755 tiles, EGM2008→ellipsoid verified ≤ 4.8 mm) and explain Stage 2D-D's 27-cell national batch orchestrator (2/27 acquired, 25/27 ready once CDSE credentials are added).

### 3:30 – 5:00 · Crop Intelligence & Forecasting (`/crops`)
- Click pilot district chips (**Naogaon**, **Sunamganj**, **Satkhira**, **Bandarban**) to compare contrasting agro-ecological regimes.
- Point out the **80% and 95% bootstrap uncertainty bands** on Boro yield forecasts (`boro-yield-ridge-v1` RMSE `0.2134 t/ha` beats naive `0.2273 t/ha` by 6.1%), the **12-year FAOSTAT reconciliation** (`0.80%` area agreement, `0.67` milled/paddy ratio), and open the **Model Card** viewer (`supports_causal_claims = false`).

### 5:00 – 6:30 · Economics & Water/Climate/Soil (`/economics`, `/water`)
- On `/economics`: show WFP retail vs wholesale price stages, point out the honest **Patuakhali (`BD1078`) `NULL` callout** (never fabricated), show the `MKT-03` coarse rice retail price forecast (`0.8535` vs `3.9115 BDT/kg` naive RMSE), and slide one input on the **Gross Margin ±15% Tornado** and **Investment NPV (4%–12%)** calculators.
- On `/water`: highlight `2023-24` national Boro gross irrigation (**33.76 km³** at `η = 0.60`), 30-year SPI-3/SPEI-3 drought chart, FAO EVE satellite flood exposure, SoilGrids 2.0 topsoil card, and the prominent **SRDI coastal salinity & BWDB gauge BLOCKED banners**.

### 6:30 – 9:00 · National Food Security & Policy Simulation Lab (`/food-security`, `/scenarios`)
- Briefly show `/food-security`: 10 FAOSTAT staple groups (`2010–2024`), Self-Sufficiency Ratio (SSR), and Import Dependency Ratio (IDR).
- Switch to `/scenarios`: select the **"Drought + AWD Adaptation"** preset (`-25%` rainfall, `+1.5°C`, `η = 0.75`), point out the deterministic seed (`REPRO-01`), and click **Run Simulation** (executes asynchronously on `bdtwin-worker-1` via Redis with 1,000 Monte Carlo draws).
- Show how AWD cuts the drought irrigation surge from **+34.6%** down to **+4.5%**, inspect the 10-metric uncertainty table, and open **Printable PDF Policy Brief** (`/reports/scenario/[runId]`) showing SHA-256 dataset checksums, seed, assumptions, and non-causal disclaimer.

### 9:00 – 11:00 · Advanced Analytics Workbench (`/analytics`)
- **Early-Warning Alerts (`DSS-06`):** Filter drought/heat/flood/price/drift alerts and point out explicitly listed unmonitored SRDI/BWDB gaps.
- **Explainable Drivers (`DSS-04`):** Select Naogaon to show additive yield attribution + unexplained residual + non-causal caveat banner.
- **Multi-Year Timeline (`GEO-14`):** Click **Play Timeline** to animate `2012-13` → `2023-24` national Boro production & yield.
- **LP Resource Optimizer (`SIM-08`):** Set water budget to `90%`, equity floor `80%`, click **Solve Optimal Allocation** — saves **3,376 Mm³** of water and preserves **+273,620 t** more milled rice than a uniform cut.
- **Ensemble Sensitivity (`SIM-09`):** Show the 200-member Latin-Hypercube sensitivity ranking & `p05–p95` quantiles.

### 11:00 – 12:00 · Operational Readiness & Institutional Gates (`/system`)
- Show live Dependencies (`db`, `migrations`, `redis`, `minio`, `data_volume`), HTTP SLO metrics (`p50/p95`, 5xx rate, Prometheus endpoint), **Model Drift Monitor (`FCST-08`)**, **Dataset Refresh SLAs (`PLAT-17`)**, MinIO artifacts (`PLAT-12`), and the honest **Institutional Gate Status card** (`GOV-01 BLOCKED`, `SCI-08 PENDING`, `SEC-12 PENDING`, `LOCALHOST ONLY`).

---

## Mid-Demo Fallback Rules
- If WebGL/Cesium stalls on a projector GPU: stay on MapLibre 2D and show the verified Bandarban 3D elevation capture in `presentations/full-system-2026/deck.html` (Slide 4).
- Never claim government certification, legal approval, or causal policy proof during Q&A; point directly to `docs/AGENCY_DATA_AGREEMENTS.md`, `docs/SCIENTIFIC_VALIDATION_PROTOCOL.md`, and `docs/SIMULATION_ACCURACY_REPORT.md`.
