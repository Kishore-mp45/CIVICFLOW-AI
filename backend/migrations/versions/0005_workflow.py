"""M05 workflow: runs, agent calls, review tasks, priority assessments

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workflow_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("complaint_id", sa.BigInteger(), nullable=False),
        sa.Column("thread_id", sa.UUID(), nullable=False),
        sa.Column("graph_version", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="running", nullable=False),
        sa.Column("current_step", sa.String(length=50), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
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
            "status IN ('running', 'waiting', 'completed', 'failed', 'cancelled')",
            name=op.f("ck_workflow_runs_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_workflow_runs_complaint_id_complaints"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workflow_runs")),
        sa.UniqueConstraint("thread_id", name=op.f("uq_workflow_runs_thread_id")),
    )
    op.create_index(
        "ux_workflow_runs_one_active_per_complaint",
        "workflow_runs",
        ["complaint_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('running', 'waiting')"),
    )
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("workflow_run_id", sa.BigInteger(), nullable=False),
        sa.Column("agent", sa.String(length=20), nullable=False),
        sa.Column("attempt", sa.Integer(), server_default="1", nullable=False),
        sa.Column("model", sa.String(length=100), nullable=True),
        sa.Column("prompt_version", sa.String(length=50), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("outcome", sa.String(length=15), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("output", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "agent IN ('complaint', 'verification', 'prioritization', 'department', 'resolution')",
            name=op.f("ck_agent_runs_agent_valid"),
        ),
        sa.CheckConstraint(
            "outcome IN ('ok', 'invalid_output', 'error')", name=op.f("ck_agent_runs_outcome_valid")
        ),
        sa.CheckConstraint("attempt >= 1", name=op.f("ck_agent_runs_attempt_positive")),
        sa.ForeignKeyConstraint(
            ["workflow_run_id"],
            ["workflow_runs.id"],
            name=op.f("fk_agent_runs_workflow_run_id_workflow_runs"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_runs")),
    )
    op.create_index(
        "ix_agent_runs_workflow_run_id", "agent_runs", ["workflow_run_id"], unique=False
    )
    op.create_table(
        "review_tasks",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("complaint_id", sa.BigInteger(), nullable=False),
        sa.Column("workflow_run_id", sa.BigInteger(), nullable=True),
        sa.Column("step", sa.String(length=50), nullable=True),
        sa.Column(
            "reasons",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=10), server_default="open", nullable=False),
        sa.Column("decision", sa.String(length=25), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("edits", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("reviewer_id", sa.BigInteger(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dedupe_key", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "decision IN ('approve', 'edit', 'reject', 'confirm_duplicate', 'request_information', 'assign_manually', 'decline_reopen')",
            name=op.f("ck_review_tasks_decision_valid"),
        ),
        sa.CheckConstraint(
            "status <> 'decided' OR (decision IS NOT NULL AND reviewer_id IS NOT NULL AND decided_at IS NOT NULL)",
            name=op.f("ck_review_tasks_decided_has_details"),
        ),
        sa.CheckConstraint(
            "status IN ('open', 'decided', 'cancelled')", name=op.f("ck_review_tasks_status_valid")
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_review_tasks_complaint_id_complaints"),
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"], ["users.id"], name=op.f("fk_review_tasks_reviewer_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["workflow_run_id"],
            ["workflow_runs.id"],
            name=op.f("fk_review_tasks_workflow_run_id_workflow_runs"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review_tasks")),
        sa.UniqueConstraint("dedupe_key", name=op.f("uq_review_tasks_dedupe_key")),
    )
    op.create_index("ix_review_tasks_complaint_id", "review_tasks", ["complaint_id"], unique=False)
    op.create_index(
        "ix_review_tasks_status_created_at", "review_tasks", ["status", "created_at"], unique=False
    )
    op.create_table(
        "priority_assessments",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("complaint_id", sa.BigInteger(), nullable=False),
        sa.Column("workflow_run_id", sa.BigInteger(), nullable=True),
        sa.Column("config_version_id", sa.BigInteger(), nullable=False),
        sa.Column("factors", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("score", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("level", sa.String(length=10), nullable=False),
        sa.Column("is_current", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("override_level", sa.String(length=10), nullable=True),
        sa.Column("override_reason", sa.Text(), nullable=True),
        sa.Column("overridden_by", sa.BigInteger(), nullable=True),
        sa.Column("overridden_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "level IN ('low', 'medium', 'high', 'critical')",
            name=op.f("ck_priority_assessments_level_valid"),
        ),
        sa.CheckConstraint(
            "override_level IN ('low', 'medium', 'high', 'critical')",
            name=op.f("ck_priority_assessments_override_level_valid"),
        ),
        sa.CheckConstraint(
            "override_level IS NULL OR (override_reason IS NOT NULL AND overridden_by IS NOT NULL AND overridden_at IS NOT NULL)",
            name=op.f("ck_priority_assessments_override_has_details"),
        ),
        sa.CheckConstraint(
            "score BETWEEN 0 AND 100", name=op.f("ck_priority_assessments_score_range")
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_priority_assessments_complaint_id_complaints"),
        ),
        sa.ForeignKeyConstraint(
            ["config_version_id"],
            ["config_versions.id"],
            name=op.f("fk_priority_assessments_config_version_id_config_versions"),
        ),
        sa.ForeignKeyConstraint(
            ["overridden_by"],
            ["users.id"],
            name=op.f("fk_priority_assessments_overridden_by_users"),
        ),
        sa.ForeignKeyConstraint(
            ["workflow_run_id"],
            ["workflow_runs.id"],
            name=op.f("fk_priority_assessments_workflow_run_id_workflow_runs"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_priority_assessments")),
        sa.UniqueConstraint("workflow_run_id", name="uq_priority_assessments_workflow_run"),
    )
    op.create_index(
        "ix_priority_assessments_complaint_id",
        "priority_assessments",
        ["complaint_id"],
        unique=False,
    )
    op.create_index(
        "ux_priority_assessments_one_current",
        "priority_assessments",
        ["complaint_id"],
        unique=True,
        postgresql_where=sa.text("is_current"),
    )


def downgrade() -> None:
    op.drop_index(
        "ux_priority_assessments_one_current",
        table_name="priority_assessments",
        postgresql_where=sa.text("is_current"),
    )
    op.drop_index("ix_priority_assessments_complaint_id", table_name="priority_assessments")
    op.drop_table("priority_assessments")
    op.drop_index("ix_review_tasks_status_created_at", table_name="review_tasks")
    op.drop_index("ix_review_tasks_complaint_id", table_name="review_tasks")
    op.drop_table("review_tasks")
    op.drop_index("ix_agent_runs_workflow_run_id", table_name="agent_runs")
    op.drop_table("agent_runs")
    op.drop_index(
        "ux_workflow_runs_one_active_per_complaint",
        table_name="workflow_runs",
        postgresql_where=sa.text("status IN ('running', 'waiting')"),
    )
    op.drop_table("workflow_runs")
