"""Unit and integration tests for Advanced Analytics API (DSS-04/06, GEO-14, SIM-08/09)."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AdminUnit,
    Crop,
    Dataset,
    DatasetVariable,
    FoodBalanceRecord,
    HazardExposureRecord,
    MarketPrice,
    Observation,
    SoilProfile,
    Source,
    WaterBalanceRecord,
)
from app.domain import (
    AdminLevel,
    CropSeason,
    DataNature,
    HazardType,
    IngestionStatus,
    PriceStage,
    SuitabilityClass,
    VariableValueType,
)
from app.services import metric_registry as reg
from app.services.analytics import _percentile_pure, _spearman_pure
from app.services.simulation_inputs import FOOD_SLUG
from tests.metric_fixtures import MetricData, add_version, seed_baseline


def test_spearman_and_percentile_pure_math() -> None:
    xs = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert abs(_spearman_pure(xs, [2.0, 4.0, 6.0, 8.0, 10.0]) - 1.0) < 1e-6
    assert abs(_spearman_pure(xs, [10.0, 8.0, 6.0, 4.0, 2.0]) + 1.0) < 1e-6
    assert _percentile_pure([10.0, 20.0, 30.0, 40.0, 50.0], 50.0) == 30.0
    assert _percentile_pure([10.0, 20.0, 30.0, 40.0, 50.0], 95.0) == 48.0


@pytest.mark.integration
def test_advanced_analytics_endpoints_end_to_end(demo_loaded: Session, client: TestClient) -> None:
    src = Source(slug="adv-test-src", name="Adv Test", publisher="Test Org")
    demo_loaded.add(src)
    demo_loaded.flush()

    ds = Dataset(
        slug=reg.CROP_SLUG,
        source_id=src.id,
        title="Advanced Analytics Test Dataset",
        data_nature=DataNature.OBSERVED,
        ingestion_status=IngestionStatus.INGESTED,
    )
    water, food = (
        Dataset(
            slug=slug,
            source_id=src.id,
            title=slug,
            data_nature=DataNature.ESTIMATED,
            ingestion_status=IngestionStatus.INGESTED,
        )
        for slug in (reg.WATER_SLUG, FOOD_SLUG)
    )
    demo_loaded.add_all([ds, water, food])
    demo_loaded.flush()
    demo_loaded.add(
        FoodBalanceRecord(
            dataset_id=food.id,
            item_code="rice_products",
            item_name="Rice and products",
            year=2023,
            production_kt=60601.0,
            import_kt=563.0,
            export_kt=15.0,
            domestic_supply_kt=60675.0,
            data_nature=DataNature.OBSERVED,
            is_demo=True,
        )
    )

    v_area = DatasetVariable(
        dataset_id=ds.id,
        code="area_ha",
        name="Area",
        unit="ha",
        value_type=VariableValueType.NUMERIC,
    )
    v_yld = DatasetVariable(
        dataset_id=ds.id,
        code="yield_t_ha",
        name="Yield",
        unit="t/ha",
        value_type=VariableValueType.NUMERIC,
    )
    v_prod = DatasetVariable(
        dataset_id=ds.id,
        code="production_mt",
        name="Production",
        unit="t",
        value_type=VariableValueType.NUMERIC,
    )
    demo_loaded.add_all([v_area, v_yld, v_prod])

    crop = Crop(code="rice_boro", name_en="Boro rice", season=CropSeason.BORO, is_pilot=True)
    demo_loaded.add(crop)
    demo_loaded.flush()

    districts = demo_loaded.scalars(
        select(AdminUnit)
        .where(AdminUnit.level == AdminLevel.DISTRICT)
        .order_by(AdminUnit.code)
        .limit(3)
    ).all()
    assert len(districts) >= 2

    for idx, u in enumerate(districts):
        for period, yr, yld in [
            ("2022-23", 2022, 4.1 + 0.2 * idx),
            ("2023-24", 2023, 4.2 + 0.25 * idx),
        ]:
            area = 100_000.0 + 20_000.0 * idx
            prod = area * yld
            for var, val in [(v_area, area), (v_yld, yld), (v_prod, prod)]:
                demo_loaded.add(
                    Observation(
                        dataset_id=ds.id,
                        variable_id=var.id,
                        admin_unit_id=u.id,
                        crop_id=crop.id,
                        period_start=date(yr, 11, 1),
                        period_end=date(yr + 1, 5, 31),
                        period_label=period,
                        value=val,
                        data_nature=DataNature.OBSERVED,
                        is_demo=True,
                    )
                )
        demo_loaded.add(
            WaterBalanceRecord(
                dataset_id=water.id,
                is_demo=True,
                admin_unit_id=u.id,
                crop_id=crop.id,
                record_kind="seasonal_irrigation",
                period_start=date(2023, 11, 1),
                period_end=date(2024, 5, 31),
                period_label="2023-24",
                etc_mm=650.0,
                precip_mm=200.0,
                effective_precip_mm=160.0,
                irrigation_efficiency=0.60,
                irrigation_volume_mcm=750.0 + 150.0 * idx,
                data_nature=DataNature.ESTIMATED,
            )
        )
        demo_loaded.add(
            WaterBalanceRecord(
                is_demo=True,
                dataset_id=ds.id,
                admin_unit_id=u.id,
                record_kind="monthly_drought",
                period_start=date(2024, 4, 1),
                period_end=date(2024, 4, 30),
                period_label="2024-04",
                spei_3=-1.7 if idx == 0 else -0.3,
                max_temp_c=39.2 if idx == 0 else 34.5,
                data_nature=DataNature.ESTIMATED,
            )
        )
        demo_loaded.add(
            HazardExposureRecord(
                is_demo=True,
                dataset_id=ds.id,
                admin_unit_id=u.id,
                hazard_type=HazardType.FLOOD_EXPOSURE,
                period_start=date(2024, 8, 1),
                period_end=date(2024, 8, 10),
                period_label="2024-08-D1",
                exposed_area_ha=30_000.0,
                exposed_cropland_ha=22_000.0 if idx == 0 else 1_000.0,
                unit="ha",
                data_nature=DataNature.OBSERVED,
            )
        )
        demo_loaded.add(
            SoilProfile(
                dataset_id=ds.id,
                admin_unit_id=u.id,
                depth_interval="0-30cm",
                ph_h2o=6.1,
                salinity_ec_ds_m=None,
                salinity_status="blocked_srdi_agreement",
                suitability_boro=SuitabilityClass.HIGH,
                suitability_aman=SuitabilityClass.HIGH,
                suitability_aus=SuitabilityClass.MODERATE,
                data_nature=DataNature.ESTIMATED,
            )
        )
        demo_loaded.add(
            MarketPrice(
                is_demo=True,
                dataset_id=ds.id,
                admin_unit_id=u.id,
                commodity_code="rice_coarse",
                commodity_name="Rice (coarse)",
                price_stage=PriceStage.RETAIL,
                unit="BDT/kg",
                period_start=date(2024, 1, 1),
                period_end=date(2024, 1, 31),
                period_label="2024-01",
                value=45.0,
                data_nature=DataNature.OBSERVED,
            )
        )
        demo_loaded.add(
            MarketPrice(
                is_demo=True,
                dataset_id=ds.id,
                admin_unit_id=u.id,
                commodity_code="rice_coarse",
                commodity_name="Rice (coarse)",
                price_stage=PriceStage.RETAIL,
                unit="BDT/kg",
                period_start=date(2025, 1, 1),
                period_end=date(2025, 1, 31),
                period_label="2025-01",
                value=55.0 if idx == 0 else 46.0,
                data_nature=DataNature.OBSERVED,
            )
        )
    demo_loaded.commit()

    d0 = districts[0].code

    # 1. Alerts (DSS-06)
    r_alerts = client.get("/api/v1/analytics/alerts")
    assert r_alerts.status_code == 200
    a_data = r_alerts.json()["data"]
    assert a_data["total_alerts"] >= 3
    assert a_data["critical_count"] >= 2
    assert any("SRDI" in u for u in a_data["unmonitored_domains"])

    # 2. Explainability (DSS-04)
    r_exp = client.get(f"/api/v1/analytics/explain/{d0}?crop_code=rice_boro")
    assert r_exp.status_code == 200
    e_data = r_exp.json()["data"]
    assert e_data["supports_causal_claims"] is False
    assert len(e_data["contributions"]) == 5

    # 3. Timeline (GEO-14)
    r_tl = client.get("/api/v1/analytics/timeline?crop_code=rice_boro")
    assert r_tl.status_code == 200
    t_data = r_tl.json()["data"]
    assert len(t_data["years"]) == 2
    assert t_data["years"][-1]["period_label"] == "2023-24"

    # 4. Optimizer (SIM-08)
    r_opt = client.get(
        "/api/v1/analytics/optimize?crop_code=rice_boro&water_budget_pct=92&min_equity_floor_pct=80"
    )
    assert r_opt.status_code == 200
    o_data = r_opt.json()["data"]
    assert o_data["supports_causal_claims"] is False
    assert o_data["districts_count"] == len(districts)
    assert o_data["water_saved_mm3"] > 0

    # 5. Ensemble sensitivity (SIM-09)
    r_sens = client.get(
        f"/api/v1/analytics/sensitivity?admin_code={d0}&crop_code=rice_boro&n_samples=30&seed=99"
    )
    assert r_sens.status_code == 200
    s_data = r_sens.json()["data"]
    assert s_data["supports_causal_claims"] is False
    assert len(s_data["parameters"]) == 5
    assert len(s_data["quantiles"]) == 5


@pytest.mark.integration
def test_price_alert_needs_the_same_month_a_year_earlier(
    demo_loaded: Session, client: TestClient
) -> None:
    data = MetricData(demo_loaded)
    # A1: a real pair, +25%. With a gap in the series its 12th earlier row is 2024-11 at 20.
    data.price("DEMO-A1", 2024, 11, 20.0)
    data.price("DEMO-A1", 2025, 1, 40.0)
    for month in range(2, 13):
        data.price("DEMO-A1", 2025, month, 41.0)
    data.price("DEMO-A1", 2026, 1, 50.0)
    # A2: no price for 2025-01, so nothing to compare with.
    data.price("DEMO-A2", 2024, 12, 20.0)
    data.price("DEMO-A2", 2026, 1, 50.0)
    # B1: an older pair does not stand in for the newest month.
    data.price("DEMO-B1", 2024, 1, 20.0)
    data.price("DEMO-B1", 2025, 1, 40.0)
    data.price("DEMO-B1", 2026, 2, 41.0)

    r = client.get("/api/v1/analytics/alerts", params={"category": "price_surge"})
    alerts = r.json()["data"]["alerts"]
    assert [(a["admin_code"], a["period_label"], a["observed_value"]) for a in alerts] == [
        ("DEMO-A1", "2026-01", 25.0)
    ]


@pytest.mark.integration
def test_sensitivity_uses_the_requested_version(demo_loaded: Session, client: TestClient) -> None:
    data = seed_baseline(demo_loaded)
    version = add_version(demo_loaded)
    data.crop_value("OLD-1", 2023, 500.0, "area_ha")
    data.crop_value("OLD-1", 2023, 1000.0, "production_mt")
    data.season("OLD-1", 2023)

    def production(**params: str) -> float:
        r = client.get("/api/v1/analytics/sensitivity", params={"n_samples": "20", **params})
        assert r.status_code == 200, r.text
        rows = {q["metric_code"]: q["baseline"] for q in r.json()["data"]["quantiles"]}
        return float(rows["production_mt"])

    assert production(admin_code="OLD-1", boundary_version=version) == 1000.0
    assert production(boundary_version=version) == 1000.0
    assert production(admin_code="DEMO-A1") == 4100.0
    assert production() == 43000.0


@pytest.mark.integration
@pytest.mark.parametrize("scope", ["DEMO-A1", None])
def test_sensitivity_names_a_missing_input(
    demo_loaded: Session, client: TestClient, scope: str | None
) -> None:
    data = seed_baseline(demo_loaded)
    for row in demo_loaded.scalars(
        select(WaterBalanceRecord).where(
            WaterBalanceRecord.admin_unit_id == data.unit("DEMO-A1").id
        )
    ):
        demo_loaded.delete(row)
    demo_loaded.commit()
    params = {"admin_code": scope} if scope else {}
    r = client.get("/api/v1/analytics/sensitivity", params=params)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "baseline_unavailable"
    assert "DEMO-A1" in r.json()["error"]["message"]
