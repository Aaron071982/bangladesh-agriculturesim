# Model cards

Every forecasting model persisted in `model_versions` validates against the strict contract
`bdtwin_models.model_card.ModelCard` before its outputs may be stored or displayed in the UI
(`/crops` Model Card viewer, `DSS-08`, and `GET /api/v1/forecasts/models`).

> **Governance & scientific status:** All models below are **implemented and software-tested**
> (deterministic seed, zero-leakage chronological expanding-window CV, calibrated residual-bootstrap
> intervals). They are **not scientifically peer-reviewed (`SCI-08`), not legally cleared
> (`GOV-01`), and not government-certified**. `supports_causal_claims` is `false` on every model.

## Contract requirements

| Field | Requirement |
| --- | --- |
| `model_id`, `version`, `algorithm` | Identity and method |
| `output_nature` | `estimated`, `forecast` or `scenario` — shown to users with every value |
| `target` | Variable name, **unit**, source dataset slug |
| `features` | ≥ 1; each with unit and source dataset slug |
| `training_start`, `training_end` | Training window (`training_end > training_start`) |
| `split_strategy` | Chronological only (`expanding_window`, `rolling_window`, `chronological_holdout`, `blocked_temporal_cv`) |
| `metrics` | ≥ 1; name, value, unit, evaluation period |
| `uncertainty_method` | Residual bootstrap, quantile regression, or ensemble spread |
| `limitations` | ≥ 1 documented limitation |
| `supports_causal_claims` | `false` by default; `true` requires cited identification evidence |

---

## Active Phase 3 models — Boro rice (`rice_boro`)

- **Training & evaluation panel:** All 64 Bangladesh districts × 12 consecutive crop-years
  (`2012-13` through `2023-24`, BRRI/BBS official milled rice statistics,
  `brri-bbs-district-rice-2012-2024`) joined with Boro growing-season (Dec–May) NASA POWER
  Agroclimatology estimates (`nasa-power-ag-monthly-2012-2025`, `2012–2025`).
- **Evaluation protocol (`FCST-03`, `FCST-04`, `SCI-03`):** 5 strictly chronological
  expanding-origin folds predicting `2019-20`, `2020-21`, `2021-22`, `2022-23`, and `2023-24`
  (**320 out-of-sample district-season evaluations**). District historical means and feature
  scalers are fit strictly on training years `< test_year` (verified by perturbation leakage test
  `test_no_future_leakage_in_expanding_window_folds`).
- **Uncertainty quantification (`FCST-05`, `SCI-04`):** Empirical out-of-sample residual bootstrap
  (2,000 draws, deterministic `seed=42`) producing 80% (`[q10, q90]`) and 95% (`[q2.5, q97.5]`)
  prediction intervals widened by $\sqrt{h}$ for forward horizons $h \in \{1, 2, 3\}$
  (`2024-25`, `2025-26`, `2026-27`).
- **Forecast artifact SHA-256:** `d7f3afb3b042954f377ead6aae1a70e87af8a4ea4d317cd99afe4fe40db4b994`
  (stored at `<DATA_ROOT>/processed/forecasts/phase3_boro_forecasts_v1.json`).

### Backtest summary (identical 5 chronological folds, 320 OOS observations)

| Model slug | Target (unit) | Role | MAE | RMSE | 80% Emp. Cov. | 95% Emp. Cov. | Beats baselines? |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| `boro-yield-seasonal-naive-v1` | `yield_t_ha` (`t/ha`) | Baseline | `0.1557` | `0.2273` | `80.6%` | `95.3%` | — |
| `boro-yield-ridge-v1` | `yield_t_ha` (`t/ha`) | Baseline (Linear/L2) | **`0.1510`** | **`0.2134`** | `80.6%` | `95.6%` | **Yes** (−6.1% RMSE vs naive) |
| `boro-yield-random-forest-v1` | `yield_t_ha` (`t/ha`) | Candidate ML | `0.1592` | `0.2217` | `81.9%` | `95.6%` | No (beats naive, trails Ridge) |
| `boro-area-seasonal-naive-v1` | `area_ha` (`ha`) | Baseline (`CROP-07`) | **`1,787`** | **`4,649`** | `80.9%` | `95.3%` | — |
| `boro-area-ridge-v1` | `area_ha` (`ha`) | Candidate (`CROP-07`) | `3,099` | `5,307` | `81.3%` | `94.7%` | No (acreage persistence wins) |

