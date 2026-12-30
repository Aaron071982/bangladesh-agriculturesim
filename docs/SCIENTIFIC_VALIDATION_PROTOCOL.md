# Scientific Validation & Independent Peer-Review Protocol (`SCI-07`, `SCI-08`)

Recorded 30 December 2026 (Milestone F — Phase 7 Pilot & Institutional Readiness).

> **Current Validation Status:** **0 / 144** requirements are marked `SCIENTIFICALLY_VALIDATED`.
> Automated software tests (`TESTED`) verify code correctness, absence of temporal leakage, and
> mathematical consistency — they do **not** constitute scientific validation.

## 1. Validation Scope & Reviewers Required

To advance any model or spatial product from `NOT_STARTED` to `SCIENTIFICALLY_VALIDATED`, an
independent domain panel (recommended: **BARC / BRRI** agronomists, **BUET / IWFM** hydrologists,
**BIDS / BAU** agricultural economists, and **Survey of Bangladesh** geodesists) must review the
model cards, replication scripts, and error diagnostics below and sign a written validation memo.

## 2. Per-Module Validation Checklist

| Module | Model / Artifact | Current Automated Evidence | Independent Validation Required for `SCI-08` |
| --- | --- | --- | --- |
| **M02 / M10 Crop Forecasting** | `boro-yield-ridge-v1` (RMSE `0.2134 t/ha`), `boro-yield-random-forest-v1` (`0.2217 t/ha`), `boro-yield-seasonal-naive-v1` (`0.2273 t/ha`), `boro-area-*` | 5 expanding-origin folds (`2019-20`–`2023-24`, 320 OOS obs), leak-free perturbation test, 2,000-draw bootstrap coverage `80.6%–81.9%` / `94.7%–95.6%`, live `FCST-08` drift monitor | BRRI/BBS review of feature assumptions, anomalous zero-area/zero-yield district records, and multi-season prospective holdout accuracy (2024–25+ harvest actuals) |
| **M04 / M05 Water & Climate** | FAO-56 Penman–Monteith ET0, USDA SCS `P_eff`, `η = 0.60` irrigation demand (`33.76 km³` national 2023–24 Boro), 30-yr SPI-3/SPEI-3, `T_max > 35°C` heat stress | Physical bounds unit tests, 30-yr (`1996–2025`) NASA POWER baseline, FAO EVE flood extent | Bias comparison of NASA POWER against BMD weather station gauges; validation of `Kc` and `η = 0.60` against BADC/BWDB field irrigation surveys |
| **M03 Land / Soil** | ESA WorldCover 2021 & ISRIC SoilGrids 2.0 topsoil suitability | CRS/tile QA, explicit `salinity_ec_ds_m = NULL` | Field confusion matrix for Bangladesh cropland vs rice; integration and calibration with SRDI coastal salinity surveys |
| **M06 / M09 Economics & Prices** | `rice-price-seasonal-ar-ridge-v1` (RMSE `0.8535 BDT/kg` vs naive `3.9115 BDT/kg`), Gross Margin & NPV calculators | Chronological backtest on 270 WFP monthly retail obs, ±15% tornado sensitivity | BIDS/DAM review of retail-to-farm-gate price spreads, seasonal structural breaks, and district input-cost budgets (`ECON-02`) |
| **M08 / M11 Policy Simulation** | `bdtwin-policy-sim-fao33-v1` 10-stage FAO-33 (`Ky = 1.20`), heat penalty (`-4%/°C`), `0.67` milled/paddy balance, 1,000-draw Monte Carlo | Byte-identical reproducibility (`REPRO-01`), strict `supports_causal_claims = false` labelling | Sensitivity audit of FAO-33 `Ky`, heat elasticity, and cross-sector elasticities against Bangladesh agronomic field trials; explicit non-causal boundary sign-off (`SCI-05`) |
| **M01 3D Terrain** | Bandarban GLO-30 heightmap (`bandarban-2024-1-v2`) & future Stage 2D-D cells | EGM2008→ellipsoid PROJ vs GeographicLib ≤ 4.8 mm, decode QA ≤ 0.1 m, seam exact | Independent vertical accuracy comparison against Survey of Bangladesh benchmarks / ICESat-2 altimetry |

## 3. Reproducibility Verification Package

Reviewers can reproduce all calculations locally without proprietary tools:
- Scientific model tests: `make test-models`
- Drift & calibration check: `make drift-check` (`GET /api/v1/forecasts/drift`)
- Dataset freshness & checksums: `make freshness-check` (`GET /api/v1/datasets`)
- Complete model cards: [MODEL_CARDS.md](MODEL_CARDS.md) and `/crops`, `/economics`, `/scenarios` UI.
