# Model cards

**No models are implemented, trained or served in Phase 1.**

Every model must have a card that validates against `bdtwin_models.model_card.ModelCard`
before its outputs may be stored or displayed. Required content:

| Field | Requirement |
| --- | --- |
| `model_id`, `version`, `algorithm` | Identity and method (e.g. seasonal naive, linear regression, XGBoost) |
| `output_nature` | `estimated`, `forecast` or `scenario` — shown to users with every value |
| `target` | Variable name, **unit**, source dataset slug |
| `features` | ≥ 1; each with unit and source dataset slug |
| `training_start`, `training_end` | Training window (end after start) |
| `split_strategy` | Chronological only: holdout, expanding window, rolling window, blocked temporal CV — random splits are not allowed |
| `metrics` | ≥ 1; name, value, unit, evaluation period (e.g. MAE, RMSE, per-region error) |
| `uncertainty_method` | e.g. residual bootstrap, quantile regression, ensemble spread |
| `limitations` | ≥ 1 documented limitation |
| `supports_causal_claims` | `false` by default; `true` requires cited identification evidence |

Template for the first planned model (Phase 2, to be completed when trained):

```yaml
model_id: crop-yield-baseline
version: TBD
algorithm: seasonal naive (baseline) and XGBoost (comparison)
output_nature: forecast
target: { name: yield, unit: t/ha, source_dataset_slug: TBD (verified BBS series) }
features: TBD
training_start: TBD
training_end: TBD
split_strategy: expanding_window
metrics: TBD (MAE, RMSE in t/ha; per-district error)
uncertainty_method: TBD
limitations: TBD
supports_causal_claims: false
```
