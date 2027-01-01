"""All-district scenario batches: one run per district, then one national total."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from collections import deque
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import redis
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from alembic import command
from app.config import Settings
from app.db.models import (
    AdminUnit,
    AuditEvent,
    BoundaryVersion,
    Crop,
    Observation,
    Scenario,
    SimulationOutput,
    SimulationRun,
    WaterBalanceRecord,
)
from app.db.session import get_sessionmaker
from app.domain import (
    ForecastHorizonType,
    PublicationAudience,
    ScenarioScope,
    SimulationRunKind,
    SimulationRunStatus,
    UserRole,
)
from app.errors import ConflictError
from app.services import object_storage, simulation_batch
from app.services.auth import Actor
from app.services.simulation_batch import (
    finalize_batch,
    process_run,
    reconcile_batches,
    request_run,
)
from app.services.simulation_engine import (
    SIMULATION_MC_DRAWS,
    SimBaseline,
    SimParameters,
    _metric_row,
    execute_simulation,
)
from app.services.simulation_inputs import load_crop_water
from app.worker import scenarios as worker
from tests.conftest import alembic_config
from tests.metric_fixtures import MetricData, add_version, seed_baseline

pytestmark = pytest.mark.integration

SEED = 20261228
PARAMETERS = {"rainfall_delta_pct": -20.0, "temp_delta_c": 1.5, "fertilizer_subsidy_pct": 15.0}
DISTRICTS = 4
ACTOR = Actor(actor_id="tester", role=UserRole.POLICY_ANALYST, authenticated=True)
Outputs = dict[str, tuple[float | None, ...]]


class Killed(BaseException):
    """Stands for the worker process dying: nothing in the code under test may catch it."""


@pytest.fixture
def data(demo_loaded: Session) -> MetricData:
    return seed_baseline(demo_loaded)


@pytest.fixture
def other(demo_loaded: Session) -> Iterator[Session]:
    """A second worker's session."""
    with get_sessionmaker()() as session:
        yield session


def _scenario(
    db: Session,
    scope: ScenarioScope = ScenarioScope.ALL_DISTRICTS,
    district: str | None = None,
) -> Scenario:
    number = db.scalar(select(func.count(Scenario.id)))
    scenario = Scenario(
        slug=f"scen-{number}",
        name="Dry and hot",
        scope=scope,
        boundary_version_id=db.scalars(select(BoundaryVersion.id)).one(),
        admin_unit_id=db.scalar(select(AdminUnit.id).where(AdminUnit.code == district)),
        crop_id=db.scalars(select(Crop.id)).one(),
        target_period_label="2026-27",
        horizon_type=ForecastHorizonType.NEAR_TERM_2026_2028,
        parameters=PARAMETERS,
        assumptions=[],
        created_by="tester",
        created_role=UserRole.POLICY_ANALYST,
        is_demo=True,
    )
    db.add(scenario)
    db.commit()
    return scenario


def _request(db: Session, scenario: Scenario | None = None) -> int:
    run = request_run(
        db, scenario or _scenario(db), PublicationAudience.PUBLIC, seed=SEED, actor=ACTOR
    )
    db.commit()
    return run.id


def _drain(db: Session, ids: list[int]) -> None:
    pending = deque(ids)
    while pending:
        pending.extend(process_run(db, pending.popleft()))


def _run(db: Session, run_id: int) -> SimulationRun:
    run = db.get(SimulationRun, run_id, populate_existing=True)
    assert run is not None
    return run


def _children(db: Session, parent_id: int) -> list[SimulationRun]:
    return list(
        db.scalars(
            select(SimulationRun)
            .where(SimulationRun.parent_run_id == parent_id)
            .order_by(SimulationRun.id)
            .execution_options(populate_existing=True)
        )
    )


def _outputs(db: Session, run_id: int) -> Outputs:
    rows = db.scalars(
        select(SimulationOutput)
        .where(SimulationOutput.run_id == run_id)
        .execution_options(populate_existing=True)
    )
    return {
        o.metric_code: (
            o.baseline_value,
            o.scenario_value,
            o.delta_value,
            o.delta_pct,
            o.lower_80,
            o.upper_80,
            o.lower_95,
            o.upper_95,
        )
        for o in rows
    }


def _finished_batch(db: Session) -> int:
    parent_id = _request(db)
    _drain(db, [parent_id])
    assert _run(db, parent_id).status is SimulationRunStatus.SUCCEEDED
    return parent_id


