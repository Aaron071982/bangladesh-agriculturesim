"""Phase 3 API, ETL, forecasting-load, basemap-range, and least-privilege role tests."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from geoalchemy2.shape import from_shape
from shapely.geometry import box
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import (
    AdminUnit,
    Crop,
    Dataset,
    DatasetVariable,
    Forecast,
    ModelVersion,
    Observation,
    Source,
    SpatialAsset,
)
from app.domain import (
    AccessClassification,
    AdminLevel,
    AssetKind,
    AssetRole,
    AssuranceMilestone,
    CropSeason,
    DataNature,
    ForecastHorizonType,
    IngestionStatus,
    LicenseStatus,
    ObservationQualityFlag,
    PublicationAudience,
    QualityStatus,
    VariableValueType,
)
from app.geo import governance
from app.geo.registry import get_layer
from app.main import create_app
from app.services import intelligence


def _seed_phase3_fixture(session: Session) -> tuple[AdminUnit, Crop, ModelVersion]:
    """Seed minimal real-shaped crop, climate, model, and forecast rows on top of demo_loaded."""
    district = session.scalars(
        select(AdminUnit).where(AdminUnit.level == AdminLevel.DISTRICT).order_by(AdminUnit.code)
    ).first()
    assert district is not None

    now = datetime.now(UTC)
    src = Source(
        slug="test-brri-bbs",
        name="Test BRRI/BBS",
        publisher="BRRI / BBS",
        is_demo=False,
    )
    session.add(src)
    session.flush()

    crop_ds = Dataset(
        slug="brri-bbs-district-rice-2012-2024",
        source=src,
        title="Test BRRI/BBS District Rice",
        data_nature=DataNature.OBSERVED,
        license_status=LicenseStatus.UNVERIFIED,
        ingestion_status=IngestionStatus.INGESTED,
        citation="BRRI / BBS Year Book of Agricultural Statistics",
        is_demo=False,
    )
    nasa_ds = Dataset(
        slug="nasa-power-ag-monthly-2012-2025",
        source=src,
        title="Test NASA POWER Climate",
        data_nature=DataNature.ESTIMATED,
        license_name="NASA Open Data",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by="test",
        license_verified_at=now,
        ingestion_status=IngestionStatus.INGESTED,
        citation="NASA LaRC POWER Project",
        is_demo=False,
    )
    session.add_all([crop_ds, nasa_ds])
    session.flush()

    v_area = DatasetVariable(
        dataset=crop_ds,
        code="area_ha",
        name="Area",
        unit="ha",
        value_type=VariableValueType.NUMERIC,
    )
    v_yld = DatasetVariable(
        dataset=crop_ds,
        code="yield_t_ha",
        name="Yield",
        unit="t/ha",
        value_type=VariableValueType.NUMERIC,
    )
    v_prod = DatasetVariable(
        dataset=crop_ds,
        code="production_mt",
        name="Production",
        unit="t",
        value_type=VariableValueType.NUMERIC,
    )
    v_precip = DatasetVariable(
        dataset=nasa_ds,
        code="precip_mm",
        name="Precip",
        unit="mm",
        value_type=VariableValueType.NUMERIC,
    )
    v_temp = DatasetVariable(
        dataset=nasa_ds,
        code="temp_mean_c",
        name="Temp",
        unit="Cel",
        value_type=VariableValueType.NUMERIC,
    )
    session.add_all([v_area, v_yld, v_prod, v_precip, v_temp])

    crop = Crop(
        code="rice_boro",
        name_en="Boro rice",
        name_bn="বোরো ধান",
        season=CropSeason.BORO,
        growing_window="Dec-May",
        is_pilot=True,
    )
    session.add(crop)
    session.flush()

    for var, val in ((v_area, 50000.0), (v_yld, 4.25), (v_prod, 212500.0)):
        session.add(
            Observation(
                dataset=crop_ds,
                variable=var,
                admin_unit=district,
                crop=crop,
                period_start=date(2023, 7, 1),
                period_end=date(2024, 6, 30),
                period_label="2023-24",
                value=val,
                data_nature=DataNature.OBSERVED,
                quality_flag=ObservationQualityFlag.OK,
                is_demo=False,
            )
        )
    # Missing value must remain NULL, never zero-filled.
    session.add(
        Observation(
            dataset=crop_ds,
            variable=v_yld,
            admin_unit=district,
            crop=crop,
            period_start=date(2022, 7, 1),
            period_end=date(2023, 6, 30),
            period_label="2022-23",
            value=None,
            data_nature=DataNature.OBSERVED,
            quality_flag=ObservationQualityFlag.MISSING,
            quality_notes="Missing value kept NULL",
            is_demo=False,
        )
    )
    session.add_all(
        [
            Observation(
                dataset=nasa_ds,
                variable=v_precip,
                admin_unit=district,
                crop=None,
                period_start=date(2024, 3, 1),
                period_end=date(2024, 3, 31),
                period_label="2024-03",
                value=45.2,
                data_nature=DataNature.ESTIMATED,
                quality_flag=ObservationQualityFlag.OK,
                is_demo=False,
            ),
            Observation(
                dataset=nasa_ds,
                variable=v_temp,
                admin_unit=district,
                crop=None,
                period_start=date(2024, 3, 1),
                period_end=date(2024, 3, 31),
                period_label="2024-03",
                value=25.4,
                data_nature=DataNature.ESTIMATED,
                quality_flag=ObservationQualityFlag.OK,
                is_demo=False,
            ),
        ]
    )

    mv = ModelVersion(
        slug="boro-yield-ridge-v1",
        name="Boro Yield Ridge",
        algorithm="Ridge Regression",
        target_variable="yield_t_ha",
        target_unit="t/ha",
        crop=crop,
        training_start=date(2012, 7, 1),
        training_end=date(2024, 6, 30),
        split_strategy="expanding_window",
        horizon_type=ForecastHorizonType.NEAR_TERM_2026_2028,
        seed=42,
        is_baseline=True,
        beats_baselines=True,
        model_card={
            "model_id": "boro-yield-ridge-v1",
            "version": "1.0.0",
            "supports_causal_claims": False,
            "limitations": ["Correlational only."],
        },
        backtest_metrics={"overall": {"mae": 0.14, "rmse": 0.21}},
        dataset_checksums={"brri": "a" * 64},
        is_active=True,
        is_demo=False,
    )
    session.add(mv)
    session.flush()

    session.add(
        Forecast(
            model_version=mv,
            admin_unit=district,
            crop=crop,
            variable_code="yield_t_ha",
            unit="t/ha",
            period_label="2024-25",
            period_start=date(2024, 7, 1),
            period_end=date(2025, 6, 30),
            horizon_type=ForecastHorizonType.NEAR_TERM_2026_2028,
            data_nature=DataNature.FORECAST,
            point_estimate=4.32,
            lower_80=4.05,
            upper_80=4.58,
            lower_95=3.90,
            upper_95=4.74,
            actual_value=None,
            is_backtest=False,
            is_pilot_district=True,
            is_demo=False,
        )
    )
    session.commit()
    return district, crop, mv


@pytest.mark.integration
def test_crops_climate_forecasts_and_reports_endpoints(
    client: TestClient, demo_loaded: Session
) -> None:
    district, _, mv = _seed_phase3_fixture(demo_loaded)

    r_crops = client.get("/api/v1/crops")
    assert r_crops.status_code == 200
    assert r_crops.json()["data"][0]["code"] == "rice_boro"

    # SIM-06: invalid crop code or variable returns 400.
    assert (
        client.get(
            "/api/v1/crops/observations", params={"crop_code": "nonexistent_crop"}
        ).status_code
        == 400
    )
    assert (
        client.get("/api/v1/crops/observations", params={"variable_code": "bad_var"}).status_code
        == 400
    )

    r_obs = client.get(
        "/api/v1/crops/observations",
        params={"crop_code": "rice_boro", "admin_code": district.code},
    )
    assert r_obs.status_code == 200
    obs_data = r_obs.json()["data"]
    assert len(obs_data) == 4
    # Missing value must stay NULL (None), never zero-filled.
    null_rows = [o for o in obs_data if o["period_label"] == "2022-23"]
    assert len(null_rows) == 1
    assert null_rows[0]["value"] is None
    assert null_rows[0]["quality_flag"] == "missing"

    r_sum = client.get("/api/v1/crops/summary")
    assert r_sum.status_code == 200
    assert r_sum.json()["data"]["latest_crop_year"] == "2023-24"

    r_clim = client.get("/api/v1/climate/observations", params={"admin_code": district.code})
    assert r_clim.status_code == 200
    clim_data = r_clim.json()["data"]
    assert len(clim_data) == 1
    assert clim_data[0]["precip_mm"] == 45.2
    assert clim_data[0]["data_nature"] == "estimated"

    r_models = client.get("/api/v1/forecasts/models")
    assert r_models.status_code == 200
    assert r_models.json()["data"][0]["slug"] == mv.slug

    r_fc = client.get("/api/v1/forecasts", params={"admin_code": district.code})
    assert r_fc.status_code == 200
    f0 = r_fc.json()["data"][0]
    assert (
        f0["lower_95"] <= f0["lower_80"] <= f0["point_estimate"] <= f0["upper_80"] <= f0["upper_95"]
    )

    r_rep = client.get(f"/api/v1/reports/district/{district.code}")
    assert r_rep.status_code == 200
    assert r_rep.json()["data"]["admin_code"] == district.code

    r_md = client.get(f"/api/v1/reports/district/{district.code}/markdown")
    assert r_md.status_code == 200
    assert "text/markdown" in r_md.headers["content-type"]
    assert district.name_en in r_md.text
    assert "BRRI / BBS" in r_md.text


@pytest.mark.integration
def test_phase3_read_services_succeed_under_read_only_bdtwin_api_role(
    demo_loaded: Session,
) -> None:
    """SEC-06: all new Phase 3 services must succeed under read-only bdtwin_api role."""
    district, _, mv = _seed_phase3_fixture(demo_loaded)
    demo_loaded.execute(text("SET LOCAL ROLE bdtwin_api"))
    assert len(intelligence.list_crops(demo_loaded)) == 1
    assert (
        intelligence.crop_summary(demo_loaded, PublicationAudience.INTERNAL).latest_crop_year
        == "2023-24"
    )
    assert (
        len(
            intelligence.list_climate_months(
                demo_loaded, PublicationAudience.INTERNAL, admin_code=district.code
            )
        )
        == 1
    )
    assert intelligence.get_model(demo_loaded, mv.slug).slug == mv.slug
    rep = intelligence.build_district_report(
        demo_loaded, PublicationAudience.INTERNAL, admin_code=district.code
    )
    assert rep.admin_code == district.code


@pytest.mark.integration
def test_pmtiles_basemap_http_range_serving_and_audience_gate(
    client: TestClient, demo_loaded: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PMTiles basemap supports HEAD and HTTP Range 206, contained under DATA_ROOT."""
    pm_dir = tmp_path / "processed" / "basemap"
    pm_dir.mkdir(parents=True)
    pm_file = pm_dir / "test.pmtiles"
    payload = b"PMTiles\x03" + b"0123456789abcdef" * 64
    pm_file.write_bytes(payload)
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))

    now = datetime.now(UTC)
    src = Source(slug="test-pmtiles-src", name="Protomaps", publisher="OSM", is_demo=False)
    demo_loaded.add(src)
    demo_loaded.flush()
    ds = Dataset(
        slug="test-pmtiles-ds",
        source=src,
        title="Test Basemap",
        data_nature=DataNature.REFERENCE,
        license_name="ODbL 1.0",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by="test",
        license_verified_at=now,
        license_evidence_uri="raw/odbl.txt",
        license_evidence_sha256="c" * 64,
        access_classification=AccessClassification.OPEN,
        quality_status=QualityStatus.PASSED,
        ingestion_status=IngestionStatus.INGESTED,
        is_demo=False,
    )
    demo_loaded.add(ds)
    demo_loaded.flush()
    asset = SpatialAsset(
        dataset=ds,
        version="osm-test-v1",
        kind=AssetKind.PMTILES,
        role=AssetRole.BASEMAP,
        storage_key="processed/basemap/test.pmtiles",
        media_type="application/vnd.pmtiles",
        size_bytes=len(payload),
        checksum_sha256="b" * 64,
        crs="EPSG:3857",
        bbox=from_shape(box(87.8, 20.4, 92.9, 26.8), srid=4326),
        min_zoom=0,
        max_zoom=12,
        is_demo=False,
    )
    demo_loaded.add(asset)
    demo_loaded.flush()
    for m in (
        AssuranceMilestone.ACQUIRED,
        AssuranceMilestone.METADATA_INSPECTED,
        AssuranceMilestone.LICENSE_REVIEWED,
        AssuranceMilestone.TECHNICALLY_VALIDATED,
        AssuranceMilestone.APPROVED_INTERNAL,
    ):
        governance.grant(demo_loaded, ds, m, actor="test", evidence="test")
    governance.publish(
        demo_loaded,
        get_layer(demo_loaded, "basemap"),
        asset,
        version="osm-test-v1",
        audience=PublicationAudience.INTERNAL,
        actor="test",
    )
    demo_loaded.commit()

    # Public audience must NOT serve internal-only ODbL basemap (GEO-09).
    assert client.head("/api/v1/spatial/basemap/osm-test-v1/tiles.pmtiles").status_code == 404

    monkeypatch.setenv("SPATIAL_AUDIENCE", "internal")
    with TestClient(create_app(Settings()), raise_server_exceptions=False) as internal_client:
        h = internal_client.head("/api/v1/spatial/basemap/osm-test-v1/tiles.pmtiles")
        assert h.status_code == 200
        assert h.headers["accept-ranges"] == "bytes"
        assert h.headers["content-length"] == str(len(payload))

        r = internal_client.get(
            "/api/v1/spatial/basemap/osm-test-v1/tiles.pmtiles",
            headers={"Range": "bytes=0-15"},
        )
        assert r.status_code == 206
        assert r.headers["content-range"] == f"bytes 0-15/{len(payload)}"
        assert r.content == payload[:16]
