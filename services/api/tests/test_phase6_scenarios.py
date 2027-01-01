"""Phase 6 integration tests: Food Balance, Scenarios, Reproducibility, RBAC & Append-Only Audit."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import (
    AdminUnit,
    AuditEvent,
    BoundaryVersion,
    Crop,
    Dataset,
    FoodBalanceRecord,
    LayerPublication,
    Scenario,
    SimulationRun,
    Source,
)
from app.domain import (
    AdminLevel,
    CropSeason,
    DataNature,
    ForecastHorizonType,
    IngestionStatus,
    LicenseStatus,
    PublicationAudience,
    PublicationStatus,
    SimulationRunStatus,
    UserRole,
)
from app.main import create_app
from app.services import phase6
from tests.metric_fixtures import add_version

pytestmark = pytest.mark.integration


def _seed_phase6(session: Session) -> AdminUnit:
    district = session.scalars(
        select(AdminUnit).where(AdminUnit.level == AdminLevel.DISTRICT).order_by(AdminUnit.code)
    ).first()
    assert district is not None

    now = datetime.now(UTC)
    src = Source(slug="test-p6-src", name="Test FAOSTAT", publisher="FAO", is_demo=False)
    session.add(src)
    session.flush()

    fbs_ds = Dataset(
        slug="faostat-food-balance-bgd",
        source=src,
        title="Test FAOSTAT Food Balance",
        data_nature=DataNature.OBSERVED,
        license_name="CC BY-IGO 3.0",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by="test",
        license_verified_at=now,
        checksum_sha256="a" * 64,
        ingestion_status=IngestionStatus.INGESTED,
        citation="FAOSTAT Food Balance Sheets (CC BY-IGO 3.0)",
        is_demo=False,
    )
    crop = Crop(
        code="rice_boro",
        name_en="Boro rice",
        name_bn="বোরো ধান",
        season=CropSeason.BORO,
        is_pilot=True,
    )
    session.add_all([fbs_ds, crop])
    session.flush()

    session.add(
        FoodBalanceRecord(
            dataset_id=fbs_ds.id,
            item_code="rice_products",
            item_name="Rice and products (paddy eq.)",
            year=2023,
            production_kt=60601.0,
            import_kt=563.0,
            export_kt=15.0,
            stock_variation_kt=475.0,
            domestic_supply_kt=60675.0,
            food_kt=43388.0,
            food_supply_kg_capita_yr=253.04,
            food_supply_kcal_capita_day=1671.56,
            import_dependency_pct=0.92,
            self_sufficiency_pct=99.1,
            data_nature=DataNature.OBSERVED,
        )
    )
    session.commit()
    return district


def test_food_balance_endpoints_and_readonly_role(client: TestClient, demo_loaded: Session) -> None:
    _seed_phase6(demo_loaded)
    s = client.get("/api/v1/food-balance/summary")
    assert s.status_code == 200
    assert s.json()["data"]["latest_year"] == 2023
    assert s.json()["data"]["items"][0]["item_code"] == "rice_products"

    lst = client.get("/api/v1/food-balance?item_code=rice_products")
    assert lst.status_code == 200
    assert lst.json()["meta"]["total"] == 1

    demo_loaded.execute(text("SET LOCAL ROLE bdtwin_api"))
    assert phase6.food_balance_summary(demo_loaded).latest_year == 2023


def test_scenario_reproducibility_validation_brief_and_audit(
    client: TestClient, demo_loaded: Session
) -> None:
    district = _seed_phase6(demo_loaded)

    # SIM-06: invalid crop & invalid non-consecutive crop-year are rejected.
    bad_crop = client.post(
        "/api/v1/scenarios",
        json={
            "name": "Bad crop",
            "crop_code": "nonexistent_crop",
            "target_period_label": "2026-27",
        },
    )
    assert bad_crop.status_code == 400

    bad_period = client.post(
        "/api/v1/scenarios",
        json={"name": "Bad period", "crop_code": "rice_boro", "target_period_label": "2026-29"},
    )
    assert bad_period.status_code == 400

    # Create and run a valid district scenario synchronously (REPRO-01).
    payload = {
        "name": "Barind Drought + Efficient Irrigation",
        "admin_code": district.code,
        "crop_code": "rice_boro",
        "target_period_label": "2026-27",
        "parameters": {
            "rainfall_delta_pct": -20.0,
            "temp_delta_c": 1.5,
            "irrigation_efficiency_target": 0.72,
            "fertilizer_subsidy_pct": 15.0,
        },
        "seed": 20261228,
        "run_immediately": True,
    }
    resp = client.post("/api/v1/scenarios?sync=true", json=payload)
    assert resp.status_code == 200
    data = resp.json()["data"]
    scen_id = data["scenario"]["id"]
    run1 = data["run"]
    assert run1["status"] == "succeeded"
    assert run1["is_hypothetical"] is True
    assert run1["supports_causal_claims"] is False
    assert run1["data_nature"] == "scenario"
    assert len(run1["outputs"]) == 10

    # Trigger a second run with identical seed -> outputs must be byte-identical (REPRO-01).
    r2 = client.post(f"/api/v1/scenarios/{scen_id}/runs?sync=true", json={"seed": 20261228})
    assert r2.status_code == 200
    run2 = r2.json()["data"]
    assert run2["outputs"] == run1["outputs"]

    # Download Markdown policy brief (DSS-05 / GOV-04).
    brief = client.get(f"/api/v1/scenarios/runs/{run1['id']}/brief")
    assert brief.status_code == 200
    assert "HYPOTHETICAL SCENARIO" in brief.text
    assert "supports_causal_claims = false" in brief.text
    assert "20261228" in brief.text

    # Audit events logged (AUD-01).
    aud = client.get("/api/v1/audit/events")
    assert aud.status_code == 200
    actions = {e["action"] for e in aud.json()["data"]}
    assert {"scenario.created", "scenario.run_requested", "scenario.run_completed"}.issubset(
        actions
    )


def test_rbac_and_append_only_audit_trigger(
    client: TestClient, demo_loaded: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_phase6(demo_loaded)

    # RBAC (SEC-08): public_viewer is forbidden from creating scenarios or reading audit logs.
    r_forbid = client.post(
        "/api/v1/scenarios",
        headers={"X-Actor-Role": "public_viewer"},
        json={"name": "Viewer attempt", "crop_code": "rice_boro", "target_period_label": "2026-27"},
    )
    assert r_forbid.status_code == 403
    assert (
        client.get("/api/v1/audit/events", headers={"X-Actor-Role": "public_viewer"}).status_code
        == 403
    )

    # Bearer enforcement (SEC-07) when SCENARIO_AUTH_REQUIRED=true.
    monkeypatch.setenv("SCENARIO_AUTH_REQUIRED", "true")
    monkeypatch.setenv("SCENARIO_AUTH_TOKEN", "secret-analyst-token-123")
    with TestClient(create_app(Settings()), raise_server_exceptions=False) as auth_client:
        unauth = auth_client.post(
            "/api/v1/scenarios?sync=true",
            json={"name": "No token", "crop_code": "rice_boro", "target_period_label": "2026-27"},
        )
        assert unauth.status_code == 401

        authed = auth_client.post(
            "/api/v1/scenarios?sync=true",
            headers={"Authorization": "Bearer secret-analyst-token-123"},
            json={"name": "With token", "crop_code": "rice_boro", "target_period_label": "2026-27"},
        )
        assert authed.status_code == 200

    # Append-only DB trigger on audit_events blocks UPDATE and DELETE (AUD-01).
    ev = demo_loaded.scalars(select(AuditEvent).limit(1)).first()
    assert ev is not None
    with pytest.raises(DBAPIError, match="append-only"):
        demo_loaded.execute(
            text("UPDATE audit_events SET action = 'tampered' WHERE id = :id"), {"id": ev.id}
        )
    demo_loaded.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        demo_loaded.execute(text("DELETE FROM audit_events WHERE id = :id"), {"id": ev.id})
    demo_loaded.rollback()


def _scenario(db: Session, version: str | None, admin_code: str | None = None) -> Scenario:
    bv_id = db.scalar(select(BoundaryVersion.id).where(BoundaryVersion.code == version))
    scenario = Scenario(
        slug=f"scen-{version}-{admin_code}",
        name="Stored scenario",
        boundary_version_id=bv_id,
        admin_unit_id=db.scalar(
            select(AdminUnit.id).where(
                AdminUnit.code == admin_code, AdminUnit.boundary_version_id == bv_id
            )
        ),
        crop_id=db.scalars(select(Crop.id)).one(),
        target_period_label="2026-27",
        horizon_type=ForecastHorizonType.NEAR_TERM_2026_2028,
        parameters={},
        assumptions=[],
        created_by="test",
        created_role=UserRole.POLICY_ANALYST,
        is_demo=True,
    )
    db.add(scenario)
    db.commit()
    return scenario


def _client(audience: PublicationAudience) -> TestClient:
    settings = Settings(spatial_audience=audience)
    return TestClient(create_app(settings), raise_server_exceptions=False)


def _withdraw(db: Session, version: str) -> None:
    pub = db.scalars(
        select(LayerPublication)
        .join(BoundaryVersion, BoundaryVersion.id == LayerPublication.boundary_version_id)
        .where(BoundaryVersion.code == version)
    ).one()
    pub.status = PublicationStatus.WITHDRAWN
    pub.ended_at, pub.ended_by = datetime.now(UTC), "test"
    db.commit()


@pytest.fixture
def queued(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Run ids that reached the queue."""
    ids: list[int] = []

    def enqueue(run_id: int, _settings: object = None) -> bool:
        ids.append(run_id)
        return True

    monkeypatch.setattr("app.api.v1.scenarios.enqueue_simulation_run", enqueue)
    return ids