def _kill_when(monkeypatch: pytest.MonkeyPatch, name: str, after: int = 0) -> Callable[[], None]:
    """Let `name` run `after` times, then die in it. Returns a function that undoes this."""
    real, calls = getattr(simulation_batch, name), iter(range(after))

    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if next(calls, None) is None:
            raise Killed
        return real(*args, **kwargs)

    monkeypatch.setattr(simulation_batch, name, wrapper)
    return lambda: monkeypatch.setattr(simulation_batch, name, real)


# --- Results ---------------------------------------------------------------------------------


def test_child_equals_standalone_run_with_same_seed(data: MetricData) -> None:
    db = data.db
    alone = _request(db, _scenario(db, ScenarioScope.SINGLE, "DEMO-A2"))
    _drain(db, [alone])
    child = next(
        c for c in _children(db, _finished_batch(db)) if c.admin_unit_id == data.unit("DEMO-A2").id
    )
    expected = {k: v for k, v in _outputs(db, alone).items() if not k.startswith("national_")}
    assert len(expected) == 7
    assert _outputs(db, child.id) == expected


def test_batch_is_reproducible(data: MetricData) -> None:
    db = data.db
    first, second = _finished_batch(db), _finished_batch(db)
    assert _outputs(db, first) == _outputs(db, second)
    assert [_outputs(db, c.id) for c in _children(db, first)] == [
        _outputs(db, c.id) for c in _children(db, second)
    ]


def test_national_totals(data: MetricData) -> None:
    db = data.db
    parent_id = _finished_batch(db)
    national = _outputs(db, parent_id)
    children = [_outputs(db, c.id) for c in _children(db, parent_id)]
    assert len(children) == DISTRICTS
    assert len(national) == 10
    for side in (0, 1):

        def total(code: str, side: int = side) -> float:
            return sum(float(c[code][side] or 0.0) for c in children)

        def nat(code: str, side: int = side) -> float:
            value = national[code][side]
            assert value is not None
            return value

        area = total("area_ha")
        assert nat("area_ha") == pytest.approx(area)
        assert nat("production_mt") == pytest.approx(total("production_mt"))
        assert nat("irrigation_volume_mcm") == pytest.approx(total("irrigation_volume_mcm"))
        assert nat("fiscal_subsidy_outlay_m_bdt") == pytest.approx(
            total("fiscal_subsidy_outlay_m_bdt"), abs=1e-3
        )
        assert nat("yield_t_ha") == pytest.approx(nat("production_mt") / area, abs=1e-3)
        depth = nat("irrigation_volume_mcm") * 1e6 / (area * 1e4) * 1000
        assert nat("gross_irrigation_mm") == pytest.approx(depth, abs=0.01)
        margin = sum(
            float(c["gross_margin_bdt_ha"][side] or 0) * float(c["area_ha"][side] or 0)
            for c in children
        )
        assert nat("gross_margin_bdt_ha") == pytest.approx(margin / area, abs=0.01)
    lost = (float(national["production_mt"][2] or 0) / 0.67) / 1000
    assert national["national_rice_import_need_kt"][1] == pytest.approx(563.0 - lost, abs=1e-3)


def test_national_interval_adds_draws_index_by_index(data: MetricData) -> None:
    db = data.db
    parent_id = _finished_batch(db)
    summed = [0.0] * SIMULATION_MC_DRAWS
    for child in _children(db, parent_id):
        assert child.baseline_json is not None
        result = execute_simulation(
            SimBaseline(**child.baseline_json),
            SimParameters(**PARAMETERS),
            seed=SEED,
            include_draws=True,
        )
        summed = [a + b for a, b in zip(summed, result["draws"]["prod"], strict=True)]
    summed.sort()
    position = 0.9 * (SIMULATION_MC_DRAWS - 1)
    low = int(position)
    expected = summed[low] + (position - low) * (summed[low + 1] - summed[low])
    assert _outputs(db, parent_id)["production_mt"][5] == pytest.approx(expected, abs=1e-3)


def test_child_outputs_and_reads_name_their_district(data: MetricData, client: TestClient) -> None:
    db = data.db
    child = next(
        c for c in _children(db, _finished_batch(db)) if c.admin_unit_id == data.unit("DEMO-B1").id
    )
    units = db.scalars(
        select(SimulationOutput.admin_unit_id).where(SimulationOutput.run_id == child.id)
    )
    assert set(units) == {data.unit("DEMO-B1").id}
    body = client.get(f"/api/v1/scenarios/runs/{child.id}").json()["data"]
    assert body["scope_code"] == "DEMO-B1"
    assert body["food_security_risk"] is None
    assert not [o for o in body["outputs"] if o["metric_code"].startswith("national_")]
    brief = client.get(f"/api/v1/scenarios/runs/{child.id}/brief").text
    assert "DEMO-B1" in brief
    assert "NATIONAL" not in brief


