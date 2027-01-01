"""Running scenarios: one scope at a time, or every district on its own plus a national total.

A batch is a parent run with one child run per district. Every input is read once, in a single
database snapshot, and stored on the children before any of them starts, so later ingestion cannot
mix old and new data. A run belongs to whoever holds its advisory lock. The database releases the
lock if that worker dies, and `reconcile_batches` then finds the work left over.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
import time
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app import __version__
from app.db.models import Scenario, SimulationOutput, SimulationRun
from app.domain import (
    DataNature,
    PublicationAudience,
    ScenarioScope,
    SimulationRunKind,
    SimulationRunStatus,
)
from app.errors import ConflictError, NotFoundError
from app.services.auth import Actor, record_audit_event
from app.services.phase6 import scenario_version
from app.services.simulation_engine import (
    METRIC_SPECS,
    SIMULATION_MODEL_SLUG,
    SimBaseline,
    SimParameters,
    aggregate_districts,
    execute_simulation,
)
from app.services.simulation_inputs import (
    BaselineUnavailableError,
    baseline_for,
    dataset_checksums,
    load_crop_water,
    resolve_baseline,
    resolve_food_balance,
)

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
RUN_LOCK_CLASS = 0x51D0  # namespace for this module's advisory locks
TERMINAL = (SimulationRunStatus.SUCCEEDED, SimulationRunStatus.FAILED)
ACTIVE = (SimulationRunStatus.QUEUED, SimulationRunStatus.RUNNING)
BATCH_ACTIVE_MESSAGE = (
    "An all-district run is already in progress. Wait for it to finish, then try again."
)


# --- Requests --------------------------------------------------------------------------------


def request_run(
    session: Session,
    scenario: Scenario,
    audience: PublicationAudience,
    *,
    seed: int,
    actor: Actor,
    request_id: str | None = None,
) -> SimulationRun:
    """Queue a run of the scenario's own scope. The only place where run rows are requested."""
    scenario_version(session, scenario, audience)
    batch = scenario.scope is ScenarioScope.ALL_DISTRICTS
    run = SimulationRun(
        scenario_id=scenario.id,
        run_kind=SimulationRunKind.BATCH if batch else SimulationRunKind.SINGLE,
        status=SimulationRunStatus.QUEUED,
        seed=seed,
        code_version=__version__,
        model_version_slug=SIMULATION_MODEL_SLUG,
        dataset_checksums=dataset_checksums(session),
        requested_by=actor.actor_id,
        requested_role=actor.role,
        is_demo=scenario.is_demo,
    )
    try:
        with session.begin_nested():
            session.add(run)
    except IntegrityError as exc:
        if "uq_simulation_runs_one_active_batch" in str(exc.orig):
            raise ConflictError(BATCH_ACTIVE_MESSAGE) from exc
        raise
    record_audit_event(
        session,
        actor=actor,
        action="scenario.batch_requested" if batch else "scenario.run_requested",
        resource_type="simulation_run",
        resource_id=str(run.id),
        request_id=request_id,
        details={"scenario_id": scenario.id, "seed": seed},
    )
    return run


# --- Execution -------------------------------------------------------------------------------


@contextmanager
def _owned(session: Session, run_id: int) -> Iterator[bool]:
    """Whether this worker now owns the run.

    The lock sits in a transaction on its own connection, so it outlasts the commits made on
    `session`, and the database drops it if this process dies.
    """
    conn = session.get_bind().engine.connect()
    try:
        yield bool(conn.scalar(select(func.pg_try_advisory_xact_lock(RUN_LOCK_CLASS, run_id))))
    finally:
        try:
            conn.rollback()
        except DBAPIError:  # the connection was lost, and the lock with it
            conn.invalidate()
        conn.close()


