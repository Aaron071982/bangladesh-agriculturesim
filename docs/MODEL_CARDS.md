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