def test_default_engine_output_unchanged() -> None:
    baseline = SimBaseline(
        scope_code="X1",
        scope_name="Test",
        crop_code="rice_boro",
        crop_name="Boro rice",
        target_period_label="2026-27",
        area_ha=120000.0,
        yield_t_ha=4.35,
        etc_mm=705.0,
        precip_mm=230.0,
        effective_precip_mm=195.0,
        irrigation_efficiency=0.6,
        fbs_year=2023,
        fbs_production_kt=60601.0,
        fbs_import_kt=563.0,
        fbs_export_kt=15.0,
        fbs_domestic_supply_kt=60675.0,
    )
    params = SimParameters(
        rainfall_delta_pct=-20,
        temp_delta_c=1.5,
        irrigation_efficiency_target=0.72,
        irrigated_area_change_pct=-4,
        fertilizer_subsidy_pct=15,
        farm_gate_price_shock_pct=5,
    )
    out = json.dumps(execute_simulation(baseline, params, seed=7), sort_keys=True)
    # Recorded before the engine learned to return its draws.
    assert (
        hashlib.sha256(out.encode()).hexdigest()
        == "81e047f3e39099851dbc284be5fc838754971f340f756e80848ff0f18ffd842c"
    )


# --- Inputs ----------------------------------------------------------------------------------


def test_ingestion_between_children_does_not_change_inputs(data: MetricData) -> None:
    db = data.db
    expected = _outputs(db, _finished_batch(db))
    parent_id = _request(db)
    queued = process_run(db, parent_id)
    _drain(db, queued[:1])
    for n, code in enumerate(("DEMO-A1", "DEMO-A2", "DEMO-B1", "DEMO-B2"), start=1):
        data.crop_value(code, 2024, n * 10.0, "area_ha")
        data.crop_value(code, 2024, n * 90.0, "production_mt")
    _drain(db, queued[1:])
    assert _outputs(db, parent_id) == expected
    _drain(db, [_request(db)])
    latest = db.scalars(select(SimulationRun.id).where(SimulationRun.parent_run_id.is_(None)))
    assert _outputs(db, max(latest)) != expected


@pytest.mark.parametrize("district", ["DEMO-A1", None])
def test_checksums_of_a_single_run_match_its_inputs(data: MetricData, district: str | None) -> None:
    db = data.db
    run_id = _request(db, _scenario(db, ScenarioScope.SINGLE, district))
    for dataset in data.datasets.values():  # new data arrives before the run starts
        dataset.checksum_sha256 = "b" * 64
    db.commit()
    _drain(db, [run_id])
    run = _run(db, run_id)
    assert run.status is SimulationRunStatus.SUCCEEDED
    assert set(run.dataset_checksums.values()) == {"b" * 64}


def test_baseline_checksums_match_inputs_used(data: MetricData) -> None:
    db = data.db
    parent_id = _request(db)
    for dataset in data.datasets.values():  # new data arrives before the batch starts
        dataset.checksum_sha256 = "b" * 64
    db.commit()
    _drain(db, [parent_id])
    parent = _run(db, parent_id)
    assert parent.baseline_json is not None
    assert parent.baseline_json["food_balance"]["year"] == 2023
    for run in (parent, *_children(db, parent_id)):
        assert set(run.dataset_checksums.values()) == {"b" * 64}
        assert run.baseline_json is not None
        packed = json.dumps(run.baseline_json, sort_keys=True, separators=(",", ":"))
        assert run.baseline_sha256 == hashlib.sha256(packed.encode()).hexdigest()


