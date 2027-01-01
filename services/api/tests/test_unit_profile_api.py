"""Metric registry, map values and unit profiles."""

import os
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import (
    AdminUnit,
    AdminUnitMetric,
    HazardExposureRecord,
    MarketPrice,
    Observation,
    SoilProfile,
    WaterBalanceRecord,
)
from app.domain import AdminLevel, DataNature, PriceStage, PublicationAudience
from app.geo.demo import load_demo
from app.main import create_app
from app.schemas.profile import SourcedValueOut
from app.services import metric_registry as reg
from app.services.unit_profile import NO_UPAZILA_DATA
from tests.metric_fixtures import MetricData, add_version, codes_at

pytestmark = pytest.mark.integration


@pytest.fixture
def data(demo_loaded: Session) -> MetricData:
    return MetricData(demo_loaded)


def _values(client: TestClient, metric: str, **params: str) -> dict[str, Any]:
    r = client.get(f"/api/v1/map/metrics/{metric}", params=params)
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()["data"]
    return out


def test_every_unit_has_a_value_or_a_reason(client: TestClient, data: MetricData) -> None:
    data.crop_value("DEMO-A1", 2023, 4.5)
    data.crop_value("DEMO-A2", 2023, None)
    body = _values(client, "boro_yield")
    codes = codes_at(data.db, AdminLevel.DISTRICT)
    assert set(body["values"]) == codes
    assert body["values"]["DEMO-A1"] == 4.5
    missing = {c for c, v in body["values"].items() if v is None}
    assert missing == codes - {"DEMO-A1"}
    assert set(body["null_reasons"]) == missing
    assert all(body["null_reasons"].values())
    assert body["boundary_version"] == "demo-grid-v1"
    assert body["period"] == "2023-24"
    assert body["unit"] == "t/ha"
    assert body["data_nature"] == "observed"
    assert body["dataset_slug"] == reg.CROP_SLUG
    assert body["citation"] == f"Citation for {reg.CROP_SLUG}"
    assert body["is_demo"] is True


def test_latest_period_is_the_default_and_older_ones_are_selectable(
    client: TestClient, data: MetricData
) -> None:
    data.crop_value("DEMO-A1", 2022, 4.0)
    data.crop_value("DEMO-A1", 2023, 4.5)
    body = _values(client, "boro_yield")
    assert body["available_periods"] == ["2023-24", "2022-23"]
    assert _values(client, "boro_yield", period="2022-23")["values"]["DEMO-A1"] == 4.0
    unknown = client.get("/api/v1/map/metrics/boro_yield", params={"period": "1999-00"})
    assert unknown.status_code == 400


def test_metric_without_any_data_is_all_null_with_reasons(
    client: TestClient, data: MetricData
) -> None:
    body = _values(client, "spei3")
    assert body["period"] is None
    assert body["available_periods"] == []
    assert set(body["values"].values()) == {None}
    assert set(body["null_reasons"]) == codes_at(data.db, AdminLevel.DISTRICT)


def test_price_change_uses_the_same_calendar_month(client: TestClient, data: MetricData) -> None:
    # A1 has a gap, so its 12th earlier observation is not the same month.
    for month in (1, 2, 3, 10, 11, 12):
        data.price("DEMO-A1", 2025, month, 40.0)
    data.price("DEMO-A1", 2026, 10, 50.0)
    data.price("DEMO-A1", 2026, 11, 44.0)
    data.price("DEMO-A2", 2026, 11, 60.0)  # nothing a year earlier
    data.price("DEMO-A1", 2026, 12, None)
    body = _values(client, "rice_price_yoy")
    assert body["period"] == "2026-11"  # December has no pair
    assert body["available_periods"] == ["2026-11", "2026-10"]
    assert body["values"]["DEMO-A1"] == pytest.approx(10.0)
    assert body["values"]["DEMO-A2"] is None
    assert "2025-11" in body["null_reasons"]["DEMO-A2"]
    assert "2026-11" in body["null_reasons"]["DEMO-B1"]


def test_zero_price_a_year_earlier_gives_no_percentage(
    client: TestClient, data: MetricData
) -> None:
    data.price("DEMO-A1", 2025, 5, 0.0)
    data.price("DEMO-A1", 2026, 5, 40.0)
    data.price("DEMO-A2", 2025, 5, 40.0)
    data.price("DEMO-A2", 2026, 5, 40.0)
    body = _values(client, "rice_price_yoy")
    assert body["values"]["DEMO-A1"] is None
    assert body["values"]["DEMO-A2"] == 0.0


