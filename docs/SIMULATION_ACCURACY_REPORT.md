# Cross-Field Simulation & Model Accuracy Report

Generated: `2026-12-30T21:09:20.122106+00:00` by `scripts/run_simulation_accuracy_suite.py` against live
checksummed datasets on `/Volumes/2TB/Bangladesh-Digital-Twin`.

> **Verification Summary: 18 / 18 assertions PASSED (0 failed).**
> **Scientific Honesty Notice:** Automated software & statistical accuracy verification only.
> **0 / 144** requirements are marked `SCIENTIFICALLY_VALIDATED` pending independent domain
> peer review (`SCI-08`). All forecasts and policy simulations carry `supports_causal_claims = false`.

## 1. Crop Forecasting Models — Out-of-Sample Chronological Accuracy & Drift (`M02`, `M10`, `FCST-08`)

| Model Slug | Target | Unit | 5-Fold RMSE | 5-Fold MAE | 80% / 95% Cov. | Beats Naive | Drift Status | Target PSI |
| --- | --- | --- | ---: | ---: | --- | --- | --- | ---: |
| `boro-yield-seasonal-naive-v1` | yield_t_ha | t/ha | 0.2273 | 0.1557 | 96.9% / 98.4% | False | `warning` | 0.2373 |
| `boro-yield-ridge-v1` | yield_t_ha | t/ha | 0.2134 | 0.151 | 89.1% / 98.4% | True | `warning` | 0.2373 |
| `boro-yield-random-forest-v1` | yield_t_ha | t/ha | 0.2217 | 0.1592 | 89.1% / 100.0% | False | `warning` | 0.2373 |
| `boro-area-seasonal-naive-v1` | area_ha | ha | 4649.0313 | 1787.223 | 78.1% / 93.8% | False | `warning` | 0.0098 |
| `boro-area-ridge-v1` | area_ha | ha | 5307.1864 | 3098.9158 | 85.9% / 96.9% | False | `ok` | 0.0098 |

- **FAOSTAT 12-Year Reconciliation (`CROP-05`):** Mean harvested-area difference = **0.802%**; mean milled/paddy conversion ratio = **0.6701**.

## 2. Market Price Forecasts & Farm Economics (`M06`, `M07`, `M09`)

| Model Slug | RMSE (BDT/kg) | MAE (BDT/kg) | 80% / 95% Cov. | Drift Status | Target PSI |
| --- | ---: | ---: | --- | --- | ---: |
| `rice-price-seasonal-naive-v1` | 3.9115 | 3.6075 | 83.33% / 100.0% | `drift_detected` | 5.2315 |
| `rice-price-seasonal-ar-ridge-v1` | 0.8535 | 0.6881 | 83.33% / 100.0% | `drift_detected` | 5.2315 |

- **Reference Boro Gross Margin (`ECON-03`):** Revenue `139,200` BDT/ha − Cost `102,500` BDT/ha = **`36,700` BDT/ha** (user-assumed costs; `ECON-02` gap disclosed).
- **Reference Irrigation Investment NPV (`FIN-02`, 8%, 10 yr):** **`23.81` M BDT**, BCR **`1.28`**.

## 3. Water Balance, Drought & Heat Physical Audit (`M04`, `M05`)

- Audited **2,496** seasonal irrigation records + **10,752** monthly 30-year (`1996–2025`) SPI-3/SPEI-3 & heat-stress records across all **64** districts.
- National `2023-24` Boro gross irrigation demand (`η = 0.60`): **33.76 km³**.
- Physical invariants verified (`ETc > 0`, `0 <= P_eff <= P`). SRDI coastal salinity & BWDB gauges remain explicitly `NULL`/`BLOCKED`.

## 4. 10-Stage Policy Simulation Stress Matrix (`M08`, `M11`, `REPRO-01`)

Tested **8 scenarios × 5 scopes** (National + 4 pilot districts = **40 runs × 1,000 Monte Carlo draws = 40,000 draws**). Byte-identical reproducibility (`REPRO-01`) and strict 80%/95% interval ordering passed across all 40 runs.

