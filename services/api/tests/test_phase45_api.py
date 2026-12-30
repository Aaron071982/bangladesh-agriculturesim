"""Phase 4 & 5 read-only API, scientific integrity, and SEC-06 least-privilege role tests."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import (
    AdminUnit,
    Crop,
    Dataset,
    HazardExposureRecord,
    MarketPrice,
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
    LicenseStatus,
    ObservationQualityFlag,
    PriceStage,
    PublicationAudience,
    SuitabilityClass,
)
from app.services import phase45

pytestmark = pytest.mark.integration


def _seed_phase45(session: Session) -> AdminUnit:
    district = session.scalars(
        select(AdminUnit).where(AdminUnit.level == AdminLevel.DISTRICT).order_by(AdminUnit.code)
    ).first()
    assert district is not None

    now = datetime.now(UTC)
    src = Source(slug="test-p45-src", name="Test Phase 4/5", publisher="Test Org", is_demo=False)
    session.add(src)
    session.flush()

    wfp_ds = Dataset(
        slug="wfp-food-prices-bgd",
        source=src,
        title="Test WFP Food Prices",
        data_nature=DataNature.OBSERVED,
        license_name="CC BY-IGO 3.0",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by="test",
        license_verified_at=now,
        ingestion_status=IngestionStatus.INGESTED,
        citation="WFP VAM via HDX (CC BY-IGO 3.0)",
        is_demo=False,
    )
    fao_ds = Dataset(
        slug="faostat-producer-prices-bgd",
        source=src,
        title="Test FAOSTAT Producer Prices",
        data_nature=DataNature.OBSERVED,
        license_name="CC BY-IGO 3.0",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by="test",
        license_verified_at=now,
        ingestion_status=IngestionStatus.INGESTED,
        citation="FAOSTAT Producer Prices (CC BY-IGO 3.0)",
        is_demo=False,
    )
    water_ds = Dataset(
        slug="fao56-nasa-water-balance-1996-2025",
        source=src,
        title="Test FAO-56 Water Balance",
        data_nature=DataNature.ESTIMATED,
        license_name="NASA Open Data",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by="test",
        license_verified_at=now,
        ingestion_status=IngestionStatus.INGESTED,
        citation="Derived from NASA POWER (1996-2025) via FAO-56.",
        is_demo=False,
    )
    flood_ds = Dataset(
        slug="fao-eve-flood-exposure-bgd",
        source=src,
        title="Test FAO EVE Flood",
        data_nature=DataNature.OBSERVED,
        license_name="CC BY 4.0",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by="test",
        license_verified_at=now,
        ingestion_status=IngestionStatus.INGESTED,
        citation="FAO EVE via HDX (CC BY 4.0)",
        is_demo=False,
    )
    soil_ds = Dataset(
        slug="isric-soilgrids-v2-bgd",
        source=src,
        title="Test SoilGrids 2.0",
        data_nature=DataNature.ESTIMATED,
        license_name="CC BY 4.0",
        license_status=LicenseStatus.VERIFIED,
        license_verified_by="test",
        license_verified_at=now,
        ingestion_status=IngestionStatus.INGESTED,
        citation="ISRIC SoilGrids 2.0 (CC BY 4.0)",
        is_demo=False,
    )
    crop = Crop(
        code="rice_boro",
        name_en="Boro rice",
        name_bn="বোরো ধান",
        season=CropSeason.BORO,
        is_pilot=True,
    )
    session.add_all([wfp_ds, fao_ds, water_ds, flood_ds, soil_ds, crop])
    session.flush()

    session.add_all(
        [
            MarketPrice(
                dataset_id=wfp_ds.id,
                admin_unit_id=None,
                commodity_code="rice_coarse",
                commodity_name="Rice (coarse)",
                price_stage=PriceStage.RETAIL,
                unit="BDT/kg",
                currency="BDT",
                period_start=date(2024, 1, 1),
                period_end=date(2024, 1, 31),
                period_label="2024-01",
                value=50.0,
                market_count=40,
                data_nature=DataNature.OBSERVED,
                quality_flag=ObservationQualityFlag.OK,
            ),
            MarketPrice(
                dataset_id=wfp_ds.id,
                admin_unit_id=None,
                commodity_code="rice_coarse",
                commodity_name="Rice (coarse)",
                price_stage=PriceStage.RETAIL,
                unit="BDT/kg",
                currency="BDT",
                period_start=date(2025, 1, 1),
                period_end=date(2025, 1, 31),
                period_label="2025-01",
                value=55.0,
                market_count=42,
                data_nature=DataNature.OBSERVED,
                quality_flag=ObservationQualityFlag.OK,
            ),
            MarketPrice(
                dataset_id=wfp_ds.id,
                admin_unit_id=district.id,
                commodity_code="rice_coarse",
                commodity_name="Rice (coarse)",
                price_stage=PriceStage.RETAIL,
                unit="BDT/kg",
                currency="BDT",
                period_start=date(2025, 1, 1),
                period_end=date(2025, 1, 31),
                period_label="2025-01",
                value=54.5,
                market_count=2,
                data_nature=DataNature.OBSERVED,
                quality_flag=ObservationQualityFlag.OK,
            ),
            MarketPrice(
                dataset_id=fao_ds.id,
                admin_unit_id=None,
                commodity_code="rice_paddy_producer",
                commodity_name="Rice (paddy, national producer)",
                price_stage=PriceStage.PRODUCER_NATIONAL,
                unit="BDT/t",
                currency="BDT",
                period_start=date(2023, 1, 1),
                period_end=date(2023, 12, 31),
                period_label="2023",
                value=30000.0,
                market_count=1,
                data_nature=DataNature.OBSERVED,
                quality_flag=ObservationQualityFlag.OK,
            ),
            WaterBalanceRecord(
                dataset_id=water_ds.id,
                admin_unit_id=district.id,
                crop_id=crop.id,
                record_kind="seasonal_irrigation",
                period_start=date(2023, 7, 1),
                period_end=date(2024, 6, 30),
                period_label="2023-24",
                et0_mm=620.0,
                etc_mm=685.0,
                precip_mm=210.0,
                effective_precip_mm=175.0,
                net_irrigation_mm=510.0,
                gross_irrigation_mm=850.0,
                irrigation_volume_mcm=425.0,
                irrigation_efficiency=0.60,
                spi_3=-0.45,
                spei_3=-0.62,
                heat_stress_months=2,
                max_temp_c=37.4,
                data_nature=DataNature.ESTIMATED,
            ),
            WaterBalanceRecord(
                dataset_id=water_ds.id,
                admin_unit_id=district.id,
                crop_id=None,
                record_kind="monthly_drought",
                period_start=date(2025, 4, 1),
                period_end=date(2025, 4, 30),
                period_label="2025-04",
                et0_mm=152.0,
                precip_mm=45.0,
                effective_precip_mm=41.8,
                spi_3=-1.25,
                spei_3=-1.40,
                heat_stress_months=1,
                max_temp_c=38.1,
                data_nature=DataNature.ESTIMATED,
            ),
            HazardExposureRecord(
                dataset_id=flood_ds.id,
                admin_unit_id=district.id,
                hazard_type=HazardType.FLOOD_EXPOSURE,
                period_start=date(2025, 9, 1),
                period_end=date(2025, 9, 10),
                period_label="2025-09-D1",
                exposed_area_ha=12500.0,
                exposed_cropland_ha=4800.0,
                exposed_share_pct=6.4,
                severity_index=2.1,
                unit="ha",
                data_nature=DataNature.OBSERVED,
                source_notes="Satellite flood extent exposure; not hydraulic depth.",
            ),
            SoilProfile(
                dataset_id=soil_ds.id,
                admin_unit_id=district.id,
                depth_interval="0-30cm",
                ph_h2o=6.4,
                soc_g_kg=14.2,
                clay_pct=28.5,
                sand_pct=22.0,
                silt_pct=49.5,
                bulk_density_kg_dm3=1.35,
                salinity_ec_ds_m=None,
                salinity_status="blocked_srdi_agreement",
                suitability_boro=SuitabilityClass.HIGH,
                suitability_aman=SuitabilityClass.HIGH,
                suitability_aus=SuitabilityClass.HIGH,
                suitability_notes="SRDI coastal salinity excluded pending agreement.",
                data_nature=DataNature.ESTIMATED,
            ),
        ]
    )
    session.commit()
    return district


def test_phase4_economics_endpoints_preserve_price_stage_and_gaps(
    client: TestClient, demo_loaded: Session
) -> None:
    district = _seed_phase45(demo_loaded)

    s = client.get("/api/v1/economics/summary")
    assert s.status_code == 200
    body = s.json()["data"]
    assert body["wfp_districts_reporting"] == 1
    assert any("Patuakhali" in m for m in body["wfp_missing_districts"])
    rice = next(c for c in body["commodities"] if c["commodity_code"] == "rice_coarse")
    assert rice["price_stage"] == "retail"
    assert rice["yoy_change_pct"] == 10.0

    p = client.get(
        f"/api/v1/economics/prices?commodity_code=rice_coarse&admin_code={district.code}"
    )
    assert p.status_code == 200
    assert p.json()["meta"]["total"] == 1
    assert p.json()["data"][0]["price_stage"] == "retail"
    assert p.json()["data"][0]["unit"] == "BDT/kg"

    f = client.get("/api/v1/economics/forecasts")
    assert f.status_code == 200
    assert f.json()["data"]["price_stage"] == "retail"


def test_phase5_water_hazards_and_soil_endpoints_keep_salinity_null(
    client: TestClient, demo_loaded: Session
) -> None:
    district = _seed_phase45(demo_loaded)

    ws = client.get("/api/v1/water/summary")
    assert ws.status_code == 200
    assert ws.json()["data"]["national_boro_gross_irrigation_mcm"] == 425.0
    assert ws.json()["data"]["irrigation_efficiency"] == 0.6

    wb = client.get(f"/api/v1/water/balance?admin_code={district.code}&crop_code=rice_boro")
    assert wb.status_code == 200
    assert wb.json()["data"][0]["gross_irrigation_mm"] == 850.0
    assert wb.json()["data"][0]["data_nature"] == "estimated"

    dr = client.get(f"/api/v1/water/drought?admin_code={district.code}")
    assert dr.status_code == 200
    assert dr.json()["data"][0]["spi_3"] == -1.25

    hz = client.get(f"/api/v1/environment/hazards?admin_code={district.code}")
    assert hz.status_code == 200
    assert hz.json()["data"][0]["exposed_cropland_ha"] == 4800.0
    assert hz.json()["data"][0]["hazard_type"] == "flood_exposure"

    sl = client.get(f"/api/v1/environment/soil?admin_code={district.code}")
    assert sl.status_code == 200
    row = sl.json()["data"][0]
    assert row["salinity_ec_ds_m"] is None
    assert row["salinity_status"] == "blocked_srdi_agreement"
    assert row["suitability_boro"] == "high"


def test_phase45_services_succeed_under_read_only_bdtwin_api_role(demo_loaded: Session) -> None:
    district = _seed_phase45(demo_loaded)
    demo_loaded.execute(text("SET LOCAL ROLE bdtwin_api"))
    assert (
        phase45.economics_summary(demo_loaded, PublicationAudience.PUBLIC).wfp_districts_reporting
        == 1
    )
    items, total = phase45.list_market_prices(
        demo_loaded, PublicationAudience.PUBLIC, admin_code=district.code
    )
    assert total == 1 and len(items) == 1
    assert (
        phase45.water_summary(demo_loaded, PublicationAudience.PUBLIC).districts_with_soil_profiles
        == 1
    )
    soil, stotal = phase45.list_soil_profiles(
        demo_loaded, PublicationAudience.PUBLIC, admin_code=district.code
    )
    assert stotal == 1 and soil[0].salinity_ec_ds_m is None
