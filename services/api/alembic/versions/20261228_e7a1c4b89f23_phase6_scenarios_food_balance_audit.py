"""Phase 6 schema: food_balance_records, scenarios, simulation_runs, simulation_outputs, audit_events.

Revision ID: e7a1c4b89f23
Revises: d4e9b2f73a18
Create Date: 2026-12-28 13:50:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "e7a1c4b89f23"
down_revision: str | None = "d4e9b2f73a18"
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
_HORIZON_TYPE = sa.Enum(
    "near_term_2026_2028",
    "medium_term_2029_2031",
    "scenario_2032_2035",
    name="forecast_horizon_type",
    native_enum=False,
    create_constraint=True,
    length=32,
)
_USER_ROLE = sa.Enum(
    "public_viewer",
    "policy_analyst",
    "data_steward",
    "system_admin",
    name="user_role",
    native_enum=False,
    create_constraint=True,
    length=32,
)
_RUN_STATUS = sa.Enum(
    "queued",
    "running",
    "succeeded",
    "failed",
    name="simulation_run_status",
    native_enum=False,
    create_constraint=True,
    length=32,
)


def upgrade() -> None:
    op.create_table(
        "food_balance_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "dataset_id",
            sa.Integer(),
            sa.ForeignKey("datasets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("item_code", sa.String(length=64), nullable=False),
        sa.Column("item_name", sa.String(length=200), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("production_kt", sa.Float(), nullable=True),
        sa.Column("import_kt", sa.Float(), nullable=True),
        sa.Column("export_kt", sa.Float(), nullable=True),
        sa.Column("stock_variation_kt", sa.Float(), nullable=True),
        sa.Column("domestic_supply_kt", sa.Float(), nullable=True),
        sa.Column("food_kt", sa.Float(), nullable=True),
        sa.Column("food_supply_kg_capita_yr", sa.Float(), nullable=True),
        sa.Column("food_supply_kcal_capita_day", sa.Float(), nullable=True),
        sa.Column("import_dependency_pct", sa.Float(), nullable=True),
        sa.Column("self_sufficiency_pct", sa.Float(), nullable=True),
        sa.Column("data_nature", _DATA_NATURE, nullable=False),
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
        sa.UniqueConstraint("dataset_id", "item_code", "year", name="uq_food_balance_key"),
    )
    op.create_index("ix_food_balance_records_dataset_id", "food_balance_records", ["dataset_id"])
    op.create_index("ix_food_balance_item_year", "food_balance_records", ["item_code", "year"])

    op.create_table(
        "scenarios",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(length=120), nullable=False, unique=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "admin_unit_id",
            sa.Integer(),
            sa.ForeignKey("admin_units.id", ondelete="RESTRICT"),
            nullable=True,
            comment="NULL indicates national (all 64 districts) scenario scope",
        ),
        sa.Column(
            "crop_id",
            sa.Integer(),
            sa.ForeignKey("crops.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("target_period_label", sa.String(length=32), nullable=False),
        sa.Column("horizon_type", _HORIZON_TYPE, nullable=False),
        sa.Column("parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("assumptions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by", sa.String(length=150), nullable=False),
        sa.Column("created_role", _USER_ROLE, nullable=False),
        sa.Column("data_nature", _DATA_NATURE, nullable=False),
        sa.Column("is_hypothetical", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.CheckConstraint("data_nature = 'scenario'", name="ck_scenarios_scenario_data_nature"),
        sa.CheckConstraint(
            "is_hypothetical = true", name="ck_scenarios_scenario_always_hypothetical"
        ),
    )
    op.create_index("ix_scenarios_admin_unit_id", "scenarios", ["admin_unit_id"])
    op.create_index("ix_scenarios_crop_id", "scenarios", ["crop_id"])

    op.create_table(
        "simulation_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "scenario_id",
            sa.Integer(),
            sa.ForeignKey("scenarios.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", _RUN_STATUS, nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("code_version", sa.String(length=100), nullable=False),
        sa.Column("model_version_slug", sa.String(length=150), nullable=False),
        sa.Column("dataset_checksums", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("execution_ms", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("requested_by", sa.String(length=150), nullable=False),
        sa.Column("requested_role", _USER_ROLE, nullable=False),
        sa.Column("summary_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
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
    )
    op.create_index("ix_simulation_runs_scenario_id", "simulation_runs", ["scenario_id"])
    op.create_index(
        "ix_simulation_runs_scenario_status", "simulation_runs", ["scenario_id", "status"]
    )

    op.create_table(
        "simulation_outputs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "run_id",
            sa.Integer(),
            sa.ForeignKey("simulation_runs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "admin_unit_id",
            sa.Integer(),
            sa.ForeignKey("admin_units.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("metric_code", sa.String(length=64), nullable=False),
        sa.Column("metric_label", sa.String(length=200), nullable=False),
        sa.Column("unit", sa.String(length=64), nullable=False),
        sa.Column("baseline_value", sa.Float(), nullable=True),
        sa.Column("scenario_value", sa.Float(), nullable=True),
        sa.Column("delta_value", sa.Float(), nullable=True),
        sa.Column("delta_pct", sa.Float(), nullable=True),
        sa.Column("lower_80", sa.Float(), nullable=True),
        sa.Column("upper_80", sa.Float(), nullable=True),
        sa.Column("lower_95", sa.Float(), nullable=True),
        sa.Column("upper_95", sa.Float(), nullable=True),
        sa.Column("data_nature", _DATA_NATURE, nullable=False),
        sa.Column("is_hypothetical", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.CheckConstraint("length(trim(unit)) > 0", name="ck_simulation_outputs_unit_not_blank"),
        sa.CheckConstraint(
            "data_nature = 'scenario'", name="ck_simulation_outputs_output_data_nature"
        ),
        sa.CheckConstraint(
            "lower_95 IS NULL OR ("
            "lower_95 <= lower_80 AND lower_80 <= scenario_value "
            "AND scenario_value <= upper_80 AND upper_80 <= upper_95)",
            name="ck_simulation_outputs_output_uncertainty_order",
        ),
        sa.UniqueConstraint("run_id", "metric_code", name="uq_simulation_outputs_run_metric"),
    )
    op.create_index("ix_simulation_outputs_run_id", "simulation_outputs", ["run_id"])

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("actor_id", sa.String(length=150), nullable=False),
        sa.Column("actor_role", _USER_ROLE, nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.String(length=120), nullable=True),
        sa.Column("request_id", sa.String(length=100), nullable=True),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_index("ix_audit_events_occurred_at", "audit_events", ["occurred_at"])
    op.create_index("ix_audit_events_action", "audit_events", ["action"])

    # Enforce strict append-only audit_events at PostgreSQL trigger & role privilege level (AUD-01).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION bdtwin_prevent_audit_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_events is strictly append-only; UPDATE and DELETE are forbidden';
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER audit_events_immutable_trigger
            BEFORE UPDATE OR DELETE ON audit_events
            FOR EACH ROW EXECUTE FUNCTION bdtwin_prevent_audit_mutation();

        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bdtwin_ingest') THEN
                REVOKE UPDATE, DELETE ON TABLE audit_events FROM bdtwin_ingest;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS audit_events_immutable_trigger ON audit_events;
        DROP FUNCTION IF EXISTS bdtwin_prevent_audit_mutation();
        """
    )
    op.drop_table("audit_events")
    op.drop_table("simulation_outputs")
    op.drop_table("simulation_runs")
    op.drop_table("scenarios")
    op.drop_table("food_balance_records")
