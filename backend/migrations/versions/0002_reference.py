"""M02 reference data: categories, jurisdictions, responsibilities, configuration

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.create_geospatial_table(
        "administrative_areas",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("area_type", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("parent_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "boundary",
            Geometry(
                geometry_type="MULTIPOLYGON",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "ST_IsValid(boundary)", name=op.f("ck_administrative_areas_boundary_valid")
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["administrative_areas.id"],
            name=op.f("fk_administrative_areas_parent_id_administrative_areas"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_administrative_areas")),
        sa.UniqueConstraint(
            "parent_id",
            "area_type",
            "name",
            name="uq_administrative_areas_parent_type_name",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_geospatial_index(
        "ix_administrative_areas_boundary",
        "administrative_areas",
        ["boundary"],
        unique=False,
        postgresql_using="gist",
        postgresql_ops={},
    )
    op.create_index(
        "ix_administrative_areas_parent_id", "administrative_areas", ["parent_id"], unique=False
    )
    op.create_table(
        "categories",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
        sa.UniqueConstraint("name", name=op.f("uq_categories_name")),
    )
    op.create_table(
        "department_responsibilities",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column("department_id", sa.BigInteger(), nullable=False),
        sa.Column("area_id", sa.BigInteger(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["area_id"],
            ["administrative_areas.id"],
            name=op.f("fk_department_responsibilities_area_id_administrative_areas"),
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name=op.f("fk_department_responsibilities_category_id_categories"),
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_department_responsibilities_department_id_departments"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_department_responsibilities")),
        sa.UniqueConstraint(
            "category_id",
            "department_id",
            "area_id",
            name="uq_department_responsibilities_category_department_area",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(
        "ix_department_responsibilities_category_id",
        "department_responsibilities",
        ["category_id"],
        unique=False,
    )
    op.create_index(
        "ix_department_responsibilities_department_id",
        "department_responsibilities",
        ["department_id"],
        unique=False,
    )
    op.create_table(
        "config_versions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_sample", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('scoring', 'review', 'duplicates')",
            name=op.f("ck_config_versions_kind_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_config_versions_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_config_versions")),
        sa.UniqueConstraint("kind", "version", name="uq_config_versions_kind_version"),
    )
    op.create_index(
        "ux_config_versions_one_active",
        "config_versions",
        ["kind"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )


def downgrade() -> None:
    op.drop_index(
        "ux_config_versions_one_active",
        table_name="config_versions",
        postgresql_where=sa.text("is_active"),
    )
    op.drop_table("config_versions")
    op.drop_index(
        "ix_department_responsibilities_department_id", table_name="department_responsibilities"
    )
    op.drop_index(
        "ix_department_responsibilities_category_id", table_name="department_responsibilities"
    )
    op.drop_table("department_responsibilities")
    op.drop_table("categories")
    op.drop_index("ix_administrative_areas_parent_id", table_name="administrative_areas")
    op.drop_geospatial_index(
        "ix_administrative_areas_boundary",
        table_name="administrative_areas",
        postgresql_using="gist",
        column_name="boundary",
    )
    op.drop_geospatial_table("administrative_areas")
    # The PostGIS extension is shared by the whole database, so it is not removed here.