def test_heat_months_need_twelve_known_months(client: TestClient, data: MetricData) -> None:
    for month in range(1, 13):
        data.month("DEMO-A1", 2025, month, flag=int(month in (4, 5)))
        # A flag of 0 beside a missing temperature is not a measurement.
        data.month("DEMO-A2", 2025, month, temp=None if month == 7 else 30.0)
        if month != 2:
            data.month("DEMO-B1", 2025, month)
    data.month("DEMO-A1", 2026, 1)  # an unfinished year is never the default
    body = _values(client, "heat_stress_months")
    assert body["period"] == "2025"
    assert body["available_periods"] == ["2025"]
    assert body["values"]["DEMO-A1"] == 2
    assert body["values"]["DEMO-A2"] is None
    assert "11 of 12" in body["null_reasons"]["DEMO-A2"]
    assert "11 of 12" in body["null_reasons"]["DEMO-B1"]
    assert "0 of 12" in body["null_reasons"]["DEMO-B2"]


def test_flood_periods_follow_time_order(client: TestClient, data: MetricData) -> None:
    data.flood("DEMO-A1", date(2026, 11, 21), 5.0)
    data.flood("DEMO-A1", date(2026, 12, 1), 0.0)
    body = _values(client, "flooded_cropland")
    assert body["available_periods"] == ["2026-12-D1", "2026-11-D3"]
    assert body["values"]["DEMO-A1"] == 0.0  # a measured zero stays zero


def test_landscape_metrics_work_at_both_levels(client: TestClient, data: MetricData) -> None:
    upazila = sorted(codes_at(data.db, AdminLevel.UPAZILA))[0]
    data.landscape("DEMO-A1", "lc_40", 61.5)
    data.landscape(upazila, "lc_40", None, reason="No classified cell.")
    assert _values(client, "cropland_share")["values"]["DEMO-A1"] == 61.5
    body = _values(client, "cropland_share", level="upazila")
    assert set(body["values"]) == codes_at(data.db, AdminLevel.UPAZILA)
    assert body["null_reasons"][upazila] == "No classified cell."


def test_a_district_metric_gives_upazilas_a_reason(client: TestClient, data: MetricData) -> None:
    body = client.get("/api/v1/map/metrics/boro_yield?level=upazila").json()["data"]
    assert body["level"] == "upazila"
    assert body["values"]
    assert set(body["values"].values()) == {None}
    assert set(body["null_reasons"]) == set(body["values"])
    assert all("district" in reason for reason in body["null_reasons"].values())
    assert body["period"] is None


def test_bad_requests_are_named(client: TestClient, data: MetricData) -> None:
    r = client.get("/api/v1/map/metrics/boro_yield", params={"level": "division"})
    assert r.status_code == 400
    assert "district" in r.json()["error"]["message"]
    assert client.get("/api/v1/map/metrics/not_a_metric").status_code == 404
    r = client.get("/api/v1/map/metrics/cropland_share", params={"level": "division"})
    assert r.status_code == 400
    assert client.get("/api/v1/map/metrics/boro_yield?boundary_version=nope").status_code == 404


def test_catalogue_lists_levels_periods_and_both_languages(
    client: TestClient, data: MetricData
) -> None:
    data.crop_value("DEMO-A1", 2023, 4.5)
    body = client.get("/api/v1/map/metrics").json()["data"]
    assert body["boundary_version"] == "demo-grid-v1"
    metrics = {m["id"]: m for m in body["metrics"]}
    assert set(metrics) == {
        "boro_yield",
        "boro_production",
        "boro_area",
        "spei3",
        "heat_stress_months",
        "flooded_cropland",
        "rice_price_yoy",
        "cropland_share",
        "tree_cover_share",
        "water_share",
        "drainage_density",
    }
    assert metrics["boro_yield"]["levels"] == ["district"]
    assert metrics["boro_yield"]["available_periods"] == ["2023-24"]
    assert metrics["cropland_share"]["levels"] == ["district", "upazila"]
    assert {i for i, m in metrics.items() if m["diverging"]} == {"spei3", "rice_price_yoy"}
    for metric in metrics.values():
        for key in ("label_en", "label_bn", "note_en", "note_bn", "unit", "dataset_slug"):
            assert metric[key], (metric["id"], key)


