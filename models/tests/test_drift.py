"""Unit tests for FCST-08 statistical model drift & calibration checks."""

from __future__ import annotations

import numpy as np

from bdtwin_models.drift import DriftObservation, DriftStatus, compute_psi, evaluate_model_drift


def _make_obs(
    errors: list[float], *, base: float = 4.2, half80: float = 0.25, half95: float = 0.45
) -> list[DriftObservation]:
    out: list[DriftObservation] = []
    for i, err in enumerate(errors):
        actual = base + 0.05 * i
        pred = actual + err
        out.append(
            DriftObservation(
                period_label=f"2023-{i + 1:02d}",
                point_estimate=pred,
                actual_value=actual,
                lower_80=pred - half80,
                upper_80=pred + half80,
                lower_95=pred - half95,
                upper_95=pred + half95,
            )
        )
    return out


def test_insufficient_data_never_fabricates_metrics() -> None:
    report = evaluate_model_drift(
        model_slug="boro-yield-ridge-v1",
        unit="t/ha",
        observations=_make_obs([0.1, -0.1]),
        baseline_rmse=0.2134,
        min_observations=5,
    )
    assert report.status is DriftStatus.INSUFFICIENT_DATA
    assert report.recent_rmse is None
    assert report.coverage_80_pct is None
    assert report.alerts


def test_well_calibrated_model_is_ok() -> None:
    obs = _make_obs([0.10, -0.12, 0.15, -0.08, 0.11, -0.14, 0.09, -0.10, 0.20, -0.18])
    ref = [4.2 + 0.05 * i for i in range(10)]
    report = evaluate_model_drift(
        model_slug="boro-yield-ridge-v1",
        unit="t/ha",
        observations=obs,
        baseline_rmse=0.21,
        baseline_mae=0.16,
        reference_actuals=ref,
    )
    assert report.status is DriftStatus.OK
    assert report.recent_rmse is not None and report.recent_rmse < 0.21
    assert report.coverage_80_pct == 100.0
    assert report.coverage_95_pct == 100.0
    assert report.target_psi is not None and report.target_psi < 0.05
    assert report.alerts == []


def test_rmse_spike_and_coverage_collapse_triggers_drift() -> None:
    obs = _make_obs([0.8, -0.7, 0.9, 0.6, -0.8, 0.75], half80=0.2, half95=0.35)
    report = evaluate_model_drift(
        model_slug="boro-yield-ridge-v1",
        unit="t/ha",
        observations=obs,
        baseline_rmse=0.21,
    )
    assert report.status is DriftStatus.DRIFT_DETECTED
    assert report.rmse_ratio is not None and report.rmse_ratio > 3.0
    assert report.coverage_95_pct == 0.0
    assert any("RMSE ratio" in a for a in report.alerts)
    assert any("95% coverage" in a for a in report.alerts)


def test_moderate_rmse_increase_triggers_warning() -> None:
    obs = _make_obs([0.28, -0.27, 0.26, -0.29, 0.27, -0.28], half80=0.35, half95=0.55)
    report = evaluate_model_drift(
        model_slug="boro-yield-ridge-v1",
        unit="t/ha",
        observations=obs,
        baseline_rmse=0.21,
    )
    assert report.status is DriftStatus.WARNING
    assert report.rmse_ratio is not None and 1.25 <= report.rmse_ratio < 1.50


def test_compute_psi_detects_distribution_shift() -> None:
    rng = np.random.default_rng(42)
    ref = rng.normal(4.0, 0.3, size=100).tolist()
    same = rng.normal(4.0, 0.3, size=100).tolist()
    shifted = rng.normal(4.9, 0.3, size=100).tolist()

    psi_same = compute_psi(ref, same)
    psi_shifted = compute_psi(ref, shifted)
    assert psi_same is not None and psi_same < 0.15
    assert psi_shifted is not None and psi_shifted > 0.25
    assert compute_psi([1.0, 1.0, 1.0, 1.0, 1.0], [1.0, 1.0, 1.0, 1.0, 1.0]) is None
    assert compute_psi([1.0, 2.0], [1.0, 2.0]) is None
