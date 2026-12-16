"""M06 work orders: orders, notes, citations, and the file link

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SEQUENCE work_order_reference_seq")
    op.create_table(
        "work_orders",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "reference",
            sa.String(length=20),
            server_default=sa.text(
                "'WO-' || lpad(nextval('work_order_reference_seq')::text, 6, '0')"
            ),
            nullable=False,
        ),
        sa.Column("complaint_id", sa.BigInteger(), nullable=False),
        sa.Column("workflow_run_id", sa.BigInteger(), nullable=True),
        sa.Column("department_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=15), server_default="OPEN", nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column(
            "recommended_actions",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("priority_level", sa.String(length=10), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("return_reason", sa.Text(), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
            "priority_level IN ('low', 'medium', 'high', 'critical')",
            name=op.f("ck_work_orders_priority_level_valid"),
        ),
        sa.CheckConstraint(
            "status <> 'COMPLETED' OR resolution_note IS NOT NULL",
            name=op.f("ck_work_orders_completed_has_note"),
        ),
        sa.CheckConstraint(
            "status IN ('OPEN', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')",
            name=op.f("ck_work_orders_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"], ["complaints.id"], name=op.f("fk_work_orders_complaint_id_complaints")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_work_orders_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_work_orders_department_id_departments"),
        ),
        sa.ForeignKeyConstraint(
            ["workflow_run_id"],
            ["workflow_runs.id"],
            name=op.f("fk_work_orders_workflow_run_id_workflow_runs"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_work_orders")),
        sa.UniqueConstraint("reference", name=op.f("uq_work_orders_reference")),
        sa.UniqueConstraint("workflow_run_id", name="uq_work_orders_workflow_run"),
    )
    op.create_index("ix_work_orders_complaint_id", "work_orders", ["complaint_id"], unique=False)
    op.create_index(
        "ix_work_orders_department_id_status",
        "work_orders",
        ["department_id", "status"],
        unique=False,
    )
    op.create_index(
        "ux_work_orders_one_active_per_complaint",
        "work_orders",
        ["complaint_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('OPEN', 'IN_PROGRESS')"),
    )
    op.create_table(
        "work_order_notes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("work_order_id", sa.BigInteger(), nullable=False),
        sa.Column("author_id", sa.BigInteger(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("visibility", sa.String(length=10), server_default="internal", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "visibility IN ('public', 'internal')",
            name=op.f("ck_work_order_notes_visibility_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["author_id"], ["users.id"], name=op.f("fk_work_order_notes_author_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["work_order_id"],
            ["work_orders.id"],
            name=op.f("fk_work_order_notes_work_order_id_work_orders"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_work_order_notes")),
    )
    op.create_index(
        "ix_work_order_notes_work_order_id", "work_order_notes", ["work_order_id"], unique=False
    )
    op.create_table(
        "work_order_citations",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("work_order_id", sa.BigInteger(), nullable=False),
        sa.Column("policy_chunk_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["policy_chunk_id"],
            ["policy_chunks.id"],
            name=op.f("fk_work_order_citations_policy_chunk_id_policy_chunks"),
        ),
        sa.ForeignKeyConstraint(
            ["work_order_id"],
            ["work_orders.id"],
            name=op.f("fk_work_order_citations_work_order_id_work_orders"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_work_order_citations")),
        sa.UniqueConstraint(
            "work_order_id", "policy_chunk_id", name="uq_work_order_citations_work_order_chunk"
        ),
    )
    # The link from a file to the work order it is evidence for. It is added here because
    # work_orders does not exist yet when complaint_files is created (M03).
    op.add_column("complaint_files", sa.Column("work_order_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f("fk_complaint_files_work_order_id_work_orders"),
        "complaint_files",
        "work_orders",
        ["work_order_id"],
        ["id"],
    )
    op.create_index("ix_complaint_files_work_order_id", "complaint_files", ["work_order_id"])


def downgrade() -> None:
    op.drop_index("ix_complaint_files_work_order_id", table_name="complaint_files")
    op.drop_constraint(
        op.f("fk_complaint_files_work_order_id_work_orders"), "complaint_files", type_="foreignkey"
    )
    op.drop_column("complaint_files", "work_order_id")
    op.drop_table("work_order_citations")
    op.drop_index("ix_work_order_notes_work_order_id", table_name="work_order_notes")
    op.drop_table("work_order_notes")
    op.drop_index(
        "ux_work_orders_one_active_per_complaint",
        table_name="work_orders",
        postgresql_where=sa.text("status IN ('OPEN', 'IN_PROGRESS')"),
    )
    op.drop_index("ix_work_orders_department_id_status", table_name="work_orders")
    op.drop_index("ix_work_orders_complaint_id", table_name="work_orders")
    op.drop_table("work_orders")
    op.execute("DROP SEQUENCE work_order_reference_seq")