def process_run(session: Session, run_id: int) -> list[int]:
    """Do one queued job and return the ids of runs to queue next.

    Commits as it goes. A run that another worker owns, or that is finished, is left alone.
    """
    session.commit()
    with _owned(session, run_id) as mine:
        if not mine:
            return []
        run = session.get(SimulationRun, run_id, populate_existing=True)
        if run is None:
            raise NotFoundError(f"Simulation run {run_id} not found.")
        if run.status in TERMINAL or (
            run.run_kind is SimulationRunKind.BATCH and _has_children(session, run_id)
        ):
            session.commit()
            return []
        if run.attempts >= MAX_ATTEMPTS:
            _fail(session, run_id, f"Stopped after {MAX_ATTEMPTS} attempts that did not finish.")
            queued: list[int] = []
        else:
            run.attempts += 1
            run.status = SimulationRunStatus.RUNNING
            run.started_at = datetime.now(UTC)
            session.commit()
            if run.run_kind is SimulationRunKind.BATCH:
                queued = _fan_out(session, run)
            else:
                queued = _execute(session, run)
        parent_id = run_id if run.run_kind is SimulationRunKind.BATCH else run.parent_run_id
    if parent_id is not None and not queued:
        finalize_batch(session, parent_id)
    return queued


def _has_children(session: Session, parent_id: int) -> bool:
    return bool(
        session.scalar(
            select(func.count(SimulationRun.id)).where(SimulationRun.parent_run_id == parent_id)
        )
    )