def test_scenario_records_its_boundary_version(client: TestClient, demo_loaded: Session) -> None:
    district = _seed_phase6(demo_loaded)
    version = add_version(demo_loaded)
    body = {"name": "Kept version", "crop_code": "rice_boro", "run_immediately": False}
    for params, payload, expected in (
        ({}, {**body, "admin_code": district.code}, "demo-grid-v1"),
        ({"boundary_version": version}, body, version),
    ):
        r = client.post("/api/v1/scenarios", params=params, json=payload)
        assert r.status_code == 200, r.text
        stored = demo_loaded.get(Scenario, r.json()["data"]["scenario"]["id"])
        assert stored is not None
        assert stored.boundary_version is not None
        assert stored.boundary_version.code == expected


def test_rerun_without_a_known_version_is_refused(demo_loaded: Session, queued: list[int]) -> None:
    _seed_phase6(demo_loaded)
    scenario = _scenario(demo_loaded, None)
    r = _client(PublicationAudience.INTERNAL).post(f"/api/v1/scenarios/{scenario.id}/runs", json={})
    assert r.status_code == 409
    assert "again" in r.json()["error"]["message"]
    assert queued == []
    assert demo_loaded.scalars(select(SimulationRun)).all() == []


@pytest.mark.parametrize("case", ["withdrawn", "other_audience"])
def test_rerun_on_a_hidden_version_is_not_found(
    demo_loaded: Session, queued: list[int], case: str
) -> None:
    _seed_phase6(demo_loaded)
    if case == "withdrawn":
        version = add_version(demo_loaded, status=PublicationStatus.WITHDRAWN)
    else:
        version = add_version(demo_loaded, audience=PublicationAudience.INTERNAL)
    scenario = _scenario(demo_loaded, version, "OLD-1")
    r = _client(PublicationAudience.PUBLIC).post(f"/api/v1/scenarios/{scenario.id}/runs", json={})
    assert r.status_code == 404
    assert queued == []
    assert demo_loaded.scalars(select(SimulationRun)).all() == []


