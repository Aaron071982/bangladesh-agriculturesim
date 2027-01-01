"""Demo rows under the pinned dataset slugs that the metric registry reads."""

import hashlib
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AdminUnit,
    AdminUnitMetric,
    BoundaryVersion,
    Crop,
    Dataset,
    DatasetVariable,
    FoodBalanceRecord,
    HazardExposureRecord,
    IngestionRun,
    LayerPublication,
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
    IngestionRunStatus,
    PriceStage,
    PublicationAudience,
    PublicationStatus,
    SuitabilityClass,
    VariableValueType,
)
from app.services import metric_registry as reg
from app.services.simulation_inputs import FOOD_SLUG


class MetricData:
    """Adds only the rows a test asks for, so gaps stay gaps."""

    def __init__(self, db: Session) -> None:
        self.db = db
        source = Source(slug="metric-src", name="Metric test", publisher="Test", is_demo=True)
        db.add(source)
        self.datasets = {
            slug: Dataset(
                slug=slug,
                title=slug,
                source=source,
                data_nature=DataNature.OBSERVED,
                citation=f"Citation for {slug}",
                checksum_sha256=hashlib.sha256(slug.encode()).hexdigest(),
                is_demo=True,
            )
            for slug in (
                reg.CROP_SLUG,
                reg.WATER_SLUG,
                reg.FLOOD_SLUG,
                reg.PRICE_SLUG,
                reg.WORLDCOVER_SLUG,
                reg.HYDRORIVERS_SLUG,
                reg.CLIMATE_SLUG,
                reg.SOIL_SLUG,
                FOOD_SLUG,
            )
        }
        db.add_all(self.datasets.values())
        self.crop = Crop(code="rice_boro", name_en="Boro rice", season=CropSeason.BORO)
        db.add(self.crop)
        db.flush()
        self.variables = {
            code: DatasetVariable(
                dataset_id=self.datasets[reg.CROP_SLUG].id,
                code=code,
                name=code,
                unit=unit,
                value_type=VariableValueType.NUMERIC,
            )
            for code, unit in (("yield_t_ha", "t/ha"), ("production_mt", "t"), ("area_ha", "ha"))
        }
        self.climate_variables = {
            code: DatasetVariable(
                dataset_id=self.datasets[reg.CLIMATE_SLUG].id,
                code=code,
                name=code,
                unit=unit,
                value_type=VariableValueType.NUMERIC,
            )
            for code, unit in (("precip_mm", "mm"), ("temp_mean_c", "Cel"), ("temp_max_c", "Cel"))
        }
        db.add_all([*self.variables.values(), *self.climate_variables.values()])
        db.commit()

    def unit(self, code: str) -> AdminUnit:
        return self.db.scalars(select(AdminUnit).where(AdminUnit.code == code)).one()

    def crop_value(
        self, code: str, year: int, value: float | None, variable: str = "yield_t_ha"
    ) -> None:
        self.db.add(
            Observation(
                dataset_id=self.datasets[reg.CROP_SLUG].id,
                variable_id=self.variables[variable].id,
                admin_unit_id=self.unit(code).id,
                crop_id=self.crop.id,
                period_start=date(year, 7, 1),
                period_end=date(year + 1, 6, 30),
                period_label=f"{year}-{str(year + 1)[-2:]}",
                value=value,
                data_nature=DataNature.OBSERVED,
                is_demo=True,
            )
        )
        self.db.commit()

    def month(
        self,
        code: str,
        year: int,
        month: int,
        *,
        spei: float | None = 0.0,
        temp: float | None = 30.0,
        flag: int | None = 0,
    ) -> None:
        self.db.add(
            WaterBalanceRecord(
                dataset_id=self.datasets[reg.WATER_SLUG].id,
                admin_unit_id=self.unit(code).id,
                record_kind="monthly_drought",
                period_start=date(year, month, 1),
                period_end=date(year, month, 28),
                period_label=f"{year}-{month:02d}",
                spei_3=spei,
                max_temp_c=temp,
                heat_stress_months=flag,
                data_nature=DataNature.ESTIMATED,
                is_demo=True,
            )
        )
        self.db.commit()

    def climate(self, code: str, year: int, month: int, variable: str, value: float | None) -> None:
        self.db.add(
            Observation(
                dataset_id=self.datasets[reg.CLIMATE_SLUG].id,
                variable_id=self.climate_variables[variable].id,
                admin_unit_id=self.unit(code).id,
                period_start=date(year, month, 1),
                period_end=date(year, month, 28),
                period_label=f"{year}-{month:02d}",
                value=value,
                data_nature=DataNature.ESTIMATED,
                is_demo=True,
            )
        )
        self.db.commit()

    def soil(self, code: str) -> None:
        self.db.add(
            SoilProfile(
                dataset_id=self.datasets[reg.SOIL_SLUG].id,
                admin_unit_id=self.unit(code).id,
                depth_interval="0-30cm",
                ph_h2o=6.1,
                soc_g_kg=None,
                salinity_status="blocked_srdi_agreement",
                suitability_boro=SuitabilityClass.HIGH,
                suitability_aman=SuitabilityClass.HIGH,
                suitability_aus=SuitabilityClass.MODERATE,
                data_nature=DataNature.ESTIMATED,
                is_demo=True,
            )
        )
        self.db.commit()

    def season(
        self,
        code: str,
        year: int,
        *,
        etc: float | None = 650.0,
        precip: float | None = 200.0,
        peff: float | None = 160.0,
        efficiency: float | None = 0.6,
    ) -> None:
        self.db.add(
            WaterBalanceRecord(
                dataset_id=self.datasets[reg.WATER_SLUG].id,
                admin_unit_id=self.unit(code).id,
                crop_id=self.crop.id,
                record_kind="seasonal_irrigation",
                period_start=date(year, 7, 1),
                period_end=date(year + 1, 6, 30),
                period_label=f"{year}-{str(year + 1)[-2:]}",
                etc_mm=etc,
                precip_mm=precip,
                effective_precip_mm=peff,
                irrigation_efficiency=efficiency,
                data_nature=DataNature.ESTIMATED,
                is_demo=True,
            )
        )
        self.db.commit()

    def food(self, year: int, *, import_kt: float | None = 563.0) -> None:
        self.db.add(
            FoodBalanceRecord(
                dataset_id=self.datasets[FOOD_SLUG].id,
                item_code="rice_products",
                item_name="Rice and products (paddy eq.)",
                year=year,
                production_kt=60601.0,
                import_kt=import_kt,
                export_kt=15.0,
                domestic_supply_kt=60675.0,
                import_dependency_pct=0.92,
                self_sufficiency_pct=99.1,
                data_nature=DataNature.OBSERVED,
                is_demo=True,
            )
        )
        self.db.commit()

    def flood(self, code: str, start: date, cropland_ha: float | None) -> None:
        self.db.add(
            HazardExposureRecord(
                dataset_id=self.datasets[reg.FLOOD_SLUG].id,
                admin_unit_id=self.unit(code).id,
                hazard_type=HazardType.FLOOD_EXPOSURE,
                period_start=start,
                period_end=start,
                period_label=f"{start:%Y-%m}-D{(start.day - 1) // 10 + 1}",
                exposed_cropland_ha=cropland_ha,
                unit="ha",
                data_nature=DataNature.OBSERVED,
                is_demo=True,
            )
        )
        self.db.commit()

    def price(self, code: str, year: int, month: int, value: float | None) -> None:
        self.db.add(
            MarketPrice(
                dataset_id=self.datasets[reg.PRICE_SLUG].id,
                admin_unit_id=self.unit(code).id,
                commodity_code="rice_coarse",
                commodity_name="Rice (coarse)",
                price_stage=PriceStage.RETAIL,
                unit="BDT/kg",
                period_start=date(year, month, 1),
                period_end=date(year, month, 28),
                period_label=f"{year}-{month:02d}",
                value=value,
                data_nature=DataNature.OBSERVED,
                is_demo=True,
            )
        )
        self.db.commit()

    def run(self, slug: str) -> IngestionRun:
        run = IngestionRun(
            dataset_id=self.datasets[slug].id,
            status=IngestionRunStatus.SUCCEEDED,
            started_at=datetime.now(UTC),
        )
        self.db.add(run)
        self.db.commit()
        return run

    def landscape(
        self,
        code: str,
        metric: str,
        value: float | None,
        *,
        reason: str | None = None,
        slug: str = "esa-worldcover-2021-v200",
        unit: str = "%",
        period: str = "2021",
        run: IngestionRun | None = None,
        text: str | None = None,
    ) -> None:
        self.db.add(
            AdminUnitMetric(
                admin_unit_id=self.unit(code).id,
                metric_code=metric,
                value=value,
                value_text=text,
                unit=unit,
                period_label=period,
                data_nature=DataNature.ESTIMATED,
                dataset_id=self.datasets[slug].id,
                ingestion_run_id=(run or self.run(slug)).id,
                null_reason=reason,
                is_demo=True,
            )
        )
        self.db.commit()


