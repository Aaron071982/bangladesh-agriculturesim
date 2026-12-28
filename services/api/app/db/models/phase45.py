"""Phase 4 & 5 tables: market prices, FAO-56 water/drought, flood hazards, and soil profiles.

Scientific-integrity rules enforced at schema level:
- Unknown values (e.g. Patuakhali WFP prices, SRDI coastal soil salinity ECe) stay NULL.
- Every market price carries an explicit `price_stage` (retail/wholesale/producer/farm_gate)
  so retail/wholesale prices are never conflated with farm-gate prices.
- Every water balance, hazard, and soil record links to its provenance `Dataset` and declares
  explicit `data_nature`.
"""

from datetime import date

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.db.models.catalog import Dataset, str_enum
from app.db.models.geography import AdminUnit
from app.db.models.intelligence import Crop
from app.domain import (
    DataNature,
    HazardType,
    ObservationQualityFlag,
    PriceStage,
    SuitabilityClass,
)


class MarketPrice(TimestampMixin, Base):
    """Observed commodity market or producer price series (WFP market, FAOSTAT producer)."""

    __tablename__ = "market_prices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    admin_unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("admin_units.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
        comment="NULL for national (ADM0) FAOSTAT producer prices",
    )
    commodity_code: Mapped[str] = mapped_column(String(64), nullable=False)
    commodity_name: Mapped[str] = mapped_column(String(200), nullable=False)
    price_stage: Mapped[PriceStage] = mapped_column(
        str_enum(PriceStage, "price_stage"), nullable=False
    )
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="BDT")
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    period_label: Mapped[str] = mapped_column(String(32), nullable=False)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    market_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    data_nature: Mapped[DataNature] = mapped_column(
        str_enum(DataNature, "data_nature"), nullable=False
    )
    quality_flag: Mapped[ObservationQualityFlag] = mapped_column(
        str_enum(ObservationQualityFlag, "observation_quality_flag"),
        nullable=False,
        default=ObservationQualityFlag.OK,
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    dataset: Mapped[Dataset] = relationship()
    admin_unit: Mapped[AdminUnit | None] = relationship()

    __table_args__ = (
        CheckConstraint("period_end >= period_start", name="period_order"),
        CheckConstraint("length(trim(unit)) > 0", name="unit_not_blank"),
        UniqueConstraint(
            "dataset_id",
            "admin_unit_id",
            "commodity_code",
            "price_stage",
            "period_label",
            name="uq_market_prices_key",
            postgresql_nulls_not_distinct=True,
        ),
        Index(
            "ix_market_prices_commodity_stage_period",
            "commodity_code",
            "price_stage",
            "period_start",
        ),
    )


class WaterBalanceRecord(TimestampMixin, Base):
    """FAO-56 Penman-Monteith ET0, crop water requirement ETc, irrigation demand, and SPI/SPEI."""

    __tablename__ = "water_balance_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    admin_unit_id: Mapped[int] = mapped_column(
        ForeignKey("admin_units.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    crop_id: Mapped[int | None] = mapped_column(
        ForeignKey("crops.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    record_kind: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        comment="'seasonal_irrigation' (WATER-01..03) or 'monthly_drought' (ENV-03/04)",
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    period_label: Mapped[str] = mapped_column(String(32), nullable=False)
    et0_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    etc_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    precip_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    effective_precip_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_irrigation_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    gross_irrigation_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    irrigation_volume_mcm: Mapped[float | None] = mapped_column(
        Float, nullable=True, comment="Million cubic metres (gross irrigation * harvested area)"
    )
    irrigation_efficiency: Mapped[float | None] = mapped_column(Float, nullable=True)
    spi_3: Mapped[float | None] = mapped_column(Float, nullable=True)
    spei_3: Mapped[float | None] = mapped_column(Float, nullable=True)
    heat_stress_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_nature: Mapped[DataNature] = mapped_column(
        str_enum(DataNature, "data_nature"), nullable=False
    )
    method_note: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    dataset: Mapped[Dataset] = relationship()
    admin_unit: Mapped[AdminUnit] = relationship()
    crop: Mapped[Crop | None] = relationship()

    __table_args__ = (
        CheckConstraint("period_end >= period_start", name="period_order"),
        UniqueConstraint(
            "dataset_id",
            "admin_unit_id",
            "crop_id",
            "record_kind",
            "period_label",
            name="uq_water_balance_key",
            postgresql_nulls_not_distinct=True,
        ),
        Index(
            "ix_water_balance_unit_kind_period",
            "admin_unit_id",
            "record_kind",
            "period_start",
        ),
    )


class HazardExposureRecord(TimestampMixin, Base):
    """Satellite-observed flood exposure or climate hazard indicator at ADM2 district level."""

    __tablename__ = "hazard_exposure_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    admin_unit_id: Mapped[int] = mapped_column(
        ForeignKey("admin_units.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    hazard_type: Mapped[HazardType] = mapped_column(
        str_enum(HazardType, "hazard_type"), nullable=False
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    period_label: Mapped[str] = mapped_column(String(32), nullable=False)
    exposed_area_ha: Mapped[float | None] = mapped_column(Float, nullable=True)
    exposed_cropland_ha: Mapped[float | None] = mapped_column(Float, nullable=True)
    exposed_share_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    severity_index: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    data_nature: Mapped[DataNature] = mapped_column(
        str_enum(DataNature, "data_nature"), nullable=False
    )
    source_notes: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    dataset: Mapped[Dataset] = relationship()
    admin_unit: Mapped[AdminUnit] = relationship()

    __table_args__ = (
        CheckConstraint("period_end >= period_start", name="period_order"),
        CheckConstraint("length(trim(unit)) > 0", name="unit_not_blank"),
        UniqueConstraint(
            "dataset_id",
            "admin_unit_id",
            "hazard_type",
            "period_label",
            name="uq_hazard_exposure_key",
        ),
        Index("ix_hazard_exposure_unit_type", "admin_unit_id", "hazard_type"),
    )


class SoilProfile(TimestampMixin, Base):
    """District topsoil physical/chemical properties and rice suitability (LAND-02/04).

    Coastal soil salinity (`salinity_ec_ds_m`) stays NULL until custodian SRDI data is acquired.
    """

    __tablename__ = "soil_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    admin_unit_id: Mapped[int] = mapped_column(
        ForeignKey("admin_units.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    depth_interval: Mapped[str] = mapped_column(String(32), nullable=False, default="0-30cm")
    ph_h2o: Mapped[float | None] = mapped_column(Float, nullable=True)
    soc_g_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    clay_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    sand_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    silt_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    bulk_density_kg_dm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    salinity_ec_ds_m: Mapped[float | None] = mapped_column(
        Float, nullable=True, comment="Always NULL until SRDI coastal salinity agreement exists"
    )
    salinity_status: Mapped[str] = mapped_column(
        String(64), nullable=False, default="blocked_srdi_agreement"
    )
    suitability_boro: Mapped[SuitabilityClass] = mapped_column(
        str_enum(SuitabilityClass, "suitability_class"), nullable=False
    )
    suitability_aman: Mapped[SuitabilityClass] = mapped_column(
        str_enum(SuitabilityClass, "suitability_class"), nullable=False
    )
    suitability_aus: Mapped[SuitabilityClass] = mapped_column(
        str_enum(SuitabilityClass, "suitability_class"), nullable=False
    )
    suitability_notes: Mapped[str | None] = mapped_column(Text)
    data_nature: Mapped[DataNature] = mapped_column(
        str_enum(DataNature, "data_nature"), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    dataset: Mapped[Dataset] = relationship()
    admin_unit: Mapped[AdminUnit] = relationship()

    __table_args__ = (
        UniqueConstraint(
            "dataset_id",
            "admin_unit_id",
            "depth_interval",
            name="uq_soil_profiles_key",
        ),
    )