def test_unpublished_boundaries_and_tokens_are_enforced(db: Session) -> None:
    load_demo(db, audience=PublicationAudience.INTERNAL)
    url = os.environ["DATABASE_URL"]
    public = TestClient(create_app(Settings(database_url=url)))
    token = "metric-test-token-0123456789abcdef"
    internal = TestClient(
        create_app(
            Settings(
                database_url=url,
                spatial_audience=PublicationAudience.INTERNAL,
                internal_access_token=token,
            )
        )
    )
    for path in ("/api/v1/map/metrics", "/api/v1/map/metrics/boro_yield"):
        assert public.get(path).status_code == 404
        assert internal.get(path).status_code == 401
        ok = internal.get(path, headers={"Authorization": f"Bearer {token}"})
        assert ok.status_code == 200
        assert ok.headers["x-spatial-audience"] == "internal"


def test_another_boundary_version_returns_only_its_own_units(
    client: TestClient, data: MetricData
) -> None:
    data.crop_value("DEMO-A1", 2023, 4.5)
    version = add_version(data.db)
    data.crop_value("OLD-1", 2020, 3.0)
    old = _values(client, "boro_yield", boundary_version=version)
    assert old["boundary_version"] == version
    assert old["values"] == {"OLD-1": 3.0}
    assert old["available_periods"] == ["2020-21"]
    assert _values(client, "boro_yield")["available_periods"] == ["2023-24"]


def test_new_rows_are_visible_at_once_even_from_an_older_run(
    client: TestClient, data: MetricData
) -> None:
    older, newer = data.run(reg.WORLDCOVER_SLUG), data.run(reg.WORLDCOVER_SLUG)
    data.landscape("DEMO-A1", "lc_40", 10.0, run=newer)
    first = client.get("/api/v1/map/metrics/cropland_share")
    data.landscape("DEMO-A2", "lc_40", 20.0, run=older)
    second = client.get(
        "/api/v1/map/metrics/cropland_share", headers={"If-None-Match": first.headers["etag"]}
    )
    assert second.status_code == 200
    assert second.json()["data"]["values"]["DEMO-A2"] == 20.0


def test_etag_revalidation(client: TestClient, data: MetricData) -> None:
    data.crop_value("DEMO-A1", 2023, 4.5)
    for path in ("/api/v1/map/metrics", "/api/v1/map/metrics/boro_yield"):
        first = client.get(path)
        etag = first.headers["etag"]
        assert first.headers["cache-control"] == "private, no-cache"
        same = client.get(path, headers={"If-None-Match": f'"other", {etag}'})
        assert same.status_code == 304
        assert same.content == b""
        assert same.headers["etag"] == etag
        assert same.headers["cache-control"] == "private, no-cache"
    data.crop_value("DEMO-A2", 2024, 5.0)
    changed = client.get(path, headers={"If-None-Match": etag})
    assert changed.status_code == 200
    assert changed.headers["etag"] != etag


def test_sourced_value_requires_its_source_or_a_reason() -> None:
    full: dict[str, Any] = {
        "value": 1.0,
        "unit": "t",
        "period": "2021",
        "data_nature": DataNature.OBSERVED,
        "dataset_slug": "x",
    }
    SourcedValueOut(**full)
    SourcedValueOut(value=None, null_reason="No data")
    for key in ("unit", "period", "data_nature", "dataset_slug"):
        with pytest.raises(ValidationError, match="source"):
            SourcedValueOut(**(full | {key: None}))
    with pytest.raises(ValidationError, match="reason"):
        SourcedValueOut(value=None)
    with pytest.raises(ValidationError, match="reason"):
        SourcedValueOut(**full, null_reason="but it has a value")


DISTRICT_SECTIONS = ("crops", "climate", "drought_heat", "flood", "soil", "prices")


def _profile(client: TestClient, code: str, **params: str) -> dict[str, Any]:
    r = client.get(f"/api/v1/admin-units/{code}/profile", params=params)
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()["data"]
    return out


def _items(section: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["id"]: item for item in section["items"]}


def _all_items(node: Any) -> list[dict[str, Any]]:
    if isinstance(node, list):
        return [i for child in node for i in _all_items(child)]
    if isinstance(node, dict):
        own = [node] if "data_nature" in node and "label_en" in node and "id" in node else []
        return own + [i for child in node.values() for i in _all_items(child)]
    return []


def _fill(data: MetricData, code: str) -> None:
    for year, value in ((2021, 4.0), (2022, None), (2023, 4.5)):
        data.crop_value(code, year, value)
    for month in range(1, 13):
        data.month(code, 2025, month, spei=-1.7, flag=int(month == 4))
        data.climate(code, 2025, month, "precip_mm", 10.0)
        data.climate(code, 2025, month, "temp_mean_c", 20.0 + month)
    data.flood(code, date(2026, 11, 21), 9000.0)
    data.flood(code, date(2026, 12, 1), 5.0)
    data.price(code, 2025, 10, 40.0)
    data.price(code, 2026, 10, 50.0)
    data.price(code, 2026, 11, 51.0)
    data.soil(code)


