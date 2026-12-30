"""Pure statistical model drift and calibration monitoring (FCST-08).

Evaluates registered forecast models against realized observations (either the most recent
chronological evaluation window or newly arrived observations) without inventing missing data.
When too few realized pairs exist, status is explicitly ``insufficient_data`` and metrics stay
``None``.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum

import numpy as np
from pydantic import BaseModel, ConfigDict, Field


class DriftStatus(StrEnum):
    OK = "ok"
    WARNING = "warning"
    DRIFT_DETECTED = "drift_detected"
    INSUFFICIENT_DATA = "insufficient_data"


class DriftObservation(BaseModel):
    """One paired forecast vs realized observation used for drift and coverage evaluation."""

    model_config = ConfigDict(extra="forbid")

    period_label: str = Field(min_length=1, max_length=64)
    point_estimate: float
    actual_value: float
    lower_80: float
    upper_80: float
    lower_95: float
    upper_95: float


class DriftReport(BaseModel):
    """Deterministic drift and uncertainty-calibration audit for one forecast model."""

    model_config = ConfigDict(extra="forbid")

    model_slug: str
    unit: str
    status: DriftStatus
    evaluated_count: int = Field(ge=0)
    baseline_rmse: float | None = None
    baseline_mae: float | None = None
    recent_rmse: float | None = None
    recent_mae: float | None = None
    mean_bias: float | None = None
    rmse_ratio: float | None = None
    coverage_80_pct: float | None = None
    coverage_95_pct: float | None = None
    target_psi: float | None = None
    alerts: list[str] = Field(default_factory=list)
    methodology_note: str


def compute_psi(
    reference: Sequence[float],
    current: Sequence[float],
    *,
    bins: int = 5,
) -> float | None:
    """Compute quantile-binned Population Stability Index (PSI) between two distributions.

    Returns ``None`` when either sample has fewer than ``bins`` finite observations or the
    reference distribution has zero spread (cannot define non-degenerate quantile bins).
    """
    ref = np.asarray([x for x in reference if np.isfinite(x)], dtype=np.float64)
    cur = np.asarray([x for x in current if np.isfinite(x)], dtype=np.float64)
    if ref.size < max(bins, 5) or cur.size < max(bins, 5):
        return None
    if float(np.ptp(ref)) <= 1e-12:
        return None

    quantiles = np.linspace(0.0, 1.0, bins + 1)
    edges = np.unique(np.quantile(ref, quantiles))
    if edges.size < 3:
        return None
    edges[0] = -np.inf
    edges[-1] = np.inf

    ref_counts, _ = np.histogram(ref, bins=edges)
    cur_counts, _ = np.histogram(cur, bins=edges)

    eps = 1e-6
    ref_pct = np.clip(ref_counts / ref.size, eps, 1.0)
    cur_pct = np.clip(cur_counts / cur.size, eps, 1.0)
    psi = float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))
    return round(max(0.0, psi), 4)


def evaluate_model_drift(
    *,
    model_slug: str,
    unit: str,
    observations: Sequence[DriftObservation],
    baseline_rmse: float | None,
    baseline_mae: float | None = None,
    reference_actuals: Sequence[float] | None = None,
    min_observations: int = 5,
    rmse_warn_ratio: float = 1.25,
    rmse_drift_ratio: float = 1.50,
    psi_warn_threshold: float = 0.15,
    psi_drift_threshold: float = 0.25,
) -> DriftReport:
    """Evaluate forecast accuracy drift, interval coverage, and target distribution shift."""
    n = len(observations)
    methodology = (
        "Compares paired forecast residuals against recorded backtest RMSE/MAE, checks empirical "
        "80%/95% prediction-interval coverage, and computes quantile-binned PSI on realized "
        "targets when reference history is available. Statistical drift diagnostics only; not a "
        "substitute for independent scientific validation."
    )
    if n < min_observations:
        return DriftReport(
            model_slug=model_slug,
            unit=unit,
            status=DriftStatus.INSUFFICIENT_DATA,
            evaluated_count=n,
            baseline_rmse=round(baseline_rmse, 4) if baseline_rmse is not None else None,
            baseline_mae=round(baseline_mae, 4) if baseline_mae is not None else None,
            alerts=[
                f"Only {n} realized forecast pair(s) available; minimum {min_observations} "
                "required for drift assessment."
            ],
            methodology_note=methodology,
        )

    preds = np.asarray([o.point_estimate for o in observations], dtype=np.float64)
    actuals = np.asarray([o.actual_value for o in observations], dtype=np.float64)
    errors = preds - actuals

    recent_rmse = float(np.sqrt(np.mean(errors**2)))
    recent_mae = float(np.mean(np.abs(errors)))
    mean_bias = float(np.mean(errors))

    in_80 = sum(1 for o in observations if o.lower_80 <= o.actual_value <= o.upper_80)
    in_95 = sum(1 for o in observations if o.lower_95 <= o.actual_value <= o.upper_95)
    cov_80 = 100.0 * in_80 / n
    cov_95 = 100.0 * in_95 / n

    rmse_ratio: float | None = None
    if baseline_rmse is not None and baseline_rmse > 1e-12:
        rmse_ratio = recent_rmse / baseline_rmse

    target_psi: float | None = None
    if reference_actuals is not None:
        target_psi = compute_psi(reference_actuals, actuals.tolist())

    alerts: list[str] = []
    severity = 0  # 0=ok, 1=warning, 2=drift_detected

    if rmse_ratio is not None:
        if rmse_ratio >= rmse_drift_ratio:
            severity = max(severity, 2)
            alerts.append(
                f"RMSE ratio {rmse_ratio:.2f}x exceeds drift threshold ({rmse_drift_ratio:.2f}x)."
            )
        elif rmse_ratio >= rmse_warn_ratio:
            severity = max(severity, 1)
            alerts.append(
                f"RMSE ratio {rmse_ratio:.2f}x exceeds warning threshold ({rmse_warn_ratio:.2f}x)."
            )

    if cov_95 < 80.0:
        severity = max(severity, 2)
        alerts.append(f"Empirical 95% coverage dropped to {cov_95:.1f}% (<80%).")
    elif cov_95 < 88.0:
        severity = max(severity, 1)
        alerts.append(f"Empirical 95% coverage softened to {cov_95:.1f}% (<88%).")

    if cov_80 < 60.0:
        severity = max(severity, 2)
        alerts.append(f"Empirical 80% coverage dropped to {cov_80:.1f}% (<60%).")
    elif cov_80 < 70.0:
        severity = max(severity, 1)
        alerts.append(f"Empirical 80% coverage softened to {cov_80:.1f}% (<70%).")

    if target_psi is not None:
        if target_psi >= psi_drift_threshold:
            severity = max(severity, 2)
            alerts.append(
                f"Target distribution PSI {target_psi:.3f} >= {psi_drift_threshold:.2f} "
                "(significant shift)."
            )
        elif target_psi >= psi_warn_threshold:
            severity = max(severity, 1)
            alerts.append(
                f"Target distribution PSI {target_psi:.3f} >= {psi_warn_threshold:.2f} "
                "(moderate shift)."
            )

    status = (
        DriftStatus.DRIFT_DETECTED
        if severity == 2
        else DriftStatus.WARNING
        if severity == 1
        else DriftStatus.OK
    )

    return DriftReport(
        model_slug=model_slug,
        unit=unit,
        status=status,
        evaluated_count=n,
        baseline_rmse=round(baseline_rmse, 4) if baseline_rmse is not None else None,
        baseline_mae=round(baseline_mae, 4) if baseline_mae is not None else None,
        recent_rmse=round(recent_rmse, 4),
        recent_mae=round(recent_mae, 4),
        mean_bias=round(mean_bias, 4),
        rmse_ratio=round(rmse_ratio, 4) if rmse_ratio is not None else None,
        coverage_80_pct=round(cov_80, 2),
        coverage_95_pct=round(cov_95, 2),
        target_psi=target_psi,
        alerts=alerts,
        methodology_note=methodology,
    )
