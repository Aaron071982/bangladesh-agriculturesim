"""Phase 2 spatial foundation: governance, entities, code crosswalk, aliases, repairs,
simplified geometries, spatial layers/publications/assets, QA and processing-run fields.

Additive only: existing tables gain nullable or defaulted columns; existing admin units are
backfilled with an entity and a code-crosswalk row.

Revision ID: eebf785b50cc
Revises: d330fe2fa5d9
Create Date: 2026-10-19 02:40:42.885321
"""

from collections.abc import Sequence

import sqlalchemy as sa
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "eebf785b50cc"
down_revision: str | None = "d330fe2fa5d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GOVERNANCE_APPEND_ONLY_FN = """
CREATE OR REPLACE FUNCTION governance_events_append_only() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'governance_events is append-only (% refused)', TG_OP
        USING ERRCODE = 'restrict_violation';
END;
$$ LANGUAGE plpgsql;
"""

PUBLICATION_IMMUTABLE_FN = """
CREATE OR REPLACE FUNCTION layer_publications_guard() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'layer_publications rows cannot be deleted'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF OLD.status <> 'active' THEN
        RAISE EXCEPTION 'publication % is % and can no longer change', OLD.id, OLD.status
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.status NOT IN ('active', 'superseded', 'withdrawn')
       OR (NEW.layer_id, NEW.version, NEW.audience, NEW.published_at, NEW.published_by)
          IS DISTINCT FROM
          (OLD.layer_id, OLD.version, OLD.audience, OLD.published_at, OLD.published_by)
       OR (NEW.boundary_version_id, NEW.feature_set_id, NEW.asset_id, NEW.rollback_of)
          IS DISTINCT FROM
          (OLD.boundary_version_id, OLD.feature_set_id, OLD.asset_id, OLD.rollback_of)
    THEN
        RAISE EXCEPTION 'only the status/end fields of an active publication may change'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table(
        "admin_entities",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "level",
            sa.Enum(
                "division",
                "district",
                "upazila",
                name="admin_level",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_entities")),
    )
    op.create_table(
        "governance_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column(
            "milestone",
            sa.Enum(
                "acquired",
                "metadata_inspected",
                "license_reviewed",
                "technically_validated",
                "approved_internal",
                "approved_public",
                "government_certified",
                name="assurance_milestone",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "action",
            sa.Enum(
                "grant",
                "revoke",
                name="governance_action",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("actor", sa.String(length=200), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "length(trim(actor)) > 0", name=op.f("ck_governance_events_actor_not_blank")
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_governance_events_dataset_id_datasets"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_governance_events")),
    )
    op.create_index(
        "ix_governance_events_dataset_milestone",
        "governance_events",
        ["dataset_id", "milestone", "id"],
        unique=False,
    )
    op.create_table(
        "spatial_layers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "kind",
            sa.Enum(
                "vector",
                "raster",
                "terrain",
                "basemap",
                name="layer_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "category",
            sa.Enum(
                "administrative",
                "basemap",
                "hydrology",
                "land_cover",
                "terrain",
                "agriculture",
                "soil",
                "water",
                "climate",
                "simulation",
                name="layer_category",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "dataset_id",
            sa.Integer(),
            nullable=True,
            comment="Dataset of the current publication; NULL while the layer is only planned",
        ),
        sa.Column(
            "planned_source",
            sa.Text(),
            nullable=True,
            comment="Intended source for a layer whose data have not been acquired",
        ),
        sa.Column(
            "access_classification",
            sa.Enum(
                "open",
                "restricted",
                "confidential",
                name="access_classification",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
            comment="restricted/confidential layers are listed but never served",
        ),
        sa.Column("legend", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "style",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
            comment="Engine-neutral style hints (colours, line widths)",
        ),
        sa.Column("intended_use", sa.Text(), nullable=True),
        sa.Column("limitations", sa.Text(), nullable=True),
        sa.Column("default_visible", sa.Boolean(), nullable=False),
        sa.Column("default_opacity", sa.Float(), nullable=False),
        sa.Column("min_zoom", sa.SmallInteger(), nullable=False),
        sa.Column("max_zoom", sa.SmallInteger(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("supports_3d", sa.Boolean(), nullable=False),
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
            "slug ~ '^[a-z0-9][a-z0-9-]*$'", name=op.f("ck_spatial_layers_slug_format")
        ),
        sa.CheckConstraint(
            "default_opacity >= 0 AND default_opacity <= 1",
            name=op.f("ck_spatial_layers_opacity_range"),
        ),
        sa.CheckConstraint(
            "min_zoom >= 0 AND max_zoom <= 24 AND min_zoom <= max_zoom",
            name=op.f("ck_spatial_layers_zoom"),
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_spatial_layers_dataset_id_datasets"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_spatial_layers")),
        sa.UniqueConstraint("slug", name=op.f("uq_spatial_layers_slug")),
    )
    op.create_geospatial_table(
        "spatial_assets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=100), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "cog",
                "pmtiles",
                "terrain_tileset",
                name="asset_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "role",
            sa.Enum(
                "classification",
                "continuous",
                "dem",
                "hillshade",
                "basemap",
                "quantized_mesh",
                name="asset_role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(length=1000), nullable=False),
        sa.Column("media_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("crs", sa.String(length=100), nullable=False),
        sa.Column(
            "bbox",
            Geometry(
                geometry_type="POLYGON",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
                nullable=False,
            ),
            nullable=False,
            comment="Footprint in EPSG:4326",
        ),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("band_count", sa.SmallInteger(), nullable=True),
        sa.Column("dtype", sa.String(length=20), nullable=True),
        sa.Column("nodata", sa.Float(), nullable=True),
        sa.Column("resolution_x", sa.Float(), nullable=True),
        sa.Column("resolution_y", sa.Float(), nullable=True),
        sa.Column("resolution_unit", sa.String(length=20), nullable=True),
        sa.Column("overview_levels", postgresql.ARRAY(sa.Integer()), nullable=True),
        sa.Column("vertical_datum", sa.String(length=100), nullable=True),
        sa.Column("min_zoom", sa.SmallInteger(), nullable=True),
        sa.Column("max_zoom", sa.SmallInteger(), nullable=True),
        sa.Column("class_legend", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("acquired_on", sa.Date(), nullable=True),
        sa.Column("ingestion_run_id", sa.Integer(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "checksum_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_spatial_assets_checksum_format")
        ),
        sa.CheckConstraint(
            "role <> 'dem' OR vertical_datum IS NOT NULL",
            name=op.f("ck_spatial_assets_dem_requires_vertical_datum"),
        ),
        sa.CheckConstraint("size_bytes >= 0", name=op.f("ck_spatial_assets_size_nonnegative")),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_spatial_assets_dataset_id_datasets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_run_id"],
            ["ingestion_runs.id"],
            name=op.f("fk_spatial_assets_ingestion_run_id_ingestion_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_spatial_assets")),
        sa.UniqueConstraint(
            "dataset_id", "version", "role", name=op.f("uq_spatial_assets_dataset_id_version_role")
        ),
    )
    op.create_geospatial_index(
        "idx_spatial_assets_bbox",
        "spatial_assets",
        ["bbox"],
        unique=False,
        postgresql_using="gist",
        postgresql_ops={},
    )
    op.create_index(
        op.f("ix_spatial_assets_dataset_id"), "spatial_assets", ["dataset_id"], unique=False
    )
    op.create_table(
        "vector_feature_sets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=100), nullable=False),
        sa.Column("geometry_type", sa.String(length=30), nullable=False),
        sa.Column("feature_count", sa.Integer(), nullable=False),
        sa.Column("output_checksum_sha256", sa.String(length=64), nullable=True),
        sa.Column("ingestion_run_id", sa.Integer(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_vector_feature_sets_dataset_id_datasets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_run_id"],
            ["ingestion_runs.id"],
            name=op.f("fk_vector_feature_sets_ingestion_run_id_ingestion_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vector_feature_sets")),
        sa.UniqueConstraint(
            "dataset_id", "version", name=op.f("uq_vector_feature_sets_dataset_id_version")
        ),
    )
    op.create_table(
        "admin_codes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("admin_unit_id", sa.Integer(), nullable=False),
        sa.Column("boundary_version_id", sa.Integer(), nullable=False),
        sa.Column(
            "code_system",
            sa.Enum(
                "ocha_pcode",
                "bbs_geocode",
                "source_native",
                "demo",
                name="code_system",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("source_dataset_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("length(trim(code)) > 0", name=op.f("ck_admin_codes_code_not_blank")),
        sa.ForeignKeyConstraint(
            ["admin_unit_id"],
            ["admin_units.id"],
            name=op.f("fk_admin_codes_admin_unit_id_admin_units"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["boundary_version_id"],
            ["boundary_versions.id"],
            name=op.f("fk_admin_codes_boundary_version_id_boundary_versions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_dataset_id"],
            ["datasets.id"],
            name=op.f("fk_admin_codes_source_dataset_id_datasets"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_codes")),
        sa.UniqueConstraint(
            "admin_unit_id", "code_system", name=op.f("uq_admin_codes_admin_unit_id_code_system")
        ),
        sa.UniqueConstraint(
            "boundary_version_id",
            "code_system",
            "code",
            name=op.f("uq_admin_codes_boundary_version_id_code_system_code"),
        ),
    )
    op.create_index(
        op.f("ix_admin_codes_admin_unit_id"), "admin_codes", ["admin_unit_id"], unique=False
    )
    op.create_index("ix_admin_codes_lookup", "admin_codes", ["code_system", "code"], unique=False)
    op.create_geospatial_table(
        "admin_geometry_repairs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("admin_unit_id", sa.Integer(), nullable=False),
        sa.Column("ingestion_run_id", sa.Integer(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, comment="Validity problem found"),
        sa.Column("method", sa.String(length=100), nullable=False),
        sa.Column(
            "original_geom",
            Geometry(
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.Column("original_wkb_sha256", sa.String(length=64), nullable=False),
        sa.Column("area_change_ratio", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(
            ["admin_unit_id"],
            ["admin_units.id"],
            name=op.f("fk_admin_geometry_repairs_admin_unit_id_admin_units"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_run_id"],
            ["ingestion_runs.id"],
            name=op.f("fk_admin_geometry_repairs_ingestion_run_id_ingestion_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_geometry_repairs")),
    )
    op.create_index(
        op.f("ix_admin_geometry_repairs_admin_unit_id"),
        "admin_geometry_repairs",
        ["admin_unit_id"],
        unique=False,
    )
    op.create_table(
        "admin_name_aliases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("admin_unit_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("lang", sa.String(length=8), nullable=False, comment="BCP 47, e.g. en, bn"),
        sa.Column(
            "alias_type",
            sa.Enum(
                "official",
                "alternate_spelling",
                "historical",
                name="alias_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("source_dataset_id", sa.Integer(), nullable=True),
        sa.Column(
            "source_note", sa.Text(), nullable=True, comment="Where in the source it appears"
        ),
        sa.Column("valid_on", sa.Date(), nullable=True),
        sa.CheckConstraint(
            "length(trim(name)) > 0", name=op.f("ck_admin_name_aliases_name_not_blank")
        ),
        sa.ForeignKeyConstraint(
            ["admin_unit_id"],
            ["admin_units.id"],
            name=op.f("fk_admin_name_aliases_admin_unit_id_admin_units"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_dataset_id"],
            ["datasets.id"],
            name=op.f("fk_admin_name_aliases_source_dataset_id_datasets"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_name_aliases")),
        sa.UniqueConstraint(
            "admin_unit_id",
            "lang",
            "name",
            name=op.f("uq_admin_name_aliases_admin_unit_id_lang_name"),
        ),
    )
    op.create_index(
        op.f("ix_admin_name_aliases_admin_unit_id"),
        "admin_name_aliases",
        ["admin_unit_id"],
        unique=False,
    )
    op.create_index(
        "ix_admin_name_aliases_name_trgm",
        "admin_name_aliases",
        [sa.literal_column("lower(name) gin_trgm_ops")],
        unique=False,
        postgresql_using="gin",
    )
    op.create_geospatial_table(
        "admin_unit_simplified",
        sa.Column("admin_unit_id", sa.Integer(), nullable=False),
        sa.Column("tolerance_m", sa.Float(), nullable=False),
        sa.Column(
            "geom_3857",
            Geometry(
                geometry_type="MULTIPOLYGON",
                srid=3857,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["admin_unit_id"],
            ["admin_units.id"],
            name=op.f("fk_admin_unit_simplified_admin_unit_id_admin_units"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "admin_unit_id", "tolerance_m", name=op.f("pk_admin_unit_simplified")
        ),
    )
    op.create_geospatial_index(
        "idx_admin_unit_simplified_geom_3857",
        "admin_unit_simplified",
        ["geom_3857"],
        unique=False,
        postgresql_using="gist",
        postgresql_ops={},
    )
    op.create_table(
        "layer_publications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("layer_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=100), nullable=False),
        sa.Column(
            "audience",
            sa.Enum(
                "internal",
                "public",
                name="publication_audience",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "active",
                "superseded",
                "withdrawn",
                name="publication_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("boundary_version_id", sa.Integer(), nullable=True),
        sa.Column("feature_set_id", sa.Integer(), nullable=True),
        sa.Column("asset_id", sa.Integer(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_by", sa.String(length=200), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_by", sa.String(length=200), nullable=True),
        sa.Column(
            "rollback_of",
            sa.Integer(),
            nullable=True,
            comment="Set when this publication re-publishes an earlier one",
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "(status = 'active') = (ended_at IS NULL)",
            name=op.f("ck_layer_publications_ended_iff_not_active"),
        ),
        sa.CheckConstraint(
            "version ~ '^[A-Za-z0-9][A-Za-z0-9._-]*$'",
            name=op.f("ck_layer_publications_version_format"),
        ),
        sa.CheckConstraint(
            "length(trim(published_by)) > 0", name=op.f("ck_layer_publications_publisher_not_blank")
        ),
        sa.CheckConstraint(
            "num_nonnulls(boundary_version_id, feature_set_id, asset_id) = 1",
            name=op.f("ck_layer_publications_exactly_one_artifact"),
        ),
        sa.ForeignKeyConstraint(
            ["asset_id"],
            ["spatial_assets.id"],
            name=op.f("fk_layer_publications_asset_id_spatial_assets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["boundary_version_id"],
            ["boundary_versions.id"],
            name=op.f("fk_layer_publications_boundary_version_id_boundary_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["feature_set_id"],
            ["vector_feature_sets.id"],
            name=op.f("fk_layer_publications_feature_set_id_vector_feature_sets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["layer_id"],
            ["spatial_layers.id"],
            name=op.f("fk_layer_publications_layer_id_spatial_layers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["rollback_of"],
            ["layer_publications.id"],
            name=op.f("fk_layer_publications_rollback_of_layer_publications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_layer_publications")),
    )
    op.create_index(
        "ix_layer_publications_layer_version",
        "layer_publications",
        ["layer_id", "version"],
        unique=False,
    )
    op.create_index(
        "uq_layer_publications_one_active",
        "layer_publications",
        ["layer_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "spatial_quality_assessments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("ingestion_run_id", sa.Integer(), nullable=True),
        sa.Column("boundary_version_id", sa.Integer(), nullable=True),
        sa.Column("feature_set_id", sa.Integer(), nullable=True),
        sa.Column("asset_id", sa.Integer(), nullable=True),
        sa.Column("check_name", sa.String(length=100), nullable=False),
        sa.Column(
            "severity",
            sa.Enum(
                "pass",
                "warning",
                "fail",
                name="qa_severity",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("tolerance", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["asset_id"],
            ["spatial_assets.id"],
            name=op.f("fk_spatial_quality_assessments_asset_id_spatial_assets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["boundary_version_id"],
            ["boundary_versions.id"],
            name=op.f("fk_spatial_quality_assessments_boundary_version_id_boundary_versions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_spatial_quality_assessments_dataset_id_datasets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["feature_set_id"],
            ["vector_feature_sets.id"],
            name=op.f("fk_spatial_quality_assessments_feature_set_id_vector_feature_sets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_run_id"],
            ["ingestion_runs.id"],
            name=op.f("fk_spatial_quality_assessments_ingestion_run_id_ingestion_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_spatial_quality_assessments")),
    )
    op.create_index(
        op.f("ix_spatial_quality_assessments_dataset_id"),
        "spatial_quality_assessments",
        ["dataset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_spatial_quality_assessments_ingestion_run_id"),
        "spatial_quality_assessments",
        ["ingestion_run_id"],
        unique=False,
    )
    op.create_geospatial_table(
        "vector_features",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("feature_set_id", sa.Integer(), nullable=False),
        sa.Column("source_feature_id", sa.String(length=64), nullable=False),
        sa.Column("properties", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "min_zoom",
            sa.SmallInteger(),
            nullable=False,
            comment="Lowest zoom at which it is drawn",
        ),
        sa.Column(
            "geom_3857",
            Geometry(
                srid=3857,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["feature_set_id"],
            ["vector_feature_sets.id"],
            name=op.f("fk_vector_features_feature_set_id_vector_feature_sets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vector_features")),
        sa.UniqueConstraint(
            "feature_set_id",
            "source_feature_id",
            name=op.f("uq_vector_features_feature_set_id_source_feature_id"),
        ),
    )
    op.create_geospatial_index(
        "idx_vector_features_geom_3857",
        "vector_features",
        ["geom_3857"],
        unique=False,
        postgresql_using="gist",
        postgresql_ops={},
    )
    op.create_index(
        "ix_vector_features_set_zoom",
        "vector_features",
        ["feature_set_id", "min_zoom"],
        unique=False,
    )
    op.add_column("admin_units", sa.Column("entity_id", sa.Integer(), nullable=True))
    op.add_column(
        "admin_units",
        sa.Column(
            "geom_sha256",
            sa.String(length=64),
            nullable=True,
            comment="SHA-256 of the stored geometry (WKB), for change detection",
        ),
    )
    op.add_geospatial_column(
        "admin_units",
        sa.Column(
            "label_point",
            Geometry(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=True,
            comment="ST_PointOnSurface(geom): always inside the unit; used for labels and fly-to",
        ),
    )
    op.add_column(
        "admin_units",
        sa.Column(
            "source_area_sqkm",
            sa.Float(),
            nullable=True,
            comment="Area reported by the source (not recomputed)",
        ),
    )
    op.add_column(
        "admin_units",
        sa.Column("valid_on", sa.Date(), nullable=True, comment="Source-reported validity date"),
    )
    op.create_index(op.f("ix_admin_units_entity_id"), "admin_units", ["entity_id"], unique=False)
    op.create_index(
        "ix_admin_units_name_en_trgm",
        "admin_units",
        [sa.literal_column("lower(name_en) gin_trgm_ops")],
        unique=False,
        postgresql_using="gin",
    )
    op.create_foreign_key(
        op.f("fk_admin_units_entity_id_admin_entities"),
        "admin_units",
        "admin_entities",
        ["entity_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.execute(
        "COMMENT ON COLUMN admin_units.label_point IS "
        "'ST_PointOnSurface(geom): always inside the unit; used for labels and fly-to'"
    )
    op.create_check_constraint(
        "ck_admin_units_geom_sha256_format",
        "admin_units",
        "geom_sha256 IS NULL OR geom_sha256 ~ '^[0-9a-f]{64}$'",
    )
    op.add_column(
        "datasets",
        sa.Column(
            "source_organization",
            sa.String(length=300),
            nullable=True,
            comment="Organisation that produced the data, if different from publisher",
        ),
    )
    op.add_column("datasets", sa.Column("publication_date", sa.Date(), nullable=True))
    op.add_column(
        "datasets",
        sa.Column(
            "license_evidence_uri",
            sa.String(length=1000),
            nullable=True,
            comment="Internal location of the archived licence snapshot; never served",
        ),
    )
    op.add_column(
        "datasets", sa.Column("license_evidence_sha256", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "datasets",
        sa.Column("attribution", sa.Text(), nullable=True, comment="Required attribution text"),
    )
    op.add_column(
        "datasets",
        sa.Column(
            "commercial_use",
            sa.Enum(
                "permitted",
                "conditional",
                "not_permitted",
                "unknown",
                name="commercial_use",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
            server_default="unknown",
        ),
    )
    op.add_column(
        "datasets",
        sa.Column(
            "redistribution",
            sa.Enum(
                "permitted",
                "conditional",
                "not_permitted",
                "unknown",
                name="redistribution",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
            server_default="unknown",
        ),
    )
    op.add_column(
        "datasets",
        sa.Column(
            "access_classification",
            sa.Enum(
                "open",
                "restricted",
                "confidential",
                name="access_classification",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
            server_default="open",
        ),
    )
    op.add_column(
        "datasets",
        sa.Column(
            "quality_status",
            sa.Enum(
                "not_assessed",
                "passed",
                "passed_with_warnings",
                "failed",
                name="quality_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
            server_default="not_assessed",
        ),
    )
    op.add_column("datasets", sa.Column("crs", sa.String(length=100), nullable=True))
    op.add_column("datasets", sa.Column("processing_version", sa.String(length=100), nullable=True))
    op.add_column("datasets", sa.Column("intended_uses", sa.Text(), nullable=True))
    op.add_column("datasets", sa.Column("prohibited_uses", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_datasets_license_evidence_sha256_format",
        "datasets",
        "license_evidence_sha256 IS NULL OR license_evidence_sha256 ~ '^[0-9a-f]{64}$'",
    )
    op.add_column(
        "ingestion_runs",
        sa.Column(
            "pipeline",
            sa.String(length=50),
            nullable=True,
            comment="e.g. boundaries, vector_features, raster",
        ),
    )
    op.add_column(
        "ingestion_runs",
        sa.Column(
            "stage",
            sa.Enum(
                "staged",
                "published",
                "rejected",
                "failed",
                name="run_stage",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "ingestion_runs", sa.Column("source_version", sa.String(length=100), nullable=True)
    )
    op.add_column(
        "ingestion_runs", sa.Column("output_checksum_sha256", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "ingestion_runs",
        sa.Column(
            "run_manifest",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
            comment="Machine-readable run manifest (also written to disk/object storage)",
        ),
    )

    op.execute(GOVERNANCE_APPEND_ONLY_FN)
    op.execute(
        "CREATE TRIGGER governance_events_append_only BEFORE UPDATE OR DELETE "
        "ON governance_events FOR EACH ROW EXECUTE FUNCTION governance_events_append_only()"
    )
    op.execute(PUBLICATION_IMMUTABLE_FN)
    op.execute(
        "CREATE TRIGGER layer_publications_guard BEFORE UPDATE OR DELETE "
        "ON layer_publications FOR EACH ROW EXECUTE FUNCTION layer_publications_guard()"
    )

    # Backfill: one entity and one code-crosswalk row per existing unit; derived geometry fields.
    op.execute("ALTER TABLE admin_entities ADD COLUMN _unit_id integer")
    op.execute(
        "INSERT INTO admin_entities (level, is_demo, _unit_id) "
        "SELECT level, is_demo, id FROM admin_units ORDER BY id"
    )
    op.execute(
        "UPDATE admin_units u SET entity_id = e.id FROM admin_entities e WHERE e._unit_id = u.id"
    )
    op.execute("ALTER TABLE admin_entities DROP COLUMN _unit_id")
    op.execute(
        "INSERT INTO admin_codes (admin_unit_id, boundary_version_id, code_system, code, "
        "is_primary, source_dataset_id) "
        "SELECT u.id, u.boundary_version_id, "
        "CASE WHEN u.is_demo THEN 'demo' ELSE 'source_native' END, u.code, true, bv.dataset_id "
        "FROM admin_units u JOIN boundary_versions bv ON bv.id = u.boundary_version_id"
    )
    op.execute(
        "UPDATE admin_units SET label_point = ST_PointOnSurface(geom), "
        "geom_sha256 = encode(sha256(ST_AsBinary(geom)), 'hex') WHERE geom IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS layer_publications_guard ON layer_publications")
    op.execute("DROP FUNCTION IF EXISTS layer_publications_guard()")
    op.execute("DROP TRIGGER IF EXISTS governance_events_append_only ON governance_events")
    op.execute("DROP FUNCTION IF EXISTS governance_events_append_only()")
    op.drop_column("ingestion_runs", "run_manifest")
    op.drop_column("ingestion_runs", "output_checksum_sha256")
    op.drop_column("ingestion_runs", "source_version")
    op.drop_column("ingestion_runs", "stage")
    op.drop_column("ingestion_runs", "pipeline")
    op.drop_constraint("ck_datasets_license_evidence_sha256_format", "datasets", type_="check")
    op.drop_column("datasets", "prohibited_uses")
    op.drop_column("datasets", "intended_uses")
    op.drop_column("datasets", "processing_version")
    op.drop_column("datasets", "crs")
    op.drop_column("datasets", "quality_status")
    op.drop_column("datasets", "access_classification")
    op.drop_column("datasets", "redistribution")
    op.drop_column("datasets", "commercial_use")
    op.drop_column("datasets", "attribution")
    op.drop_column("datasets", "license_evidence_sha256")
    op.drop_column("datasets", "license_evidence_uri")
    op.drop_column("datasets", "publication_date")
    op.drop_column("datasets", "source_organization")
    op.drop_constraint("ck_admin_units_geom_sha256_format", "admin_units", type_="check")
    op.drop_constraint(
        op.f("fk_admin_units_entity_id_admin_entities"), "admin_units", type_="foreignkey"
    )
    op.drop_index("ix_admin_units_name_en_trgm", table_name="admin_units", postgresql_using="gin")
    op.drop_index(op.f("ix_admin_units_entity_id"), table_name="admin_units")
    op.drop_column("admin_units", "valid_on")
    op.drop_column("admin_units", "source_area_sqkm")
    op.drop_geospatial_column("admin_units", "label_point")
    op.drop_column("admin_units", "geom_sha256")
    op.drop_column("admin_units", "entity_id")
    op.drop_index("ix_vector_features_set_zoom", table_name="vector_features")
    op.drop_geospatial_index(
        "idx_vector_features_geom_3857",
        table_name="vector_features",
        postgresql_using="gist",
        column_name="geom_3857",
    )
    op.drop_geospatial_table("vector_features")
    op.drop_index(
        op.f("ix_spatial_quality_assessments_ingestion_run_id"),
        table_name="spatial_quality_assessments",
    )
    op.drop_index(
        op.f("ix_spatial_quality_assessments_dataset_id"), table_name="spatial_quality_assessments"
    )
    op.drop_table("spatial_quality_assessments")
    op.drop_index(
        "uq_layer_publications_one_active",
        table_name="layer_publications",
        postgresql_where=sa.text("status = 'active'"),
    )
    op.drop_index("ix_layer_publications_layer_version", table_name="layer_publications")
    op.drop_table("layer_publications")
    op.drop_geospatial_index(
        "idx_admin_unit_simplified_geom_3857",
        table_name="admin_unit_simplified",
        postgresql_using="gist",
        column_name="geom_3857",
    )
    op.drop_geospatial_table("admin_unit_simplified")
    op.drop_index(
        "ix_admin_name_aliases_name_trgm", table_name="admin_name_aliases", postgresql_using="gin"
    )
    op.drop_index(op.f("ix_admin_name_aliases_admin_unit_id"), table_name="admin_name_aliases")
    op.drop_table("admin_name_aliases")
    op.drop_index(
        op.f("ix_admin_geometry_repairs_admin_unit_id"), table_name="admin_geometry_repairs"
    )
    op.drop_geospatial_table("admin_geometry_repairs")
    op.drop_index("ix_admin_codes_lookup", table_name="admin_codes")
    op.drop_index(op.f("ix_admin_codes_admin_unit_id"), table_name="admin_codes")
    op.drop_table("admin_codes")
    op.drop_table("vector_feature_sets")
    op.drop_index(op.f("ix_spatial_assets_dataset_id"), table_name="spatial_assets")
    op.drop_geospatial_index(
        "idx_spatial_assets_bbox",
        table_name="spatial_assets",
        postgresql_using="gist",
        column_name="bbox",
    )
    op.drop_geospatial_table("spatial_assets")
    op.drop_table("spatial_layers")
    op.drop_index("ix_governance_events_dataset_milestone", table_name="governance_events")
    op.drop_table("governance_events")
    op.drop_table("admin_entities")