def _finished_run(db: Session, scenario: Scenario) -> int:
    run = SimulationRun(
        scenario_id=scenario.id,
        status=SimulationRunStatus.SUCCEEDED,
        seed=1,
        code_version="test",
        model_version_slug="test",
        dataset_checksums={},
        requested_by="test",
        requested_role=UserRole.POLICY_ANALYST,
        finished_at=datetime(2026, 12, 1, tzinfo=UTC),
        is_demo=True,
    )
    db.add(run)
    db.commit()
    return run.id


def _hidden_version(db: Session, case: str) -> str | None:
    if case == "internal_only":
        return add_version(db, audience=PublicationAudience.INTERNAL)
    if case == "withdrawn":
        return add_version(db, status=PublicationStatus.WITHDRAWN)
    return None


@pytest.mark.parametrize("case", ["internal_only", "withdrawn", "no_version"])
def test_public_reads_never_show_a_hidden_scenario(demo_loaded: Session, case: str) -> None:
    district = _seed_phase6(demo_loaded)
    shown = _scenario(demo_loaded, "demo-grid-v1", district.code)
    shown_run = _finished_run(demo_loaded, shown)
    hidden = _scenario(demo_loaded, _hidden_version(demo_loaded, case))
    hidden_run = _finished_run(demo_loaded, hidden)
    public = _client(PublicationAudience.PUBLIC)

    body = public.get("/api/v1/scenarios").json()
    assert [(s["id"], s["latest_run_id"]) for s in body["data"]] == [(shown.id, shown_run)]
    assert body["meta"]["total"] == 1
    assert public.get(f"/api/v1/scenarios/runs/{shown_run}").status_code == 200

    missing = public.get("/api/v1/scenarios/runs/999999").json()["error"]["message"]
    for suffix in ("", "/brief"):
        r = public.get(f"/api/v1/scenarios/runs/{hidden_run}{suffix}")
        assert r.status_code == 404
        assert r.json()["error"]["message"] == missing.replace("999999", str(hidden_run))
    rerun = public.post(f"/api/v1/scenarios/{hidden.id}/runs", json={})
    absent = public.post("/api/v1/scenarios/999999/runs", json={})
    assert rerun.status_code == absent.status_code == 404
    assert rerun.json()["error"]["message"] == absent.json()["error"]["message"].replace(
        "999999", str(hidden.id)
    )


