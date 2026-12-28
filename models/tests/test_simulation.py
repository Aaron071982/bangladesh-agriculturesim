"""Unit tests for Phase 6 deterministic policy simulation engine (SIM-03, REPRO-01, SCI-04/05)."""

from __future__ import annotations

import pytest

from bdtwin_models.simulation import (
    BaselineSnapshot,
    ScenarioParameters,
    run_policy_simulation,
)


def _baseline() -> BaselineSnapshot:
    return BaselineSnapshot(
        scope_code="BD5064",
        scope_name="Naogaon",
        crop_code="rice_boro",
        crop_name="Boro rice",
        target_period_label="2026-27",
        area_ha=192_000.0,
        yield_t_ha=4.45,
        etc_mm=710.0,
        precip_mm=220.0,
        effective_precip_mm=180.0,
        irrigation_efficiency=0.60,
        fbs_year=2023,
        fbs_production_kt=60601.0,
        fbs_import_kt=563.0,
        fbs_export_kt=15.0,
        fbs_domestic_supply_kt=60675.0,
        fbs_population_millions=171.5,
    )


def test_simulation_is_byte_identical_for_same_seed_repro01() -> None:
    params = ScenarioParameters(
        rainfall_delta_pct=-20.0,
        temp_delta_c=1.5,
        irrigation_efficiency_target=0.72,
        fertilizer_subsidy_pct=15.0,
    )
    r1 = run_policy_simulation(_baseline(), params, seed=20261228)
    r2 = run_policy_simulation(_baseline(), params, seed=20261228)
    assert r1 == r2
    assert r1["data_nature"] == "scenario"
    assert r1["is_hypothetical"] is True
    assert r1["supports_causal_claims"] is False


def test_simulation_directional_physics_and_ordered_uncertainty() -> None:
    drought = run_policy_simulation(
        _baseline(),
        ScenarioParameters(rainfall_delta_pct=-30.0, temp_delta_c=2.0),
        seed=42,
    )
    eff_gain = run_policy_simulation(
        _baseline(),
        ScenarioParameters(irrigation_efficiency_target=0.78),
        seed=42,
    )

    d_map = {m["metric_code"]: m for m in drought["metrics"]}
    e_map = {m["metric_code"]: m for m in eff_gain["metrics"]}

    # Drought + warming lowers yield & increases irrigation demand and import need.
    assert d_map["yield_t_ha"]["scenario_value"] < d_map["yield_t_ha"]["baseline_value"]
    assert (
        d_map["irrigation_volume_mcm"]["scenario_value"]
        > d_map["irrigation_volume_mcm"]["baseline_value"]
    )
    assert (
        d_map["national_rice_import_need_kt"]["scenario_value"]
        > d_map["national_rice_import_need_kt"]["baseline_value"]
    )

    # Higher irrigation efficiency lowers gross irrigation volume strictly.
    assert (
        e_map["irrigation_volume_mcm"]["scenario_value"]
        < e_map["irrigation_volume_mcm"]["baseline_value"]
    )

    # Every metric with intervals satisfies strict ordering (SCI-04).
    for m in drought["metrics"]:
        assert m["data_nature"] == "scenario"
        assert m["is_hypothetical"] is True
        if m["lower_95"] is not None:
            assert (
                m["lower_95"]
                <= m["lower_80"]
                <= m["scenario_value"]
                <= m["upper_80"]
                <= m["upper_95"]
            )


def test_simulation_rejects_out_of_bounds_parameters() -> None:
    with pytest.raises(ValueError, match="rainfall_delta_pct"):
        run_policy_simulation(_baseline(), ScenarioParameters(rainfall_delta_pct=-99.0))
    with pytest.raises(ValueError, match="irrigation_efficiency_target"):
        run_policy_simulation(_baseline(), ScenarioParameters(irrigation_efficiency_target=1.2))
