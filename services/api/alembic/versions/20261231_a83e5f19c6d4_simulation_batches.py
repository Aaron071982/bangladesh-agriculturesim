"""All-district scenario batches: run kinds, parent runs, stored baselines and attempts.

Revision ID: a83e5f19c6d4
Revises: c4d72e9b1f35
Create Date: 2026-12-31 22:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a83e5f19c6d4"
down_revision: str | None = "c4d72e9b1f35"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def upgrade() -> None:
    op.add_column(
        "scenarios",
        sa.Column(
            "scope",
            _enum("scenario_scope", "single", "all_districts"),
            nullable=False,
            server_default="single",
            comment="single: one district, or the country as one unit; all_districts: each alone",
        ),
    )
    op.create_check_constraint(
        "all_districts_names_none", "scenarios", "scope = 'single' OR admin_unit_id IS NULL"
    )

    op.add_column(
        "simulation_runs",
        sa.Column(
            "run_kind",
            _enum("simulation_run_kind", "single", "batch", "district"),
            nullable=False,
            server_default="single",
        ),
    )
    op.add_column(
        "simulation_runs",
        sa.Column(
            "parent_run_id",
            sa.Integer(),
            sa.ForeignKey("simulation_runs.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    op.add_column(
        "simulation_runs",
        sa.Column(
            "admin_unit_id",
            sa.Integer(),
            sa.ForeignKey("admin_units.id", ondelete="RESTRICT"),
            nullable=True,
            comment="Set for district runs of a batch; otherwise see the scenario",
        ),
    )
    op.add_column(
        "simulation_runs",
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "simulation_runs",
        sa.Column(
            "baseline_json",
            postgresql.JSONB(),
            nullable=True,
            comment="The exact inputs this run used; a batch holds its food balance",
        ),
    )
    op.add_column(
        "simulation_runs", sa.Column("baseline_sha256", sa.String(length=64), nullable=True)
    )
    op.create_check_constraint(
        "district_has_parent_and_unit",
        "simulation_runs",
        "(run_kind = 'district') = (parent_run_id IS NOT NULL) "
        "AND (parent_run_id IS NULL) = (admin_unit_id IS NULL)",
    )
    op.create_unique_constraint(
        "uq_simulation_runs_parent_unit", "simulation_runs", ["parent_run_id", "admin_unit_id"]
    )
    op.create_index("ix_simulation_runs_admin_unit_id", "simulation_runs", ["admin_unit_id"])
    op.create_index(
        "uq_simulation_runs_one_active_batch",
        "simulation_runs",
        ["run_kind"],
        unique=True,
        postgresql_where=sa.text("run_kind = 'batch' AND status IN ('queued', 'running')"),
    )


def downgrade() -> None:
    # The older release knows no run kinds: it would show a district's run as the national result.
    op.execute(
        "DELETE FROM simulation_outputs WHERE run_id IN "
        "(SELECT id FROM simulation_runs WHERE run_kind = 'district')"
    )
    op.execute("DELETE FROM simulation_runs WHERE run_kind = 'district'")
    op.drop_index("uq_simulation_runs_one_active_batch", table_name="simulation_runs")
    op.drop_index("ix_simulation_runs_admin_unit_id", table_name="simulation_runs")
    op.drop_constraint("uq_simulation_runs_parent_unit", "simulation_runs", type_="unique")
    op.drop_constraint("district_has_parent_and_unit", "simulation_runs", type_="check")
    for column in (
        "baseline_sha256",
        "baseline_json",
        "attempts",
        "admin_unit_id",
        "parent_run_id",
        "run_kind",
    ):
        op.drop_column("simulation_runs", column)
    op.drop_constraint("all_districts_names_none", "scenarios", type_="check")
    op.drop_column("scenarios", "scope")