def _upazila_of(data: MetricData, district: str) -> str:
    parent = data.unit(district)
    return sorted(data.db.scalars(select(AdminUnit.code).where(AdminUnit.parent_id == parent.id)))[
        0
    ]


def test_district_profile_matches_the_map(client: TestClient, data: MetricData) -> None:
    _fill(data, "DEMO-A1")
    data.landscape("DEMO-A1", "lc_40", 61.5)
    data.landscape("DEMO-A1", "area_km2", 100.0, unit="km2", period="static")
    body = _profile(client, "DEMO-A1")
    assert body["boundary_version"] == "demo-grid-v1"
    assert body["identity"]["code"] == "DEMO-A1"
    assert body["identity"]["area"]["value"] == 100.0
    assert [(h["level"], h["code"]) for h in body["hierarchy"]] == [("division", "DEMO-A")]
    assert body["parent_district"] is None

    for section, item_id in (
        ("crops", "boro_yield"),
        ("drought_heat", "spei3"),
        ("drought_heat", "heat_stress_months"),
        ("flood", "flooded_cropland"),
        ("prices", "rice_price_yoy"),
    ):
        item, shown = _items(body[section])[item_id], _values(client, item_id)
        assert (item["value"], item["period"]) == (shown["values"]["DEMO-A1"], shown["period"])
        assert item["value"] is not None
    assert _items(body["landscape"])["lc_40"]["value"] == 61.5


def test_district_profile_details(client: TestClient, data: MetricData) -> None:
    _fill(data, "DEMO-A1")
    body = _profile(client, "DEMO-A1")
    trend = next(s for s in body["crops"]["series"] if s["id"] == "boro_yield")
    assert trend["points"] == [
        {"period": "2021-22", "value": 4.0},
        {"period": "2022-23", "value": None},
        {"period": "2023-24", "value": 4.5},
    ]
    climate = _items(body["climate"])
    assert (climate["rain_annual"]["value"], climate["rain_annual"]["period"]) == (120.0, "2025")
    assert climate["temp_mean"]["value"] == 26.5
    assert climate["temp_max"]["value"] is None
    assert "12 months" in climate["temp_max"]["null_reason"]
    flood = _items(body["flood"])
    assert (flood["flood_peak"]["value"], flood["flood_peak"]["period"]) == (9000.0, "2026-11-D3")
    price = _items(body["prices"])["rice_price"]
    assert (price["value"], price["unit"], price["period"]) == (51.0, "BDT/kg", "2026-11")
    soil = _items(body["soil"])
    assert soil["ph"]["value"] == 6.1
    assert soil["organic_carbon"]["value"] is None
    assert soil["suitability_boro"]["value"] == "high"
    assert soil["salinity"]["value"] is None
    assert "SRDI" in soil["salinity"]["null_reason"]
    alerts = {a["category"]: a for a in body["alerts"]["items"]}
    # November has no price a year earlier, so there is no price alert.
    assert set(alerts) == {"drought", "flood_exposure"}
    assert alerts["drought"]["dataset_slug"] == reg.WATER_SLUG
    assert body["simulations"]["runs"] == []
    assert body["simulations"]["null_reason"]


def test_every_profile_value_is_sourced_or_explained(client: TestClient, data: MetricData) -> None:
    _fill(data, "DEMO-A1")
    for code in ("DEMO-A1", "DEMO-B2", _upazila_of(data, "DEMO-A1")):
        body = _profile(client, code)
        items = _all_items(body)
        assert len(items) > 20
        cited = {s["dataset_slug"]: s for s in body["sources"]}
        for item in items:
            if "value" not in item:
                continue
            SourcedValueOut(**{k: item[k] for k in SourcedValueOut.model_fields})
            if item["value"] is not None:
                assert item["dataset_slug"] in cited
                assert item["label_bn"]
        assert all(s["citation"] and s["is_demo"] for s in cited.values())