### Key scientific findings & documented limitations

1. **Regularized Ridge outperforms Random Forest on Boro yield:** With 12 historical seasons per
   district, pooled Ridge regression (`alpha=10.0`) on lagged yields + Boro Dec–May weather
   achieves the lowest out-of-sample MAE (`0.1510 t/ha`) and RMSE (`0.2134 t/ha`). The Random
   Forest model improves over seasonal-naive persistence (`0.2217` vs `0.2273 t/ha`) but does not
   beat Ridge; both are retained transparently in the UI so planners can inspect all baselines.
2. **Acreage persistence dominates linear area trends (`CROP-07`):** District Boro harvested area
   is strongly persistent year-to-year, so `boro-area-seasonal-naive-v1` (`RMSE 4,649 ha`)
   outperforms `boro-area-ridge-v1` (`RMSE 5,307 ha`).
3. **Climate inputs are reanalysis estimates:** NASA POWER 0.5° satellite/reanalysis values are
   sampled at COD-AB v03 district centroids and are not a substitute for BMD synoptic gauges.
4. **Forward weather assumption:** `2024-25` uses observed Dec 2024–May 2025 NASA POWER climate;
   `2025-26` and `2026-27` substitute each district's 2012–2025 historical climate normal.
5. **Non-causal (`supports_causal_claims = false`):** Models capture predictive correlations only
   and omit unobserved BADC irrigation pump and SRDI salinity series (planned for Phase 5).

---

## Active Phase 4 models — Coarse rice retail price (`MKT-03`)

- **Training & evaluation series:** National monthly mean coarse rice **retail** market price
  (`BDT/kg`) aggregated from WFP VAM / DAM Bangladesh Food Prices (`wfp-food-prices-bgd`,
  `CC BY-IGO 3.0`, **270** monthly observations across 63 reporting districts; Patuakhali `BD1078`
  is absent and kept `NULL`).
- **Evaluation protocol (`MKT-03`, `SCI-03`):** Strictly chronological 24-month rolling-origin
  out-of-sample evaluation with zero future leakage (verified by perturbation test
  `test_price_forecast_suite_has_no_future_leakage_and_validates_model_cards`).
- **Uncertainty quantification:** Empirical out-of-sample residual bootstrap (2,000 draws,
  `seed=20261227`) producing 80% and 95% intervals widened by $\sqrt{h}$ for $h = 1..12$ months.
- **Artifact:** `<DATA_ROOT>/processed/economics/rice_price_forecasts_v1.json` served read-only
  via `GET /api/v1/economics/forecasts` and inspectable in `/economics`.

| Model slug | Target (unit) | Role | OOS MAE | OOS RMSE | 80% Cov. | 95% Cov. | Beats baseline? |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| `rice-price-seasonal-naive-v1` | `rice_coarse_retail_bdt_kg` (`BDT/kg`) | Baseline | `3.6075` | `3.9115` | `83.3%` | `100.0%` | — |
| `rice-price-seasonal-ar-ridge-v1` | `rice_coarse_retail_bdt_kg` (`BDT/kg`) | Candidate (AR-Ridge) | **`0.6881`** | **`0.8535`** | `83.3%` | `100.0%` | **Yes** (−78.2% RMSE vs naive) |

- **Limitations:** Strictly models retail market prices (never farm-gate); purely univariate
  seasonal autoregressive specification that does not model import tariffs, PFDS procurement,
  exchange-rate shifts, or fuel shocks; `supports_causal_claims = false`; not peer-reviewed or
  government-certified.

---

## Active Phase 5 deterministic biophysical models (`WATER-01..03`, `ENV-03/04`, `LAND-04`)