| National Boro Scenario (2026-27) | Yield Δ% | Prod. Δ% | Irrigation Vol. Δ% | Farm Margin Δ% | Rice SSR % | Risk |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Baseline (no shock) | +0.00% | +0.00% | +0.00% | +0.00% | 98.94% | `low` |
| Severe Drought (-30% rain, +1.5C) | -10.82% | -10.82% | +34.57% | -41.87% | 93.24% | `elevated` |
| Extreme Heat (+2.5C, -15% rain) | -14.06% | -14.06% | +31.67% | -54.39% | 91.54% | `elevated` |
| AWD Irrigation Upgrade (eta 0.75) | +0.00% | +0.00% | -20.00% | +0.00% | 98.94% | `low` |
| Drought + AWD Adaptation | -10.27% | -10.27% | +4.51% | -39.75% | 93.53% | `elevated` |
| Fertilizer Subsidy (+30%) | +3.60% | +3.60% | +0.00% | +29.47% | 100.02% | `low` |
| Farm-Gate Price Shock (-20%) | +0.00% | +0.00% | +0.00% | -77.39% | 98.94% | `low` |
| Compound Crisis (-30% rain, +2.5C, -15% price) | -15.52% | -15.52% | +43.09% | -109.09% | 90.77% | `elevated` |

## 5. Advanced Analytics Accuracy (`SIM-08`, `SIM-09`, `DSS-04`)

- **LP Resource Allocation Optimizer (`SIM-08`, 64 districts, 90% water budget, 80% equity floor):** Saves **3,376 Mm³** of irrigation water while preserving **+273,620 t** more milled rice than a uniform 10% cut (shadow price: `544.38` t/Mm³).
- **200-Member Latin-Hypercube Ensemble Sensitivity (`SIM-09`, seed `20261230`):**

| Lever | OAT Prod. Swing (%) | Spearman ρ | Variance Share (%) |
| --- | ---: | ---: | ---: |
| Farm-gate rice price shock | 0.00% | +0.9578 | 46.4% |
| Irrigated Boro area change | 20.00% | +0.8391 | 35.6% |
| Growing-season warming | 12.73% | -0.5871 | 17.4% |
| Seasonal rainfall anomaly | 3.45% | +0.1093 | 0.6% |
| Irrigation application efficiency | 0.00% | +0.0028 | 0.0% |

- **Explainable Yield Driver Attribution (`DSS-04`, 4 Pilot Districts):** Exact additive identity verified across Naogaon, Sunamganj, Satkhira, and Bandarban (`supports_causal_claims = false`).

## 6. Full Assertion Ledger

| Assertion | Status | Evidence |
| --- | --- | --- |
| `forecast_interval_ordering:boro-yield-seasonal-naive-v1` | **PASS** | 512 forecast rows verified |
| `forecast_interval_ordering:boro-yield-ridge-v1` | **PASS** | 512 forecast rows verified |
| `forecast_interval_ordering:boro-yield-random-forest-v1` | **PASS** | 512 forecast rows verified |
| `forecast_interval_ordering:boro-area-seasonal-naive-v1` | **PASS** | 512 forecast rows verified |
| `forecast_interval_ordering:boro-area-ridge-v1` | **PASS** | 512 forecast rows verified |
| `boro_yield_ridge_beats_naive` | **PASS** | Ridge RMSE 0.2134 < Naive RMSE 0.2273 t/ha |
| `rice_price_ar_ridge_beats_naive` | **PASS** | AR-Ridge RMSE 0.8535 < Naive RMSE 3.9115 BDT/kg |
| `economics_margin_and_npv_identities` | **PASS** | Gross margin 36,700 BDT/ha; 8% NPV 23.81M BDT (BCR 1.28) |
| `faostat_12yr_reconciliation` | **PASS** | 12-yr mean area diff = 0.802%, mean milled/paddy ratio = 0.6701 |
| `fao56_water_physical_invariants` | **PASS** | 2496 seasonal & 10752 monthly rows valid; 2023-24 national Boro GIR = 33.76 km3 |
| `simulation_40_runs_byte_identical_reproducibility` | **PASS** | 40 runs x 1,000 draws byte-identical |
| `simulation_40_runs_interval_ordering` | **PASS** | lower_95 <= lower_80 <= point <= upper_80 <= upper_95 |
| `simulation_40_runs_non_causal_flag` | **PASS** | supports_causal_claims=False on all 40 runs |
| `simulation_zero_shock_exact_baseline_identity` | **PASS** | Zero-shock deltas: yield=0.0%, irr=0.0%, margin=0.0% |
| `simulation_physical_and_economic_monotonicity` | **PASS** | Drought/heat reduce yield; AWD cuts irrigation ~20%; subsidy raises margin; price drop cuts margin |
| `lp_optimizer_beats_uniform_water_cut` | **PASS** | 64-district 90% water LP saves 3,376 Mm3 and saves +273,620 t rice vs uniform cut |
| `lhs_ensemble_sensitivity_200_draws` | **PASS** | Top driver: Farm-gate rice price shock (46.4% share, rho=0.9578) |
| `explainability_additive_identity_4_pilots` | **PASS** | All 4 pilot districts satisfy exact additive identity |
