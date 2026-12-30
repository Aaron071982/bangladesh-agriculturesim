"""Read-only statistical model drift & calibration monitoring service (FCST-08).

Strictly SELECT-only so it executes safely under ``bdtwin_api_user``. Mirrors the pure-math
logic in ``bdtwin_models.drift`` without requiring NumPy in the API container.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db.models import Forecast, ModelVersion
from app.schemas.system import DriftStatusLiteral, DriftSummaryOut, ModelDriftItemOut

MIN_DRIFT_OBS = 5
RMSE_WARN_RATIO = 1.25
RMSE_DRIFT_RATIO = 1.50
PSI_WARN_THRESHOLD = 0.15
PSI_DRIFT_THRESHOLD = 0.25


def _quantile(sorted_vals: Sequence[float], q: float) -> float:
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = q * (n - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] * (1.0 - (pos - lo)) + sorted_vals[hi] * (pos - lo)


def compute_psi_pure(
    reference: Sequence[float],
    current: Sequence[float],
    *,
    bins: int = 5,
) -> float | None:
    """Pure-stdlib quantile-binned Population Stability Index."""
    ref = sorted(x for x in reference if math.isfinite(x))
    cur = [x for x in current if math.isfinite(x)]
    if len(ref) < max(bins, 5) or len(cur) < max(bins, 5):
        return None
    if (ref[-1] - ref[0]) <= 1e-12:
        return None

    raw_edges = [_quantile(ref, i / bins) for i in range(bins + 1)]
    edges: list[float] = []
    for e in raw_edges:
        if not edges or e > edges[-1] + 1e-12:
            edges.append(e)
    if len(edges) < 3:
        return None
    edges[0] = -math.inf
    edges[-1] = math.inf

    num_bins = len(edges) - 1

    def _hist(vals: Sequence[float]) -> list[int]:
        counts = [0] * num_bins
        for v in vals:
            for b in range(num_bins):
                if edges[b] <= v < edges[b + 1] or (b == num_bins - 1 and v == edges[b + 1]):
                    counts[b] += 1
                    break
        return counts

    ref_c = _hist(ref)
    cur_c = _hist(cur)
    eps = 1e-6
    psi = 0.0
    for rc, cc in zip(ref_c, cur_c, strict=True):
        rp = max(eps, rc / len(ref))
        cp = max(eps, cc / len(cur))
        psi += (cp - rp) * math.log(cp / rp)
    return round(max(0.0, psi), 4)


def _extract_baseline_metric(metrics: dict[str, object], key: str) -> float | None:
    val = metrics.get(key)
    if isinstance(val, (int, float)) and math.isfinite(float(val)):
        return float(val)
    overall = metrics.get("overall")
    if isinstance(overall, dict):
        nested = overall.get(key)
        if isinstance(nested, (int, float)) and math.isfinite(float(nested)):
            return float(nested)
    return None


_METHODOLOGY_NOTE = (
    "Evaluates realized forecast errors against recorded backtest RMSE/MAE, empirical "
    "80%/95% interval coverage, and quantile-binned target PSI. Prefers live forward "
    "forecasts with realized observations when present; otherwise evaluates the most "
    "recent chronological backtest fold against earlier folds. Automated statistical "
    "monitoring only - not independent scientific validation."
)


def _select_eval_window(
    rows: Sequence[Forecast],
) -> tuple[
    Literal["live_realized", "latest_backtest_fold", "none"],
    list[Forecast],
    list[float] | None,
    str | None,
]:
    live_rows = [r for r in rows if not r.is_backtest]
    backtest_rows = [r for r in rows if r.is_backtest]
    if len(live_rows) >= MIN_DRIFT_OBS:
        latest_label = live_rows[-1].period_label
        eval_rows = [r for r in live_rows if r.period_label == latest_label]
        if len(eval_rows) < MIN_DRIFT_OBS:
            eval_rows = list(live_rows)
            eval_period = f"{live_rows[0].period_label}..{latest_label}"
        else:
            eval_period = latest_label
        ref_vals = [float(r.actual_value) for r in backtest_rows if r.actual_value is not None]
        ref_out: list[float] | None = ref_vals if len(ref_vals) >= MIN_DRIFT_OBS else None
        return "live_realized", eval_rows, ref_out, eval_period
    if backtest_rows:
        latest_label = backtest_rows[-1].period_label
        eval_rows = [r for r in backtest_rows if r.period_label == latest_label]
        earlier = [
            float(r.actual_value)
            for r in backtest_rows
            if r.period_label != latest_label and r.actual_value is not None
        ]
        ref_earlier: list[float] | None = earlier if len(earlier) >= MIN_DRIFT_OBS else None
        return "latest_backtest_fold", eval_rows, ref_earlier, latest_label
    return "none", [], None, None


def _classify_drift(
    *,
    rmse_ratio: float | None,
    cov_80: float,
    cov_95: float,
    target_psi: float | None,
) -> tuple[DriftStatusLiteral, list[str]]:
    alerts: list[str] = []
    severity = 0
    if rmse_ratio is not None:
        if rmse_ratio >= RMSE_DRIFT_RATIO:
            severity = max(severity, 2)
            alerts.append(
                f"RMSE ratio {rmse_ratio:.2f}x exceeds drift threshold ({RMSE_DRIFT_RATIO:.2f}x)."
            )
        elif rmse_ratio >= RMSE_WARN_RATIO:
            severity = max(severity, 1)
            alerts.append(
                f"RMSE ratio {rmse_ratio:.2f}x exceeds warning threshold ({RMSE_WARN_RATIO:.2f}x)."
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
        if target_psi >= PSI_DRIFT_THRESHOLD:
            severity = max(severity, 2)
            alerts.append(f"Target distribution PSI {target_psi:.3f} >= {PSI_DRIFT_THRESHOLD:.2f}.")
        elif target_psi >= PSI_WARN_THRESHOLD:
            severity = max(severity, 1)
            alerts.append(f"Target distribution PSI {target_psi:.3f} >= {PSI_WARN_THRESHOLD:.2f}.")
    status: DriftStatusLiteral = (
        "drift_detected" if severity == 2 else "warning" if severity == 1 else "ok"
    )
    return status, alerts


def _evaluate_one_model(session: Session, mv: ModelVersion) -> ModelDriftItemOut:
    rows = session.scalars(
        select(Forecast)
        .where(Forecast.model_version_id == mv.id, Forecast.actual_value.is_not(None))
        .order_by(Forecast.period_start, Forecast.id)
    ).all()
    window_type, eval_rows, ref_actuals, eval_period = _select_eval_window(rows)
    baseline_rmse = _extract_baseline_metric(mv.backtest_metrics, "rmse")
    baseline_mae = _extract_baseline_metric(mv.backtest_metrics, "mae")

    if len(eval_rows) < MIN_DRIFT_OBS:
        return ModelDriftItemOut(
            model_slug=mv.slug,
            model_name=mv.name,
            algorithm=mv.algorithm,
            crop_code=mv.crop.code,
            target_variable=mv.target_variable,
            unit=mv.target_unit,
            status="insufficient_data",
            evaluation_window_type=window_type,
            evaluation_period=eval_period,
            evaluated_count=len(eval_rows),
            baseline_rmse=round(baseline_rmse, 4) if baseline_rmse is not None else None,
            baseline_mae=round(baseline_mae, 4) if baseline_mae is not None else None,
            alerts=[
                f"Only {len(eval_rows)} realized forecast pair(s) available; "
                f"minimum {MIN_DRIFT_OBS} required."
            ],
            methodology_note=_METHODOLOGY_NOTE,
        )

    errors = [
        float(r.point_estimate) - float(r.actual_value)
        for r in eval_rows
        if r.actual_value is not None
    ]
    actuals = [float(r.actual_value) for r in eval_rows if r.actual_value is not None]
    recent_rmse = math.sqrt(sum(e * e for e in errors) / len(errors))
    recent_mae = sum(abs(e) for e in errors) / len(errors)
    mean_bias = sum(errors) / len(errors)
    in_80 = sum(
        1
        for r in eval_rows
        if r.actual_value is not None and r.lower_80 <= r.actual_value <= r.upper_80
    )
    in_95 = sum(
        1
        for r in eval_rows
        if r.actual_value is not None and r.lower_95 <= r.actual_value <= r.upper_95
    )
    cov_80 = 100.0 * in_80 / len(errors)
    cov_95 = 100.0 * in_95 / len(errors)
    rmse_ratio = (
        recent_rmse / baseline_rmse if baseline_rmse is not None and baseline_rmse > 1e-12 else None
    )
    target_psi = compute_psi_pure(ref_actuals, actuals) if ref_actuals else None
    status, alerts = _classify_drift(
        rmse_ratio=rmse_ratio, cov_80=cov_80, cov_95=cov_95, target_psi=target_psi
    )
    return ModelDriftItemOut(
        model_slug=mv.slug,
        model_name=mv.name,
        algorithm=mv.algorithm,
        crop_code=mv.crop.code,
        target_variable=mv.target_variable,
        unit=mv.target_unit,
        status=status,
        evaluation_window_type=window_type,
        evaluation_period=eval_period,
        evaluated_count=len(errors),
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
        methodology_note=_METHODOLOGY_NOTE,
    )


def evaluate_all_models_drift(session: Session) -> DriftSummaryOut:
    """Evaluate drift & calibration status across every active registered ModelVersion."""
    models = session.scalars(
        select(ModelVersion)
        .options(joinedload(ModelVersion.crop))
        .where(ModelVersion.is_active.is_(True))
        .order_by(ModelVersion.slug)
    ).all()
    items = [_evaluate_one_model(session, mv) for mv in models]
    ok_count = sum(1 for i in items if i.status == "ok")
    warn_count = sum(1 for i in items if i.status == "warning")
    drift_count = sum(1 for i in items if i.status == "drift_detected")
    insuff_count = sum(1 for i in items if i.status == "insufficient_data")

    overall: DriftStatusLiteral
    if not items or insuff_count == len(items):
        overall = "insufficient_data"
    elif drift_count > 0:
        overall = "drift_detected"
    elif warn_count > 0:
        overall = "warning"
    else:
        overall = "ok"

    return DriftSummaryOut(
        checked_at=datetime.now(UTC),
        overall_status=overall,
        models_checked=len(items),
        ok_count=ok_count,
        warning_count=warn_count,
        drift_count=drift_count,
        insufficient_data_count=insuff_count,
        models=items,
        disclaimer=(
            "Automated statistical drift diagnostics (FCST-08). Does not constitute independent "
            "scientific validation (SCI-08) or imply causal policy validity."
        ),
    )
