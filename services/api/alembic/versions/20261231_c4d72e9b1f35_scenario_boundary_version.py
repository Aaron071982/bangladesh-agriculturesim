"""Record which boundary version a scenario was made for.

A district scenario takes its unit's version. A national one takes the only version with the same
demo flag; when there is not exactly one, it stays NULL and the scenario must be created again.

Revision ID: c4d72e9b1f35
Revises: f1b6d2c80a47
Create Date: 2026-12-31 20:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c4d72e9b1f35"
down_revision: str | None = "f1b6d2c80a47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scenarios",
        sa.Column(
            "boundary_version_id",
            sa.Integer(),
            sa.ForeignKey("boundary_versions.id", ondelete="RESTRICT"),
            nullable=True,
            comment="NULL only for older national scenarios whose version cannot be told",
        ),
    )
    op.create_index("ix_scenarios_boundary_version_id", "scenarios", ["boundary_version_id"])
    op.execute(
        "UPDATE scenarios s SET boundary_version_id = u.boundary_version_id "
        "FROM admin_units u WHERE u.id = s.admin_unit_id"
    )
    op.execute(
        "UPDATE scenarios s SET boundary_version_id = v.id "
        "FROM (SELECT is_demo, min(id) AS id FROM boundary_versions "
        "      GROUP BY is_demo HAVING count(*) = 1) v "
        "WHERE s.admin_unit_id IS NULL AND v.is_demo = s.is_demo"
    )


def downgrade() -> None:
    op.drop_index("ix_scenarios_boundary_version_id", table_name="scenarios")
    op.drop_column("scenarios", "boundary_version_id")
