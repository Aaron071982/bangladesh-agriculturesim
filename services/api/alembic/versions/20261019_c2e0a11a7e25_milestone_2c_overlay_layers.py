"""Milestone 2C: raster/river overlay metadata and dual river geometries.

Additive only. Existing publications, admin units and catalog rows are preserved.

Revision ID: c2e0a11a7e25
Revises: eebf785b50cc
Create Date: 2026-10-19 18:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c2e0a11a7e25"
down_revision: str | None = "eebf785b50cc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "spatial_layers",
        sa.Column(
            "temporal_type",
            sa.Enum(
                "static",
                "reference_year",
                "time_series",
                "forecast",
                "scenario",
                name="layer_temporal_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
            server_default="static",
        ),
    )
    op.add_column("spatial_layers", sa.Column("reference_date", sa.Date(), nullable=True))
    op.add_column("spatial_layers", sa.Column("observation_start", sa.Date(), nullable=True))
    op.add_column("spatial_layers", sa.Column("observation_end", sa.Date(), nullable=True))
    op.add_column(
        "spatial_layers", sa.Column("update_frequency", sa.String(length=100), nullable=True)
    )
    op.add_column(
        "spatial_layers",
        sa.Column("available_timestamps", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.alter_column("spatial_layers", "temporal_type", server_default=None)

    op.add_column(
        "spatial_assets",
        sa.Column("class_histogram", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "spatial_assets",
        sa.Column("processing_history", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("spatial_assets", sa.Column("reference_year", sa.Integer(), nullable=True))
    op.add_column(
        "spatial_assets",
        sa.Column(
            "resampling",
            sa.String(length=40),
            nullable=True,
            comment="Resampling used for derived rasters; nearest for categorical",
        ),
    )

    op.add_column(
        "vector_feature_sets", sa.Column("clip_boundary_version_id", sa.Integer(), nullable=True)
    )
    op.add_column(
        "vector_feature_sets", sa.Column("source_feature_count", sa.Integer(), nullable=True)
    )
    op.add_column("vector_feature_sets", sa.Column("notes", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_vector_feature_sets_clip_boundary_version_id_boundary_versions"),
        "vector_feature_sets",
        "boundary_versions",
        ["clip_boundary_version_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.add_geospatial_column(
        "vector_features",
        sa.Column(
            "geom_source_3857",
            Geometry(
                srid=3857,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=True,
            comment="Original intersecting geometry; not clipped. Used for network identity.",
        ),
    )
    op.add_geospatial_column(
        "vector_features",
        sa.Column(
            "geom_display_3857",
            Geometry(
                srid=3857,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=True,
            comment="Clipped to the processing boundary for map display; not for routing.",
        ),
    )
    op.create_geospatial_index(
        "idx_vector_features_geom_source_3857",
        "vector_features",
        ["geom_source_3857"],
        unique=False,
        postgresql_using="gist",
        postgresql_ops={},
    )
    op.create_geospatial_index(
        "idx_vector_features_geom_display_3857",
        "vector_features",
        ["geom_display_3857"],
        unique=False,
        postgresql_using="gist",
        postgresql_ops={},
    )
    op.alter_column(
        "spatial_layers",
        "available_timestamps",
        comment="ISO timestamps when the layer is a time series; otherwise NULL",
        existing_type=postgresql.JSONB(astext_type=sa.Text()),
        existing_nullable=True,
    )
    op.alter_column(
        "vector_feature_sets",
        "clip_boundary_version_id",
        comment="COD-AB (or DEMO) release used to select intersecting features",
        existing_type=sa.Integer(),
        existing_nullable=True,
    )
    op.alter_column(
        "vector_features",
        "geom_source_3857",
        comment="Original intersecting geometry; not clipped. Used for network identity.",
        existing_nullable=True,
    )
    op.alter_column(
        "vector_features",
        "geom_display_3857",
        comment="Clipped to the processing boundary for map display; not for routing.",
        existing_nullable=True,
    )
    op.alter_column(
        "vector_features",
        "geom_3857",
        comment="Simplified rendering geometry served as vector tiles",
        existing_nullable=False,
    )


def downgrade() -> None:
    op.drop_geospatial_index(
        "idx_vector_features_geom_display_3857",
        table_name="vector_features",
        postgresql_using="gist",
        column_name="geom_display_3857",
    )
    op.drop_geospatial_index(
        "idx_vector_features_geom_source_3857",
        table_name="vector_features",
        postgresql_using="gist",
        column_name="geom_source_3857",
    )
    op.drop_geospatial_column("vector_features", "geom_display_3857")
    op.drop_geospatial_column("vector_features", "geom_source_3857")
    op.drop_constraint(
        op.f("fk_vector_feature_sets_clip_boundary_version_id_boundary_versions"),
        "vector_feature_sets",
        type_="foreignkey",
    )
    op.drop_column("vector_feature_sets", "notes")
    op.drop_column("vector_feature_sets", "source_feature_count")
    op.drop_column("vector_feature_sets", "clip_boundary_version_id")
    op.drop_column("spatial_assets", "resampling")
    op.drop_column("spatial_assets", "reference_year")
    op.drop_column("spatial_assets", "processing_history")
    op.drop_column("spatial_assets", "class_histogram")
    op.drop_column("spatial_layers", "available_timestamps")
    op.drop_column("spatial_layers", "update_frequency")
    op.drop_column("spatial_layers", "observation_end")
    op.drop_column("spatial_layers", "observation_start")
    op.drop_column("spatial_layers", "reference_date")
    op.drop_column("spatial_layers", "temporal_type")