def codes_at(db: Session, level: AdminLevel) -> set[str]:
    return set(db.scalars(select(AdminUnit.code).where(AdminUnit.level == level)))


def add_version(
    db: Session,
    code: str = "demo-grid-v0",
    *,
    audience: PublicationAudience = PublicationAudience.PUBLIC,
    status: PublicationStatus = PublicationStatus.SUPERSEDED,
) -> str:
    """Another demo boundary version with one division (OLD) and one district (OLD-1)."""
    first = db.scalars(select(BoundaryVersion).order_by(BoundaryVersion.id)).first()
    pub = db.scalars(select(LayerPublication).order_by(LayerPublication.id)).first()
    assert first is not None
    assert pub is not None
    other = BoundaryVersion(code=code, name=code, dataset_id=first.dataset_id, is_demo=True)
    db.add(other)
    db.flush()
    div = AdminUnit(
        boundary_version_id=other.id,
        level=AdminLevel.DIVISION,
        code="OLD",
        name_en="Old",
        is_demo=True,
    )
    db.add(div)
    db.flush()
    db.add(
        AdminUnit(
            boundary_version_id=other.id,
            level=AdminLevel.DISTRICT,
            code="OLD-1",
            name_en="Old 1",
            parent_id=div.id,
            is_demo=True,
        )
    )
    now = datetime.now(UTC)
    db.add(
        LayerPublication(
            layer_id=pub.layer_id,
            version=code,
            boundary_version_id=other.id,
            status=status,
            audience=audience,
            published_by="test",
            published_at=now,
            ended_by="test",
            ended_at=now,
        )
    )
    db.commit()
    return code


def seed_baseline(db: Session) -> MetricData:
    """Every input a Boro scenario needs, for all four demo districts.

    District n (from 1) has n x 1,000 ha and a yield of 4 + n/10 t/ha. Its two water seasons
    differ widely, so that a wrong average shows.
    """
    data = MetricData(db)
    for n, code in enumerate(sorted(codes_at(db, AdminLevel.DISTRICT)), start=1):
        for year, factor in ((2022, 0.5), (2023, 1.0)):
            data.crop_value(code, year, n * 1000.0 * factor, "area_ha")
            data.crop_value(code, year, n * 1000.0 * factor * (4 + n / 10), "production_mt")
        data.season(code, 2022, etc=500.0 + n, precip=100.0, peff=90.0)
        data.season(code, 2023, etc=900.0 + n, precip=400.0, peff=300.0)
    data.food(2022)
    data.food(2023)
    return data