- **FAO-56 Penman–Monteith ET0 & seasonal irrigation (`bdtwin_models.water`):** Computes monthly
  reference evapotranspiration (`ET0`) from 30-year (`1996–2025`) NASA POWER district-centroid
  climatology (`T2M`, `T2M_MIN`, `T2M_MAX`, `RH2M`, `WS2M`, `ALLSKY_SFC_SW_DWN`, `PRECTOTCORR`),
  crop water requirement `ETc = Kc × ET0` using published FAO-56 Table 12 single crop coefficients
  for Boro/Aman/Aus, USDA SCS effective rainfall, and gross seasonal irrigation volume using
  documented efficiency `η = 0.60` and BRRI/BBS harvested area (`2023-24` national Boro gross
  irrigation = `33.76 km³`). All records are labelled `estimated`; BADC minor-irrigation survey,
  BWDB river gauges (`WATER-04`), and groundwater piezometers (`WATER-05`) remain blocked.
- **30-year SPI-3 / SPEI-3 drought & heat stress (`ENV-03/04`):** Calendar-month-conditioned
  empirical Weibull normal quantiles calibrated across the 30-year (`1996–2025`) baseline;
  flowering heat-stress threshold `T_max > 35.0 °C`.
- **Preliminary topsoil rice suitability (`LAND-04`):** Derived from ISRIC SoilGrids 2.0 0–30 cm
  topsoil (`pH`, `SOC`, clay fraction, bulk density). Explicitly excludes coastal soil salinity
  (`salinity_ec_ds_m = NULL`, `BLOCKED` pending SRDI) and local hydraulic flood depth.

---

## Active Phase 6 policy simulation model (`bdtwin-policy-sim-fao33-v1`)

- **Scope & inputs (`SIM-01..07`, `REPRO-01/02`):** Deterministic 10-stage pipeline coupling
  real observed BRRI/BBS district/national crop baselines, FAO-56 water balance baselines, and
  FAOSTAT Bangladesh Rice Food Balance Sheets (`2010–2024`, `0.67` milled/paddy ratio) with
  explicit hypothetical policy & climate levers (rainfall Δ%, temperature Δ°C, irrigation
  efficiency target `η`, harvested area Δ%, fertilizer subsidy %, farm-gate price shock %).
- **Biophysical response approximations:** FAO Irrigation & Drainage Paper 33 rice yield
  response factor (`Ky = 1.20`), temperature ET0 elasticity (`+4.5%/°C`), and flowering
  heat-stress penalty (`-4.0%/°C` above baseline `T_max`).
- **Uncertainty quantification (`SCI-04`):** Deterministic 1,000-draw seeded Monte Carlo
  propagating Phase 3 baseline yield RMSE (`0.2134 t/ha`) plus ±25% parameter uncertainty on `Ky`
  and heat sensitivity (`±0.03` on irrigation efficiency `η`), producing ordered 80% and 95%
  intervals persisted in `simulation_outputs`.
- **Non-causal status (`SCI-05`):** `supports_causal_claims = false`, `data_nature = scenario`,
  `is_hypothetical = true`. Farm input costs (`ECON-02`) and MoF subsidy baselines (`FIN-01`)
  are transparent user assumptions; SRDI salinity and BWDB hydraulic/aquifer constraints remain
  excluded pending agency data agreements. Not scientifically peer-reviewed (`SCI-08`) or
  government-certified.

### All-district runs

- **Method:** each of the 64 districts is simulated alone from its own stored baseline, all read
  from one database snapshot. Every district uses the same seed.
- **Uniform coefficients:** the current engine uses mostly uniform national coefficients (heat,
  subsidy, area, price), so differences between districts mainly reflect baseline production and
  water balance. The map, the page and the brief all say so. `SIM-10` tracks estimating
  district-specific sensitivity.
- **National total:** the sum of the districts, draw by draw. District errors are therefore treated
  as fully correlated, which makes the national interval wide rather than narrow.
- **Difference from a national run:** "National (one combined baseline)" simulates the country as one
  unit. Its figures need not equal the sum of the districts.
- **Failures:** if a district has no usable baseline it fails with the reason, and no national total
  is given.
- **Not distinguishable from zero:** a district is marked when the 95% interval of its scenario
  includes its baseline. This reflects modelled parameter spread only. It is not a significance test
  and does not validate the engine.
