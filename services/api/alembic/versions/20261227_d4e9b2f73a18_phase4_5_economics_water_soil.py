"""Phase 4 & 5 schema: market_prices, water_balance_records, hazard_exposure_records, soil_profiles.

Revision ID: d4e9b2f73a18
Revises: c7f2a8e41d09
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d4e9b2f73a18"
down_revision: str | Sequence[str] | None = "c7f2a8e41d09"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DATA_NATURE = sa.Enum(
    "observed",
    "estimated",
    "forecast",
    "scenario",
    "reference",
    name="data_nature",
    native_enum=False,
    length=32,
)
_QUALITY_FLAG = sa.Enum(
    "ok",
    "verified_correction",
    "flagged_review",
    "missing",
    name="observation_quality_flag",
    native_enum=False,
    length=32,
)
_PRICE_STAGE = sa.Enum(
    "farm_gate",
    "producer_national",
    "wholesale",
    "retail",
    name="price_stage",
    native_enum=False,
    length=32,
)
_HAZARD_TYPE = sa.Enum(
    "flood_exposure",
    "drought",
    "heat_stress",
    "salinity",
    name="hazard_type",
    native_enum=False,
    length=32,
)
_SUITABILITY_CLASS = sa.Enum(
    "high",
    "moderate",
    "marginal",
    "unsuitable",
    "incomplete_data",
    name="suitability_class",
    native_enum=False,
    length=32,
)


def upgrade() -> None:
    op.create_table(
        "market_prices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "dataset_id",
            sa.Integer(),
            sa.ForeignKey("datasets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "admin_unit_id",
            sa.Integer(),
            sa.ForeignKey("admin_units.id", ondelete="RESTRICT"),
            nullable=True,
            comment="NULL for national (ADM0) FAOSTAT producer prices",
        ),
        sa.Column("commodity_code", sa.String(length=64), nullable=False),
        sa.Column("commodity_name", sa.String(length=200), nullable=False),
        sa.Column("price_stage", _PRICE_STAGE, nullable=False),
        sa.Column("unit", sa.String(length=64), nullable=False),
        sa.Column("currency", sa.String(length=16), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("period_label", sa.String(length=32), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("market_count", sa.Integer(), nullable=False),
        sa.Column("data_nature", _DATA_NATURE, nullable=False),
        sa.Column("quality_flag", _QUALITY_FLAG, nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("period_end >= period_start", name="ck_market_prices_period_order"),
        sa.CheckConstraint("length(trim(unit)) > 0", name="ck_market_prices_unit_not_blank"),
        sa.UniqueConstraint(
            "dataset_id",
            "admin_unit_id",
            "commodity_code",
            "price_stage",
            "period_label",
            name="uq_market_prices_key",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index("ix_market_prices_dataset_id", "market_prices", ["dataset_id"])
    op.create_index("ix_market_prices_admin_unit_id", "market_prices", ["admin_unit_id"])
    op.create_index(
        "ix_market_prices_commodity_stage_period",
        "market_prices",
        ["commodity_code", "price_stage", "period_start"],
    )

    op.create_table(
        "water_balance_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "dataset_id",
            sa.Integer(),
            sa.ForeignKey("datasets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "admin_unit_id",
            sa.Integer(),
            sa.ForeignKey("admin_units.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "crop_id",
            sa.Integer(),
            sa.ForeignKey("crops.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "record_kind",
            sa.String(length=32),
            nullable=False,
            comment="'seasonal_irrigation' (WATER-01..03) or 'monthly_drought' (ENV-03/04)",
        ),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("period_label", sa.String(length=32), nullable=False),
        sa.Column("et0_mm", sa.Float(), nullable=True),
        sa.Column("etc_mm", sa.Float(), nullable=True),
        sa.Column("precip_mm", sa.Float(), nullable=True),
        sa.Column("effective_precip_mm", sa.Float(), nullable=True),
        sa.Column("net_irrigation_mm", sa.Float(), nullable=True),
        sa.Column("gross_irrigation_mm", sa.Float(), nullable=True),
        sa.Column(
            "irrigation_volume_mcm",
            sa.Float(),
            nullable=True,
            comment="Million cubic metres (gross irrigation * harvested area)",
        ),
        sa.Column("irrigation_efficiency", sa.Float(), nullable=True),
        sa.Column("spi_3", sa.Float(), nullable=True),
        sa.Column("spei_3", sa.Float(), nullable=True),
        sa.Column("heat_stress_months", sa.Integer(), nullable=True),
        sa.Column("max_temp_c", sa.Float(), nullable=True),
        sa.Column("data_nature", _DATA_NATURE, nullable=False),
        sa.Column("method_note", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "period_end >= period_start", name="ck_water_balance_records_period_order"
        ),
        sa.UniqueConstraint(
            "dataset_id",
            "admin_unit_id",
            "crop_id",
            "record_kind",
            "period_label",
            name="uq_water_balance_key",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index("ix_water_balance_records_dataset_id", "water_balance_records", ["dataset_id"])
    op.create_index(
        "ix_water_balance_records_admin_unit_id", "water_balance_records", ["admin_unit_id"]
    )
    op.create_index("ix_water_balance_records_crop_id", "water_balance_records", ["crop_id"])
    op.create_index(
        "ix_water_balance_unit_kind_period",
        "water_balance_records",
        ["admin_unit_id", "record_kind", "period_start"],
    )

    op.create_table(
        "hazard_exposure_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "dataset_id",
            sa.Integer(),
            sa.ForeignKey("datasets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "admin_unit_id",
            sa.Integer(),
            sa.ForeignKey("admin_units.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("hazard_type", _HAZARD_TYPE, nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("period_label", sa.String(length=32), nullable=False),
        sa.Column("exposed_area_ha", sa.Float(), nullable=True),
        sa.Column("exposed_cropland_ha", sa.Float(), nullable=True),
        sa.Column("exposed_share_pct", sa.Float(), nullable=True),
        sa.Column("severity_index", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(length=64), nullable=False),
        sa.Column("data_nature", _DATA_NATURE, nullable=False),
        sa.Column("source_notes", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "period_end >= period_start", name="ck_hazard_exposure_records_period_order"
        ),
        sa.CheckConstraint(
            "length(trim(unit)) > 0", name="ck_hazard_exposure_records_unit_not_blank"
        ),
        sa.UniqueConstraint(
            "dataset_id",
            "admin_unit_id",
            "hazard_type",
            "period_label",
            name="uq_hazard_exposure_key",
        ),
    )
    op.create_index(
        "ix_hazard_exposure_records_dataset_id", "hazard_exposure_records", ["dataset_id"]
    )
    op.create_index(
        "ix_hazard_exposure_records_admin_unit_id", "hazard_exposure_records", ["admin_unit_id"]
    )
    op.create_index(
        "ix_hazard_exposure_unit_type",
        "hazard_exposure_records",
        ["admin_unit_id", "hazard_type"],
    )

    op.create_table(
        "soil_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "dataset_id",
            sa.Integer(),
            sa.ForeignKey("datasets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "admin_unit_id",
            sa.Integer(),
            sa.ForeignKey("admin_units.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("depth_interval", sa.String(length=32), nullable=False),
        sa.Column("ph_h2o", sa.Float(), nullable=True),
        sa.Column("soc_g_kg", sa.Float(), nullable=True),
        sa.Column("clay_pct", sa.Float(), nullable=True),
        sa.Column("sand_pct", sa.Float(), nullable=True),
        sa.Column("silt_pct", sa.Float(), nullable=True),
        sa.Column("bulk_density_kg_dm3", sa.Float(), nullable=True),
        sa.Column(
            "salinity_ec_ds_m",
            sa.Float(),
            nullable=True,
            comment="Always NULL until SRDI coastal salinity agreement exists",
        ),
        sa.Column("salinity_status", sa.String(length=64), nullable=False),
        sa.Column("suitability_boro", _SUITABILITY_CLASS, nullable=False),
        sa.Column("suitability_aman", _SUITABILITY_CLASS, nullable=False),
        sa.Column("suitability_aus", _SUITABILITY_CLASS, nullable=False),
        sa.Column("suitability_notes", sa.Text(), nullable=True),
        sa.Column("data_nature", _DATA_NATURE, nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "dataset_id",
            "admin_unit_id",
            "depth_interval",
            name="uq_soil_profiles_key",
        ),
    )
    op.create_index("ix_soil_profiles_dataset_id", "soil_profiles", ["dataset_id"])
    op.create_index("ix_soil_profiles_admin_unit_id", "soil_profiles", ["admin_unit_id"])


def downgrade() -> None:
    op.drop_table("soil_profiles")
    op.drop_table("hazard_exposure_records")
    op.drop_table("water_balance_records")
    op.drop_table("market_prices")
