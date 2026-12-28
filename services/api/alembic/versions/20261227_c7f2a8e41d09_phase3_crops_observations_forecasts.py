"""Phase 3 schema: crops, observations, model_versions, and forecasts.

Revision ID: c7f2a8e41d09
Revises: b4e7c9a12f01
Create Date: 2026-12-27 18:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c7f2a8e41d09"
down_revision: str | None = "b4e7c9a12f01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "crops",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name_en", sa.String(length=200), nullable=False),
        sa.Column("name_bn", sa.String(length=200), nullable=True),
        sa.Column(
            "season",
            sa.Enum(
                "boro",
                "aman",
                "aus",
                "rabi",
                "kharif_1",
                "kharif_2",
                "annual",
                name="crop_season",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("growing_window", sa.String(length=120), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_pilot", sa.Boolean(), nullable=False),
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
        sa.CheckConstraint("length(trim(code)) > 0", name=op.f("ck_crops_code_not_blank")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_crops")),
        sa.UniqueConstraint("code", name=op.f("uq_crops_code")),
    )

    op.create_table(
        "observations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("variable_id", sa.Integer(), nullable=False),
        sa.Column("admin_unit_id", sa.Integer(), nullable=False),
        sa.Column("crop_id", sa.Integer(), nullable=True),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column(
            "period_label",
            sa.String(length=32),
            nullable=False,
            comment="e.g. '2023-24' for crop-year or '2024-03' for month",
        ),
        sa.Column(
            "value",
            sa.Float(),
            nullable=True,
            comment="NULL when unknown or missing; never zero-filled",
        ),
        sa.Column(
            "data_nature",
            sa.Enum(
                "observed",
                "estimated",
                "forecast",
                "scenario",
                "reference",
                name="data_nature",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "quality_flag",
            sa.Enum(
                "ok",
                "verified_correction",
                "flagged_review",
                "missing",
                name="observation_quality_flag",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("quality_notes", sa.Text(), nullable=True),
        sa.Column("source_page", sa.String(length=64), nullable=True),
        sa.Column("source_url", sa.String(length=1000), nullable=True),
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
        sa.CheckConstraint("period_end >= period_start", name=op.f("ck_observations_period_order")),
        sa.CheckConstraint(
            "length(trim(period_label)) > 0", name=op.f("ck_observations_period_label_not_blank")
        ),
        sa.ForeignKeyConstraint(
            ["admin_unit_id"],
            ["admin_units.id"],
            name=op.f("fk_observations_admin_unit_id_admin_units"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["crop_id"],
            ["crops.id"],
            name=op.f("fk_observations_crop_id_crops"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_observations_dataset_id_datasets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["variable_id"],
            ["dataset_variables.id"],
            name=op.f("fk_observations_variable_id_dataset_variables"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_observations")),
        sa.UniqueConstraint(
            "dataset_id",
            "variable_id",
            "admin_unit_id",
            "crop_id",
            "period_label",
            name="uq_observations_key",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(op.f("ix_observations_admin_unit_id"), "observations", ["admin_unit_id"])
    op.create_index(op.f("ix_observations_crop_id"), "observations", ["crop_id"])
    op.create_index(
        "ix_observations_crop_period", "observations", ["crop_id", "period_label"]
    )
    op.create_index(op.f("ix_observations_dataset_id"), "observations", ["dataset_id"])
    op.create_index(
        "ix_observations_unit_var_period",
        "observations",
        ["admin_unit_id", "variable_id", "period_start"],
    )
    op.create_index(op.f("ix_observations_variable_id"), "observations", ["variable_id"])

    op.create_table(
        "model_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=150), nullable=False),
        sa.Column("name", sa.String(length=300), nullable=False),
        sa.Column("algorithm", sa.String(length=150), nullable=False),
        sa.Column("target_variable", sa.String(length=100), nullable=False),
        sa.Column("target_unit", sa.String(length=64), nullable=False),
        sa.Column("crop_id", sa.Integer(), nullable=False),
        sa.Column("training_start", sa.Date(), nullable=False),
        sa.Column("training_end", sa.Date(), nullable=False),
        sa.Column("split_strategy", sa.String(length=64), nullable=False),
        sa.Column(
            "horizon_type",
            sa.Enum(
                "near_term_2026_2028",
                "medium_term_2029_2031",
                "scenario_2032_2035",
                name="forecast_horizon_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("is_baseline", sa.Boolean(), nullable=False),
        sa.Column("beats_baselines", sa.Boolean(), nullable=False),
        sa.Column("artifact_uri", sa.String(length=1000), nullable=True),
        sa.Column("model_card", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("backtest_metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("dataset_checksums", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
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
        sa.CheckConstraint("length(trim(slug)) > 0", name=op.f("ck_model_versions_slug_not_blank")),
        sa.CheckConstraint(
            "length(trim(target_unit)) > 0", name=op.f("ck_model_versions_target_unit_not_blank")
        ),
        sa.CheckConstraint(
            "training_end > training_start", name=op.f("ck_model_versions_training_window_order")
        ),
        sa.ForeignKeyConstraint(
            ["crop_id"],
            ["crops.id"],
            name=op.f("fk_model_versions_crop_id_crops"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_model_versions")),
        sa.UniqueConstraint("slug", name=op.f("uq_model_versions_slug")),
    )
    op.create_index(op.f("ix_model_versions_crop_id"), "model_versions", ["crop_id"])

    op.create_table(
        "forecasts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("model_version_id", sa.Integer(), nullable=False),
        sa.Column("admin_unit_id", sa.Integer(), nullable=False),
        sa.Column("crop_id", sa.Integer(), nullable=False),
        sa.Column("variable_code", sa.String(length=100), nullable=False),
        sa.Column("unit", sa.String(length=64), nullable=False),
        sa.Column("period_label", sa.String(length=32), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column(
            "horizon_type",
            sa.Enum(
                "near_term_2026_2028",
                "medium_term_2029_2031",
                "scenario_2032_2035",
                name="forecast_horizon_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "data_nature",
            sa.Enum(
                "observed",
                "estimated",
                "forecast",
                "scenario",
                "reference",
                name="data_nature",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("point_estimate", sa.Float(), nullable=False),
        sa.Column("lower_80", sa.Float(), nullable=False),
        sa.Column("upper_80", sa.Float(), nullable=False),
        sa.Column("lower_95", sa.Float(), nullable=False),
        sa.Column("upper_95", sa.Float(), nullable=False),
        sa.Column("actual_value", sa.Float(), nullable=True),
        sa.Column("is_backtest", sa.Boolean(), nullable=False),
        sa.Column("is_pilot_district", sa.Boolean(), nullable=False),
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
        sa.CheckConstraint("period_end >= period_start", name=op.f("ck_forecasts_period_order")),
        sa.CheckConstraint("length(trim(unit)) > 0", name=op.f("ck_forecasts_unit_not_blank")),
        sa.CheckConstraint(
            "lower_95 <= lower_80 AND lower_80 <= point_estimate "
            "AND point_estimate <= upper_80 AND upper_80 <= upper_95",
            name=op.f("ck_forecasts_uncertainty_ordering"),
        ),
        sa.ForeignKeyConstraint(
            ["admin_unit_id"],
            ["admin_units.id"],
            name=op.f("fk_forecasts_admin_unit_id_admin_units"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["crop_id"],
            ["crops.id"],
            name=op.f("fk_forecasts_crop_id_crops"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["model_version_id"],
            ["model_versions.id"],
            name=op.f("fk_forecasts_model_version_id_model_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_forecasts")),
        sa.UniqueConstraint(
            "model_version_id",
            "admin_unit_id",
            "variable_code",
            "period_label",
            "is_backtest",
            name="uq_forecasts_key",
        ),
    )
    op.create_index(op.f("ix_forecasts_admin_unit_id"), "forecasts", ["admin_unit_id"])
    op.create_index(op.f("ix_forecasts_crop_id"), "forecasts", ["crop_id"])
    op.create_index("ix_forecasts_model_unit", "forecasts", ["model_version_id", "admin_unit_id"])
    op.create_index(op.f("ix_forecasts_model_version_id"), "forecasts", ["model_version_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_forecasts_model_version_id"), table_name="forecasts")
    op.drop_index("ix_forecasts_model_unit", table_name="forecasts")
    op.drop_index(op.f("ix_forecasts_crop_id"), table_name="forecasts")
    op.drop_index(op.f("ix_forecasts_admin_unit_id"), table_name="forecasts")
    op.drop_table("forecasts")
    op.drop_index(op.f("ix_model_versions_crop_id"), table_name="model_versions")
    op.drop_table("model_versions")
    op.drop_index(op.f("ix_observations_variable_id"), table_name="observations")
    op.drop_index("ix_observations_unit_var_period", table_name="observations")
    op.drop_index(op.f("ix_observations_dataset_id"), table_name="observations")
    op.drop_index("ix_observations_crop_period", table_name="observations")
    op.drop_index(op.f("ix_observations_crop_id"), table_name="observations")
    op.drop_index(op.f("ix_observations_admin_unit_id"), table_name="observations")
    op.drop_table("observations")
    op.drop_table("crops")