def test_inputs_come_from_one_snapshot(
    data: MetricData, other: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = data.db
    parent_id = _request(db)
    real = load_crop_water

    def load_after_an_ingestion(session: Session, scenario: Scenario) -> Any:
        other.execute(text("UPDATE observations SET value = value * 2"))
        other.execute(text("UPDATE datasets SET checksum_sha256 = repeat('c', 64)"))
        other.commit()
        return real(session, scenario)

    monkeypatch.setattr(simulation_batch, "load_crop_water", load_after_an_ingestion)
    _drain(db, [parent_id])
    assert _outputs(db, parent_id)["area_ha"][0] == 10000.0
    assert set(_run(db, parent_id).dataset_checksums.values()) != {"c" * 64}


def test_changed_stored_baseline_is_refused(data: MetricData) -> None:
    db = data.db
    parent_id = _request(db)
    queued = process_run(db, parent_id)
    child = _run(db, queued[0])
    assert child.baseline_json is not None
    child.baseline_json = {**child.baseline_json, "area_ha": 1.0}
    db.commit()
    _drain(db, queued)
    assert _run(db, queued[0]).status is SimulationRunStatus.FAILED


def test_failed_district_makes_national_null_with_count(data: MetricData) -> None:
    db = data.db
    for row in db.scalars(
        select(WaterBalanceRecord).where(
            WaterBalanceRecord.admin_unit_id == data.unit("DEMO-A2").id
        )
    ):
        db.delete(row)
    db.commit()
    parent_id = _request(db)
    _drain(db, [parent_id])
    parent = _run(db, parent_id)
    failed = [c for c in _children(db, parent_id) if c.status is SimulationRunStatus.FAILED]
    assert [c.admin_unit_id for c in failed] == [data.unit("DEMO-A2").id]
    assert "water balance" in (failed[0].error_message or "")
    assert parent.status is SimulationRunStatus.SUCCEEDED
    assert parent.summary_json is not None
    assert parent.summary_json["districts_failed"] == 1
    assert "1 of 4" in parent.summary_json["national_null_reason"]
    national = _outputs(db, parent_id)
    assert len(national) == 10
    assert {v for row in national.values() for v in row} == {None}


def test_missing_food_balance_fails_the_batch(data: MetricData) -> None:
    db = data.db
    db.execute(text("DELETE FROM food_balance_records"))
    db.commit()
    parent_id = _request(db)
    _drain(db, [parent_id])
    parent = _run(db, parent_id)
    assert parent.status is SimulationRunStatus.FAILED
    assert "food balance" in (parent.error_message or "")
    assert _children(db, parent_id) == []


def test_every_district_failing_fails_the_batch(data: MetricData) -> None:
    db = data.db
    for row in db.scalars(select(Observation)):
        row.value = None
    db.commit()
    parent_id = _request(db)
    _drain(db, [parent_id])
    assert _run(db, parent_id).status is SimulationRunStatus.FAILED
    assert _outputs(db, parent_id) == {}


# --- Crashes and repeats ---------------------------------------------------------------------


def _assert_complete(db: Session, parent_id: int) -> None:
    children = _children(db, parent_id)
    assert len({c.admin_unit_id for c in children}) == len(children) == DISTRICTS
    assert {c.status for c in children} == {SimulationRunStatus.SUCCEEDED}
    assert _run(db, parent_id).status is SimulationRunStatus.SUCCEEDED
    assert len(_outputs(db, parent_id)) == 10
    completed = db.scalar(
        select(func.count(AuditEvent.id)).where(AuditEvent.action == "scenario.batch_completed")
    )
    assert completed == 1


@pytest.mark.parametrize(
    ("dies_in", "after"),
    [
        ("load_crop_water", 0),  # parent claimed, no children yet
        ("execute_simulation", 0),  # first child started
        ("execute_simulation", 2),  # two of four done
        ("finalize_batch", 3),  # all done, total never made
    ],
)
def test_batch_finishes_after_the_worker_dies(
    data: MetricData, other: Session, monkeypatch: pytest.MonkeyPatch, dies_in: str, after: int
) -> None:
    parent_id = _request(data.db)
    revive = _kill_when(monkeypatch, dies_in, after)
    with pytest.raises(Killed):
        _drain(data.db, [parent_id])
    data.db.rollback()
    revive()
    _drain(other, reconcile_batches(other))
    _assert_complete(other, parent_id)
    assert reconcile_batches(other) == []


def test_child_that_always_crashes_fails_after_3_attempts(
    data: MetricData, other: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    parent_id = _request(data.db)
    queued = process_run(data.db, parent_id)
    revive = _kill_when(monkeypatch, "execute_simulation")
    for _ in range(3):
        with pytest.raises(Killed):
            process_run(data.db, queued[0])
        data.db.rollback()
    revive()
    _drain(other, reconcile_batches(other))
    bad = _run(other, queued[0])
    assert (bad.status, bad.attempts) == (SimulationRunStatus.FAILED, 3)
    assert "3 attempts" in (bad.error_message or "")
    assert _run(other, parent_id).status is SimulationRunStatus.SUCCEEDED
    assert _outputs(other, parent_id)["production_mt"][1] is None
    failures = other.scalars(
        select(AuditEvent.resource_id).where(AuditEvent.action == "scenario.run_failed")
    ).all()
    assert failures == [str(queued[0])]


def test_child_error_is_retried(data: MetricData, monkeypatch: pytest.MonkeyPatch) -> None:
    db, calls = data.db, iter([1])
    parent_id = _request(db)
    queued = process_run(db, parent_id)

    def flaky(*args: Any, **kwargs: Any) -> Any:
        if next(calls, None):
            raise RuntimeError("database went away")
        return execute_simulation(*args, **kwargs)

    monkeypatch.setattr(simulation_batch, "execute_simulation", flaky)
    assert process_run(db, queued[0]) == [queued[0]]
    _drain(db, queued)
    _assert_complete(db, parent_id)


def test_redelivered_runs_are_skipped(data: MetricData) -> None:
    db = data.db
    parent_id = _finished_batch(db)
    before = [(c.attempts, _outputs(db, c.id)) for c in _children(db, parent_id)]
    for run_id in [parent_id, *(c.id for c in _children(db, parent_id))]:
        assert process_run(db, run_id) == []
    assert finalize_batch(db, parent_id) is False
    assert [(c.attempts, _outputs(db, c.id)) for c in _children(db, parent_id)] == before
    _assert_complete(db, parent_id)


class _Paused:
    """Runs one delivery in a thread and holds it inside the simulation."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, run_id: int) -> None:
        self.started, self.release = threading.Event(), threading.Event()
        self.error: BaseException | None = None
        first = iter([1])

        def slow(*args: Any, **kwargs: Any) -> Any:
            if next(first, None):
                self.started.set()
                assert self.release.wait(20)
            return execute_simulation(*args, **kwargs)

        monkeypatch.setattr(simulation_batch, "execute_simulation", slow)

        def work() -> None:
            try:
                with get_sessionmaker()() as session:
                    process_run(session, run_id)
            except Exception as exc:
                self.error = exc

        self.thread = threading.Thread(target=work)
        self.thread.start()
        assert self.started.wait(20)

    def finish(self) -> None:
        self.release.set()
        self.thread.join(20)
        assert not self.thread.is_alive()


def test_concurrent_delivery_while_first_is_paused(
    data: MetricData, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = data.db
    parent_id = _request(db)
    queued = process_run(db, parent_id)
    paused = _Paused(monkeypatch, queued[0])
    try:
        assert process_run(db, queued[0]) == []
        _drain(db, reconcile_batches(db))
        assert _run(db, queued[0]).attempts == 1
        assert _run(db, queued[0]).status is SimulationRunStatus.RUNNING
        assert _run(db, parent_id).status is SimulationRunStatus.RUNNING
        db.rollback()
    finally:
        paused.finish()
    assert paused.error is None
    assert _run(db, queued[0]).attempts == 1
    assert len(_outputs(db, queued[0])) == 7
    _assert_complete(db, parent_id)


def test_owner_connection_loss_releases_the_claim(
    data: MetricData, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = data.db
    parent_id = _request(db)
    queued = process_run(db, parent_id)
    paused = _Paused(monkeypatch, queued[0])
    try:
        owners = db.scalars(
            text(
                "SELECT pid FROM pg_locks WHERE locktype = 'advisory' AND granted "
                "AND classid = :lock_class AND objid = :run_id AND database = "
                "(SELECT oid FROM pg_database WHERE datname = current_database())"
            ),
            {"lock_class": simulation_batch.RUN_LOCK_CLASS, "run_id": queued[0]},
        ).all()
        assert len(owners) == 1  # only the paused worker may be cut off
        db.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": owners[0]})
        db.commit()
        _drain(db, queued)
        done = _outputs(db, queued[0])
        assert len(done) == 7
        assert _run(db, queued[0]).attempts == 2
        db.rollback()
    finally:
        paused.finish()
    assert _outputs(db, queued[0]) == done  # the late first owner wrote nothing
    _assert_complete(db, parent_id)


# --- Requests, queue and artifacts -----------------------------------------------------------


@pytest.mark.parametrize(
    ("scope", "kind"),
    [
        (ScenarioScope.SINGLE, SimulationRunKind.SINGLE),
        (ScenarioScope.ALL_DISTRICTS, SimulationRunKind.BATCH),
    ],
)
def test_deferred_and_repeated_runs_keep_scope(
    data: MetricData, client: TestClient, scope: ScenarioScope, kind: SimulationRunKind
) -> None:
    scenario = _scenario(data.db, scope)
    for _ in range(2):
        r = client.post(f"/api/v1/scenarios/{scenario.id}/runs?sync=true", json={"seed": 5})
        assert r.status_code == 200, r.text
        run = _run(data.db, r.json()["data"]["id"])
        assert (run.run_kind, run.status) == (kind, SimulationRunStatus.SUCCEEDED)
        assert len(_children(data.db, run.id)) == (DISTRICTS if kind == "batch" else 0)


def test_only_one_batch_at_a_time(data: MetricData) -> None:
    first = _request(data.db)
    second = _scenario(data.db)
    with pytest.raises(ConflictError, match="already"):
        request_run(data.db, second, PublicationAudience.PUBLIC, seed=SEED, actor=ACTOR)
    data.db.rollback()
    _drain(data.db, [first])
    _drain(data.db, [_request(data.db, second)])


def test_without_redis_a_new_batch_first_finishes_the_old_one(
    data: MetricData, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.api.v1.scenarios.queue_available", lambda _settings: False)
    monkeypatch.setattr("app.worker.scenarios.enqueue_simulation_run", lambda *_a: False)
    stuck = _request(data.db)
    process_run(data.db, stuck)
    scenario = _scenario(data.db)
    r = client.post(f"/api/v1/scenarios/{scenario.id}/runs", json={})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["status"] == "succeeded"
    assert _run(data.db, stuck).status is SimulationRunStatus.SUCCEEDED


class FakeRedis:
    def __init__(self) -> None:
        self.items: deque[str] = deque()
        self.lose_next = False

    def rpush(self, _key: str, *values: str) -> None:
        self.items.extend(values)

    def llen(self, _key: str) -> int:
        return len(self.items)

    def blpop(self, keys: list[str], timeout: int) -> tuple[str, str] | None:
        if not self.items:
            return None
        item = self.items.popleft()
        if self.lose_next:
            self.lose_next = False
            return None  # taken off the queue, never handled
        return keys[0], item

    def close(self) -> None:
        pass


def test_job_lost_after_blpop_recovers_without_restart(
    data: MetricData, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeRedis()
    monkeypatch.setattr(redis.Redis, "from_url", lambda *_a, **_k: fake)
    monkeypatch.setattr(worker, "RECONCILE_EVERY_S", 0.0)
    parent_id = _request(data.db)
    fake.rpush("q", str(parent_id))
    fake.lose_next = True
    settings = Settings(redis_url="redis://fake")
    idle = iter(range(20))

    def stop() -> bool:
        return not fake.items and next(idle, None) is None

    worker.run_worker_loop(settings=settings, poll_timeout_s=0, should_stop=stop)
    _assert_complete(data.db, parent_id)


def test_artifact_sync_keeps_batches_visible(
    data: MetricData, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = data.db
    parents = [_finished_batch(db) for _ in range(6)]  # 24 children, more than the 20 kept
    stored: dict[str, Any] = {}

    def put(_settings: Any, key: str, payload: bytes, **_kwargs: Any) -> None:
        stored[key] = json.loads(payload)

    monkeypatch.setattr(object_storage, "put_artifact_bytes", put)
    object_storage.sync_system_artifacts(db, Settings(object_storage_endpoint="http://x"))
    manifests = {k: v for k, v in stored.items() if k.startswith("simulations/")}
    assert set(manifests) == {f"simulations/run-{p}/manifest.json" for p in parents}
    children = manifests[f"simulations/run-{parents[0]}/manifest.json"]["children"]
    assert [c["district"] for c in children] == ["DEMO-A1", "DEMO-A2", "DEMO-B1", "DEMO-B2"]
    assert all(c["run_id"] and c["status"] == "succeeded" for c in children)
    assert all(len(c["baseline_sha256"]) == 64 for c in children)


# --- API -------------------------------------------------------------------------------------

ALL_DISTRICTS = {"name": "Everywhere", "crop_code": "rice_boro", "scope": "all_districts"}
ALL_NAMES = ("All demo districts (run separately)", "সকল ডেমো জেলা (আলাদাভাবে চালানো)")


def _districts(client: TestClient, run_id: int) -> dict[str, Any]:
    r = client.get(f"/api/v1/scenarios/runs/{run_id}/districts")
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()["data"]
    return out


def test_all_district_scenario_end_to_end(data: MetricData, client: TestClient) -> None:
    r = client.post("/api/v1/scenarios?sync=true", json={**ALL_DISTRICTS, "parameters": PARAMETERS})
    assert r.status_code == 200, r.text
    created = r.json()["data"]
    scenario, run = created["scenario"], created["run"]
    assert (scenario["scope"], scenario["boundary_version"]) == ("all_districts", "demo-grid-v1")
    assert (scenario["scope_name_en"], scenario["scope_name_bn"]) == ALL_NAMES
    assert (run["scope_name_en"], run["scope_name_bn"]) == ALL_NAMES
    assert (scenario["is_demo"], run["is_demo"]) == (True, True)
    assert run["run_kind"] == "batch"
    assert [run[f"districts_{k}"] for k in ("total", "done", "failed")] == [4, 4, 0]

    assert "SYNTHETIC DEMO DATA" in client.get(f"/api/v1/scenarios/runs/{run['id']}/brief").text
    body = _districts(client, run["id"])
    assert body["is_demo"] is True
    assert body["boundary_version"] == "demo-grid-v1"
    assert [d["admin_code"] for d in body["districts"]] == [
        "DEMO-A1",
        "DEMO-A2",
        "DEMO-B1",
        "DEMO-B2",
    ]
    for district in body["districts"]:
        assert district["status"] == "succeeded"
        assert len(district["outputs"]) == 7
        for o in district["outputs"]:
            assert not o["metric_code"].startswith("national_")
            if o["lower_95"] is None:
                assert o["spans_zero"] is None
            else:
                inside = o["lower_95"] <= o["baseline_value"] <= o["upper_95"]
                assert o["spans_zero"] is inside

    listed = client.get("/api/v1/scenarios").json()
    assert listed["meta"]["total"] == 1
    assert listed["data"][0] == scenario  # one place builds it
    assert scenario["latest_run_id"] == run["id"]  # not the last child


def test_spans_zero_follows_the_change(data: MetricData, client: TestClient) -> None:
    def spans(temp: float) -> set[bool]:
        payload = {**ALL_DISTRICTS, "parameters": {"temp_delta_c": temp}}
        run_id = client.post("/api/v1/scenarios?sync=true", json=payload).json()["data"]["run"][
            "id"
        ]
        return {
            o["spans_zero"]
            for d in _districts(client, run_id)["districts"]
            for o in d["outputs"]
            if o["metric_code"] == "production_mt"
        }

    assert spans(0.0) == {True}
    assert spans(3.5) == {False}


def test_failed_districts_carry_their_reason(data: MetricData, client: TestClient) -> None:
    data.db.execute(
        text("DELETE FROM water_balance_records WHERE admin_unit_id = :id"),
        {"id": data.unit("DEMO-A2").id},
    )
    data.db.commit()
    run = client.post("/api/v1/scenarios?sync=true", json=ALL_DISTRICTS).json()["data"]["run"]
    assert [run[f"districts_{k}"] for k in ("total", "done", "failed")] == [4, 4, 1]
    assert "1 of 4" in run["national_null_reason"]
    assert all(o["scenario_value"] is None for o in run["outputs"])
    failed = _districts(client, run["id"])["districts"][1]
    assert (failed["status"], failed["outputs"]) == ("failed", [])
    assert "water balance" in failed["null_reason"]
    assert "1 of 4" in client.get(f"/api/v1/scenarios/runs/{run['id']}/brief").text


def test_progress_is_visible_while_running(data: MetricData, client: TestClient) -> None:
    parent_id = _request(data.db)
    queued = process_run(data.db, parent_id)
    _drain(data.db, queued[:3])
    run = client.get(f"/api/v1/scenarios/runs/{parent_id}").json()["data"]
    assert run["status"] == "running"
    assert [run[f"districts_{k}"] for k in ("total", "done", "failed")] == [4, 3, 0]
    statuses = [d["status"] for d in _districts(client, parent_id)["districts"]]
    assert statuses == ["succeeded"] * 3 + ["queued"]


def test_all_districts_request_errors(data: MetricData, client: TestClient) -> None:
    named = client.post("/api/v1/scenarios", json={**ALL_DISTRICTS, "admin_code": "DEMO-A1"})
    assert named.status_code == 422
    viewer = client.post(
        "/api/v1/scenarios", json=ALL_DISTRICTS, headers={"X-Actor-Role": "public_viewer"}
    )
    assert viewer.status_code == 403


def test_second_active_batch_is_a_conflict(
    data: MetricData, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.api.v1.scenarios.queue_available", lambda _settings: True)
    monkeypatch.setattr("app.worker.scenarios.enqueue_simulation_run", lambda *_a: True)
    assert client.post("/api/v1/scenarios", json=ALL_DISTRICTS).status_code == 200
    second = client.post("/api/v1/scenarios", json=ALL_DISTRICTS)
    assert second.status_code == 409
    assert "already in progress" in second.json()["error"]["message"]
    assert client.get("/api/v1/scenarios").json()["meta"]["total"] == 1  # nothing half-made


def test_deferred_scenarios_can_be_told_apart(data: MetricData, client: TestClient) -> None:
    for scope in ("single", "all_districts"):
        body = {**ALL_DISTRICTS, "scope": scope, "run_immediately": False}
        assert client.post("/api/v1/scenarios", json=body).status_code == 200
    rows = client.get("/api/v1/scenarios").json()["data"]
    assert [(r["scope"], r["scope_name_en"], r["latest_run_id"]) for r in rows] == [
        ("all_districts", ALL_NAMES[0], None),
        ("single", "National (demo districts)", None),
    ]


def test_zero_baselines_have_no_percentage(data: MetricData, client: TestClient) -> None:
    run = client.post(
        "/api/v1/scenarios?sync=true",
        json={**ALL_DISTRICTS, "parameters": {"fertilizer_subsidy_pct": 20.0}},
    ).json()["data"]["run"]
    child = _children(data.db, run["id"])[0]
    yields = data.db.scalars(
        select(SimulationOutput).where(
            SimulationOutput.run_id == child.id, SimulationOutput.metric_code == "area_ha"
        )
    ).one()
    assert yields.delta_pct == 0.0
    single = client.get(f"/api/v1/scenarios/runs/{child.id}").json()["data"]
    district = _districts(client, run["id"])["districts"][0]
    for outputs in (run["outputs"], single["outputs"], district["outputs"]):
        by_code = {o["metric_code"]: o for o in outputs}
        subsidy, area = by_code["fiscal_subsidy_outlay_m_bdt"], by_code["area_ha"]
        assert (subsidy["delta_pct"], subsidy["delta_pct_null_reason"]) == (None, "baseline_zero")
        assert (area["delta_pct"], area["delta_pct_null_reason"]) == (0.0, None)
    brief = client.get(f"/api/v1/scenarios/runs/{run['id']}/brief").text
    assert "mostly uniform national coefficients" in brief
    assert "not defined: baseline is zero" in brief


@pytest.mark.parametrize(
    ("baseline", "pct"), [(0.0, None), (0.00004, None), (0.0001, 100.0), (-2.0, 100.0)]
)
def test_percentage_needs_a_baseline_that_is_not_shown_as_zero(
    baseline: float, pct: float | None
) -> None:
    row = _metric_row(
        code="x", label="x", unit="t", baseline=baseline, scenario=baseline + abs(baseline)
    )
    assert row["delta_pct"] == pct


def test_district_results_respect_kind_and_audience(data: MetricData, client: TestClient) -> None:
    db = data.db
    parent_id = _finished_batch(db)
    child_id = _children(db, parent_id)[0].id
    alone = _request(db, _scenario(db, ScenarioScope.SINGLE, "DEMO-A1"))
    for run_id in (child_id, alone):
        assert client.get(f"/api/v1/scenarios/runs/{run_id}/districts").status_code == 400
    assert client.get("/api/v1/scenarios/runs/999999/districts").status_code == 404

    hidden = add_version(db, audience=PublicationAudience.INTERNAL)
    scenario = db.get_one(Scenario, _run(db, parent_id).scenario_id)
    scenario.boundary_version_id = db.scalars(
        select(BoundaryVersion.id).where(BoundaryVersion.code == hidden)
    ).one()
    db.commit()
    for path in (f"{parent_id}/districts", str(parent_id), str(child_id), f"{child_id}/brief"):
        assert client.get(f"/api/v1/scenarios/runs/{path}").status_code == 404


def test_unexpected_errors_are_logged_but_not_published(
    data: MetricData, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("SELECT secret FROM somewhere")

    monkeypatch.setattr(simulation_batch, "execute_simulation", broken)
    parent_id = _request(data.db)
    _drain(data.db, [parent_id])
    for run in (_run(data.db, parent_id), *_children(data.db, parent_id)):
        assert run.status is SimulationRunStatus.FAILED
        assert "secret" not in (run.error_message or "")
        assert "internal error" in (run.error_message or "")


@pytest.mark.parametrize("path", ["runs/{n}", "runs/{n}/districts", "runs/{n}/brief"])
def test_run_numbers_out_of_range_are_invalid(client: TestClient, path: str) -> None:
    for n in (0, 2**31, 99999999999):
        assert client.get(f"/api/v1/scenarios/{path.format(n=n)}").status_code == 422


def test_going_back_to_the_old_schema_drops_district_runs(data: MetricData) -> None:
    """The old release knows no run kinds and would show a district as the national result."""
    parent_id = _finished_batch(data.db)
    data.db.rollback()
    cfg = alembic_config(os.environ["DATABASE_URL"])
    command.downgrade(cfg, "c4d72e9b1f35")
    try:
        assert data.db.scalars(text("SELECT id FROM simulation_runs")).all() == [parent_id]
        runs = data.db.scalars(text("SELECT DISTINCT run_id FROM simulation_outputs")).all()
        assert runs == [parent_id]
    finally:
        data.db.rollback()
        command.upgrade(cfg, "head")