def _pack(baseline: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(baseline, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _fan_out(session: Session, parent: SimulationRun) -> list[int]:
    """Read every input in one snapshot, then store one child per district with its baseline."""
    parent_id = parent.id
    session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    scenario = session.get_one(Scenario, parent.scenario_id)
    try:
        food = resolve_food_balance(session, scenario.is_demo)
        inputs = load_crop_water(session, scenario)
    except BaselineUnavailableError as exc:
        session.rollback()
        _fail(session, parent_id, exc.message)
        return []
    parent = session.get_one(SimulationRun, parent_id)
    parent.dataset_checksums = dataset_checksums(session)
    parent.baseline_json = {"food_balance": dataclasses.asdict(food)}
    parent.baseline_sha256 = _pack(parent.baseline_json)
    children = []
    for unit_id in inputs.districts:
        child = SimulationRun(
            scenario_id=parent.scenario_id,
            run_kind=SimulationRunKind.DISTRICT,
            parent_run_id=parent_id,
            admin_unit_id=unit_id,
            status=SimulationRunStatus.QUEUED,
            seed=parent.seed,
            code_version=parent.code_version,
            model_version_slug=parent.model_version_slug,
            dataset_checksums=parent.dataset_checksums,
            requested_by=parent.requested_by,
            requested_role=parent.requested_role,
            is_demo=parent.is_demo,
        )
        try:
            child.baseline_json = dataclasses.asdict(baseline_for(inputs, food, unit_id))
            child.baseline_sha256 = _pack(child.baseline_json)
        except BaselineUnavailableError as exc:
            child.status = SimulationRunStatus.FAILED
            child.error_message = exc.message
            child.finished_at = datetime.now(UTC)
        children.append(child)
    session.add_all(children)
    session.flush()
    for child in children:
        if child.status is SimulationRunStatus.FAILED:
            _audit_end(session, child)
    session.commit()
    return [c.id for c in children if c.status is SimulationRunStatus.QUEUED]


def _execute(session: Session, run: SimulationRun) -> list[int]:
    run_id, attempts, started = run.id, run.attempts, time.perf_counter()
    district = run.run_kind is SimulationRunKind.DISTRICT
    checksums: dict[str, str] | None = None
    try:
        if not district:  # the inputs and their checksums must come from one moment
            session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        scenario = session.get_one(Scenario, run.scenario_id)
        if district:
            baseline = _stored_baseline(run)
        else:
            baseline = resolve_baseline(session, scenario, scenario.admin_unit_id)
            checksums = dataset_checksums(session)
        params = SimParameters(**scenario.parameters)
        unit_id = run.admin_unit_id or scenario.admin_unit_id
        seed = run.seed
        session.commit()
        result = execute_simulation(baseline, params, seed=seed)
        if district:
            result["metrics"] = [
                m for m in result["metrics"] if not m["metric_code"].startswith("national_")
            ]
            result["food_security_risk"] = None
        _succeed(
            session,
            run_id,
            unit_id,
            result,
            started=started,
            baseline=dataclasses.asdict(baseline),
            checksums=checksums,
        )
    except Exception as exc:
        session.rollback()
        logger.exception("simulation_run_error", extra={"run_id": run_id, "attempt": attempts})
        if district and attempts < MAX_ATTEMPTS:
            return [run_id]
        _fail(session, run_id, _reason(exc))
    return []


def _reason(exc: Exception) -> str:
    """What a reader may see. Other errors can quote SQL or paths, so those stay in the log."""
    if isinstance(exc, BaselineUnavailableError):
        return exc.message
    return "The run stopped on an internal error. The server log has the details."


def _stored_baseline(run: SimulationRun) -> SimBaseline:
    if run.baseline_json is None or _pack(run.baseline_json) != run.baseline_sha256:
        raise BaselineUnavailableError("The stored baseline does not match its checksum.")
    return SimBaseline(**run.baseline_json)


def _unfinished(session: Session, run_id: int) -> SimulationRun | None:
    """The run, locked, unless someone has already finished it."""
    run = session.scalars(
        select(SimulationRun)
        .where(SimulationRun.id == run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    if run.status in TERMINAL:
        session.rollback()
        return None
    return run


def _succeed(
    session: Session,
    run_id: int,
    unit_id: int | None,
    result: dict[str, Any],
    *,
    started: float,
    baseline: dict[str, Any],
    checksums: dict[str, str] | None,
) -> bool:
    """Write the outputs and the final status together, once.

    `checksums` are those of the datasets the baseline was read from, if it was read just now.
    """
    run = _unfinished(session, run_id)
    if run is None:
        return False
    _store_result(session, run, unit_id, result, started)
    run.baseline_json, run.baseline_sha256 = baseline, _pack(baseline)
    if checksums is not None:
        run.dataset_checksums = checksums
    session.commit()
    return True


def _store_result(
    session: Session,
    run: SimulationRun,
    unit_id: int | None,
    result: dict[str, Any],
    started: float,
) -> None:
    columns = (
        "metric_code",
        "metric_label",
        "unit",
        "baseline_value",
        "scenario_value",
        "delta_value",
        "delta_pct",
        "lower_80",
        "upper_80",
        "lower_95",
        "upper_95",
    )
    session.add_all(
        SimulationOutput(
            run_id=run.id,
            admin_unit_id=unit_id,
            data_nature=DataNature.SCENARIO,
            is_hypothetical=True,
            **{name: metric[name] for name in columns},
        )
        for metric in result["metrics"]
    )
    run.summary_json = {
        "water_balance_comparison": result["water_balance_comparison"],
        "food_security_risk": result["food_security_risk"],
        "assumptions": result["assumptions"],
        "limitations": result["limitations"],
        "supports_causal_claims": False,
        "mc_draws": result.get("mc_draws"),
        **result.get("extra_summary", {}),
    }
    run.status = SimulationRunStatus.SUCCEEDED
    run.finished_at = datetime.now(UTC)
    run.execution_ms = max(1, int((time.perf_counter() - started) * 1000))
    session.flush()
    _audit_end(session, run)


def _fail(session: Session, run_id: int, message: str) -> None:
    run = _unfinished(session, run_id)
    if run is None:
        return
    run.status = SimulationRunStatus.FAILED
    run.error_message = message
    run.finished_at = datetime.now(UTC)
    _audit_end(session, run)
    session.commit()


def _audit_end(session: Session, run: SimulationRun) -> None:
    """One event per finished run, except for the districts of a batch that went well."""
    failed = run.status is SimulationRunStatus.FAILED
    if run.run_kind is SimulationRunKind.DISTRICT and not failed:
        return
    what = "batch" if run.run_kind is SimulationRunKind.BATCH else "run"
    record_audit_event(
        session,
        actor=Actor(actor_id=run.requested_by, role=run.requested_role, authenticated=True),
        action=f"scenario.{what}_{'failed' if failed else 'completed'}",
        resource_type="simulation_run",
        resource_id=str(run.id),
        details={"error": run.error_message}
        if failed
        else {"execution_ms": run.execution_ms, "seed": run.seed},
    )


# --- National total and recovery -------------------------------------------------------------


def finalize_batch(session: Session, parent_id: int) -> bool:
    """Add up a batch once every district has finished. False when there is nothing to do."""
    started = time.perf_counter()
    session.commit()
    parent = _unfinished(session, parent_id)
    if parent is None:
        return False
    children = list(
        session.scalars(
            select(SimulationRun)
            .where(SimulationRun.parent_run_id == parent_id)
            .order_by(SimulationRun.id)
            .execution_options(populate_existing=True)
        )
    )
    counts = Counter(child.status for child in children)
    if not children or any(counts[status] for status in ACTIVE):
        session.rollback()
        return False
    failed = counts[SimulationRunStatus.FAILED]
    if failed == len(children):
        reasons = Counter(child.error_message for child in children)
        session.rollback()
        _fail(session, parent_id, f"Every district failed. {reasons.most_common(1)[0][0]}")
        return True
    try:
        scenario = session.get_one(Scenario, parent.scenario_id)
        result = _national_result(scenario, parent.seed, children, failed)
        _store_result(session, parent, None, result, started)
        session.commit()
    except Exception as exc:
        session.rollback()
        logger.exception("simulation_batch_total_error", extra={"run_id": parent_id})
        _fail(session, parent_id, f"The national total could not be worked out. {_reason(exc)}")
    return True


def _national_result(
    scenario: Scenario, seed: int, children: list[SimulationRun], failed: int
) -> dict[str, Any]:
    params = SimParameters(**scenario.parameters)
    baselines = [_stored_baseline(c) for c in children if c.status is SimulationRunStatus.SUCCEEDED]
    result = aggregate_districts(
        ((b, execute_simulation(b, params, seed=seed, include_draws=True)) for b in baselines),
        params,
    )
    result["extra_summary"] = {"districts_total": len(children), "districts_failed": failed}
    if failed:
        blank = {
            key: None
            for key in result["metrics"][0]
            if key.startswith(("baseline_", "scenario_", "delta_", "lower_", "upper_"))
        }
        result["metrics"] = [{**metric, **blank} for metric in result["metrics"]]
        result["food_security_risk"] = None
        result["water_balance_comparison"] = None
        result["extra_summary"]["national_null_reason"] = (
            f"{failed} of {len(children)} districts failed, so there is no national total."
        )
    assert len(result["metrics"]) == len(METRIC_SPECS)  # noqa: S101 - internal invariant
    return result


def reconcile_batches(session: Session) -> list[int]:
    """Finish batches whose districts are all done; return the runs still to be worked on.

    There is no time limit: a batch interrupted by a long shutdown carries on where it stopped.
    """
    todo: list[int] = []
    parents = session.scalars(
        select(SimulationRun.id).where(
            SimulationRun.run_kind == SimulationRunKind.BATCH, SimulationRun.status.in_(ACTIVE)
        )
    ).all()
    for parent_id in parents:
        if not _has_children(session, parent_id):
            todo.append(parent_id)
            continue
        unfinished = session.scalars(
            select(SimulationRun.id)
            .where(SimulationRun.parent_run_id == parent_id, SimulationRun.status.in_(ACTIVE))
            .order_by(SimulationRun.id)
        ).all()
        if unfinished:
            todo.extend(unfinished)
        else:
            finalize_batch(session, parent_id)
    session.commit()
    return todo
