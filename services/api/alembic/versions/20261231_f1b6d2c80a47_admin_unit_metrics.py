"""Sourced per-unit landscape metrics: admin_unit_metrics.

Revision ID: f1b6d2c80a47
Revises: e7a1c4b89f23
Create Date: 2026-12-31 18:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f1b6d2c80a47"
down_revision: str | None = "e7a1c4b89f23"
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
    create_constraint=True,
    length=32,
)


def upgrade() -> None:
    op.create_table(
        "admin_unit_metrics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "admin_unit_id",
            sa.Integer(),
            sa.ForeignKey("admin_units.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("metric_code", sa.String(length=64), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("value_text", sa.String(length=64), nullable=True),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("period_label", sa.String(length=32), nullable=False),
        sa.Column("data_nature", _DATA_NATURE, nullable=False),
        sa.Column(
            "dataset_id",
            sa.Integer(),
            sa.ForeignKey("datasets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "ingestion_run_id",
            sa.Integer(),
            sa.ForeignKey("ingestion_runs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "null_reason",
            sa.Text(),
            nullable=True,
            comment="Why there is no value; set exactly when value and value_text are NULL",
        ),
        sa.Column("method_note", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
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
            "num_nonnulls(value, value_text, null_reason) = 1", name="value_or_reason"
        ),
        sa.CheckConstraint("length(trim(unit)) > 0", name="unit_not_blank"),
        sa.UniqueConstraint(
            "admin_unit_id", "metric_code", name="uq_admin_unit_metrics_unit_metric"
        ),
    )
    op.create_index("ix_admin_unit_metrics_metric_code", "admin_unit_metrics", ["metric_code"])
    op.create_index("ix_admin_unit_metrics_dataset_id", "admin_unit_metrics", ["dataset_id"])
    op.create_index(
        "ix_admin_unit_metrics_ingestion_run_id", "admin_unit_metrics", ["ingestion_run_id"]
    )


def downgrade() -> None:
    op.drop_table("admin_unit_metrics")