def test_district_values_stay_under_the_parent(client: TestClient, data: MetricData) -> None:
    _fill(data, "DEMO-A1")
    upazila = _upazila_of(data, "DEMO-A1")
    data.landscape(upazila, "lc_40", 42.0)
    body = _profile(client, upazila)
    assert [h["level"] for h in body["hierarchy"]] == ["division", "district"]
    for name in DISTRICT_SECTIONS:
        assert body[name]["items"] == []
        assert body[name]["series"] == []
        assert body[name]["null_reason"] == NO_UPAZILA_DATA
    assert body["alerts"]["items"] == []
    assert body["alerts"]["null_reason"]
    assert _items(body["landscape"])["lc_40"]["value"] == 42.0
    parent = body["parent_district"]
    assert (parent["code"], parent["name_en"]) == ("DEMO-A1", data.unit("DEMO-A1").name_en)
    district = _profile(client, "DEMO-A1")
    for name in DISTRICT_SECTIONS:
        assert parent["sections"][name] == district[name]
    assert "landscape" not in parent["sections"]


def test_profile_errors_version_and_etag(client: TestClient, data: MetricData) -> None:
    assert client.get("/api/v1/admin-units/DEMO-A/profile").status_code == 400
    assert client.get("/api/v1/admin-units/NOPE/profile").status_code == 404
    version = add_version(data.db)
    assert client.get("/api/v1/admin-units/OLD-1/profile").status_code == 404
    old = _profile(client, "OLD-1", boundary_version=version)
    assert old["boundary_version"] == version
    first = client.get("/api/v1/admin-units/DEMO-A1/profile")
    again = client.get(
        "/api/v1/admin-units/DEMO-A1/profile", headers={"If-None-Match": first.headers["etag"]}
    )
    assert again.status_code == 304


def test_real_rows_never_mix_into_demo_units(client: TestClient, data: MetricData) -> None:
    """A newer row of the other kind, under the same dataset and unit, changes nothing."""
    _fill(data, "DEMO-A1")
    db = data.db
    db.scalars(select(SoilProfile)).one().depth_interval = "0-60cm"
    db.commit()
    models = (Observation, WaterBalanceRecord, HazardExposureRecord, MarketPrice, SoilProfile)
    tables: tuple[Any, ...] = (*models, AdminUnitMetric)
    known = {m: set(db.scalars(select(m.id))) for m in tables}

    def served() -> list[Any]:
        report = client.get("/api/v1/reports/district/DEMO-A1").json()["data"]
        assert report.pop("generated_at")
        assert report["is_demo"] is True
        brief = client.get("/api/v1/reports/district/DEMO-A1/markdown").text
        assert "SYNTHETIC DEMO DATA" in brief
        values = [_values(client, metric) for metric in reg.METRICS]
        return [_profile(client, "DEMO-A1"), report, *values]

    before = served()
    for variable in ("yield_t_ha", "area_ha", "production_mt"):
        data.crop_value("DEMO-A1", 2030, 99.0, variable)
    for month in range(1, 13):
        data.month("DEMO-A1", 2030, month, spei=-3.0, temp=45.0, flag=1)
        for variable in ("precip_mm", "temp_mean_c", "temp_max_c"):
            data.climate("DEMO-A1", 2030, month, variable, 99.0)
    data.season("DEMO-A1", 2030)
    data.flood("DEMO-A1", date(2030, 8, 1), 9e6)
    data.price("DEMO-A1", 2029, 8, 10.0)
    data.price("DEMO-A1", 2030, 8, 99.0)
    data.soil("DEMO-A1")
    data.landscape("DEMO-A1", "lc_40", 99.0, period="2030")
    for model in tables:
        for row in db.scalars(select(model).where(model.id.not_in(known[model]))):
            row.is_demo = False
    db.commit()
    assert served() == before


def test_price_alerts_compare_within_one_provider(client: TestClient, data: MetricData) -> None:
    db = data.db
    data.price("DEMO-A1", 2025, 11, 40.0)
    data.price("DEMO-A1", 2026, 11, 41.0)
    # The other provider is half the price. Only a mix of the two looks like a surge.
    for year, month, value in ((2025, 11, 20.0), (2026, 10, 20.5)):
        db.add(
            MarketPrice(
                dataset_id=data.datasets[reg.FLOOD_SLUG].id,
                admin_unit_id=data.unit("DEMO-A1").id,
                commodity_code="rice_coarse",
                commodity_name="Rice (coarse)",
                price_stage=PriceStage.RETAIL,
                unit="BDT/kg",
                period_start=date(year, month, 1),
                period_end=date(year, month, 28),
                period_label=f"{year}-{month}",
                value=value,
                data_nature=DataNature.OBSERVED,
                is_demo=True,
            )
        )
    db.commit()
    alerts = _profile(client, "DEMO-A1")["alerts"]["items"]
    assert [a for a in alerts if a["category"] == "price_surge"] == []