@pytest.mark.parametrize(
    ("case", "visible"), [("internal_only", True), ("withdrawn", False), ("no_version", True)]
)
def test_internal_reads(demo_loaded: Session, case: str, visible: bool) -> None:
    _seed_phase6(demo_loaded)
    scenario = _scenario(demo_loaded, _hidden_version(demo_loaded, case))
    run_id = _finished_run(demo_loaded, scenario)
    internal = _client(PublicationAudience.INTERNAL)
    ids = [s["id"] for s in internal.get("/api/v1/scenarios").json()["data"]]
    assert ids == ([scenario.id] if visible else [])
    status = internal.get(f"/api/v1/scenarios/runs/{run_id}").status_code
    assert status == (200 if visible else 404)


def test_profile_lists_only_visible_runs(demo_loaded: Session) -> None:
    district = _seed_phase6(demo_loaded)
    run_id = _finished_run(demo_loaded, _scenario(demo_loaded, "demo-grid-v1", district.code))
    other = add_version(demo_loaded, audience=PublicationAudience.INTERNAL)
    # A scenario stored against a hidden version but pointing at the public district.
    hidden = _scenario(demo_loaded, other)
    hidden.admin_unit_id = district.id
    demo_loaded.commit()
    _finished_run(demo_loaded, hidden)
    public = _client(PublicationAudience.PUBLIC)
    section = public.get(f"/api/v1/admin-units/{district.code}/profile").json()["data"][
        "simulations"
    ]
    assert [r["run_id"] for r in section["runs"]] == [run_id]
    assert section["null_reason"] is None
    other_district = public.get("/api/v1/admin-units/DEMO-B1/profile").json()["data"]["simulations"]
    assert other_district["runs"] == []
    assert other_district["null_reason"]
