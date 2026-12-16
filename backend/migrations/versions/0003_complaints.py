"""M03 complaints: files, extractions, timeline, requests, duplicates, feedback, notifications, jobs

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("job_type", sa.String(length=50), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=10), server_default="queued", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="3", nullable=False),
        sa.Column(
            "run_after", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=100), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("dedupe_key", sa.String(length=200), nullable=True),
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
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')",
            name=op.f("ck_jobs_status_valid"),
        ),
        sa.CheckConstraint(
            "attempts >= 0 AND max_attempts >= 1", name=op.f("ck_jobs_attempt_counts")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_jobs")),
        sa.UniqueConstraint("dedupe_key", name=op.f("uq_jobs_dedupe_key")),
    )
    op.create_index("ix_jobs_status_run_after", "jobs", ["status", "run_after"], unique=False)
    op.execute("CREATE SEQUENCE complaint_reference_seq")
    op.create_geospatial_table(
        "complaints",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "reference",
            sa.String(length=20),
            server_default=sa.text(
                "'CF-' || lpad(nextval('complaint_reference_seq')::text, 6, '0')"
            ),
            nullable=False,
        ),
        sa.Column("citizen_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="SUBMITTED", nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("suggested_category_id", sa.BigInteger(), nullable=True),
        sa.Column("category_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "location",
            Geometry(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.Column("location_source", sa.String(length=20), nullable=False),
        sa.Column("location_accuracy_m", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("address_text", sa.Text(), nullable=True),
        sa.Column("area_id", sa.BigInteger(), nullable=True),
        sa.Column("priority_level", sa.String(length=10), nullable=True),
        sa.Column("priority_score", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("primary_complaint_id", sa.BigInteger(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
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
            "location_source IN ('map_pin', 'device', 'geocoded')",
            name=op.f("ck_complaints_location_source_valid"),
        ),
        sa.CheckConstraint(
            "priority_level IN ('low', 'medium', 'high', 'critical')",
            name=op.f("ck_complaints_priority_level_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('SUBMITTED', 'PROCESSING', 'NEEDS_INFO', 'UNDER_REVIEW', 'ASSIGNED', 'IN_PROGRESS', 'RESOLVED', 'CLOSED', 'REJECTED', 'DUPLICATE', 'WITHDRAWN')",
            name=op.f("ck_complaints_status_valid"),
        ),
        sa.CheckConstraint(
            "char_length(description) <= 5000", name=op.f("ck_complaints_description_length")
        ),
        sa.CheckConstraint(
            "primary_complaint_id <> id", name=op.f("ck_complaints_not_own_duplicate")
        ),
        sa.ForeignKeyConstraint(
            ["area_id"],
            ["administrative_areas.id"],
            name=op.f("fk_complaints_area_id_administrative_areas"),
        ),
        sa.ForeignKeyConstraint(
            ["category_id"], ["categories.id"], name=op.f("fk_complaints_category_id_categories")
        ),
        sa.ForeignKeyConstraint(
            ["citizen_id"], ["users.id"], name=op.f("fk_complaints_citizen_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["primary_complaint_id"],
            ["complaints.id"],
            name=op.f("fk_complaints_primary_complaint_id_complaints"),
        ),
        sa.ForeignKeyConstraint(
            ["suggested_category_id"],
            ["categories.id"],
            name=op.f("fk_complaints_suggested_category_id_categories"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_complaints")),
        sa.UniqueConstraint(
            "citizen_id", "idempotency_key", name="uq_complaints_citizen_idempotency_key"
        ),
        sa.UniqueConstraint("reference", name=op.f("uq_complaints_reference")),
    )
    op.create_index("ix_complaints_area_id", "complaints", ["area_id"], unique=False)
    op.create_index("ix_complaints_category_id", "complaints", ["category_id"], unique=False)
    op.create_index("ix_complaints_citizen_id", "complaints", ["citizen_id"], unique=False)
    op.create_index("ix_complaints_created_at", "complaints", ["created_at"], unique=False)
    op.create_geospatial_index(
        "ix_complaints_location",
        "complaints",
        ["location"],
        unique=False,
        postgresql_using="gist",
        postgresql_ops={},
    )
    op.create_index(
        "ix_complaints_primary_complaint_id", "complaints", ["primary_complaint_id"], unique=False
    )
    op.create_index("ix_complaints_status", "complaints", ["status"], unique=False)
    op.create_table(
        "complaint_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("complaint_id", sa.BigInteger(), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("from_status", sa.String(length=20), nullable=True),
        sa.Column("to_status", sa.String(length=20), nullable=True),
        sa.Column("actor_id", sa.BigInteger(), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("visibility", sa.String(length=10), server_default="public", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "visibility IN ('public', 'internal')",
            name=op.f("ck_complaint_events_visibility_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"], name=op.f("fk_complaint_events_actor_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_complaint_events_complaint_id_complaints"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_complaint_events")),
    )
    op.create_index(
        "ix_complaint_events_complaint_id_created_at",
        "complaint_events",
        ["complaint_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "duplicate_candidates",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("complaint_id", sa.BigInteger(), nullable=False),
        sa.Column("candidate_id", sa.BigInteger(), nullable=False),
        sa.Column("distance_m", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("candidate_is_open", sa.Boolean(), nullable=False),
        sa.Column("comparison", sa.Text(), nullable=True),
        sa.Column("decision", sa.String(length=10), server_default="pending", nullable=False),
        sa.Column("decided_by", sa.BigInteger(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "decision IN ('pending', 'confirmed', 'dismissed')",
            name=op.f("ck_duplicate_candidates_decision_valid"),
        ),
        sa.CheckConstraint(
            "complaint_id <> candidate_id", name=op.f("ck_duplicate_candidates_not_self")
        ),
        sa.ForeignKeyConstraint(
            ["candidate_id"],
            ["complaints.id"],
            name=op.f("fk_duplicate_candidates_candidate_id_complaints"),
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_duplicate_candidates_complaint_id_complaints"),
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"], ["users.id"], name=op.f("fk_duplicate_candidates_decided_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_duplicate_candidates")),
        sa.UniqueConstraint(
            "complaint_id", "candidate_id", name="uq_duplicate_candidates_complaint_candidate"
        ),
    )
    op.create_index(
        "ix_duplicate_candidates_candidate_id",
        "duplicate_candidates",
        ["candidate_id"],
        unique=False,
    )
    op.create_table(
        "feedback",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("complaint_id", sa.BigInteger(), nullable=False),
        sa.Column("citizen_id", sa.BigInteger(), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name=op.f("ck_feedback_rating_range")),
        sa.ForeignKeyConstraint(
            ["citizen_id"], ["users.id"], name=op.f("fk_feedback_citizen_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"], ["complaints.id"], name=op.f("fk_feedback_complaint_id_complaints")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_feedback")),
        sa.UniqueConstraint("complaint_id", name=op.f("uq_feedback_complaint_id")),
    )
    op.create_table(
        "information_requests",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("complaint_id", sa.BigInteger(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("requested_by", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=15), server_default="open", nullable=False),
        sa.Column("reply", sa.Text(), nullable=True),
        sa.Column("replied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dedupe_key", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('open', 'answered', 'expired', 'cancelled')",
            name=op.f("ck_information_requests_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_information_requests_complaint_id_complaints"),
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"], ["users.id"], name=op.f("fk_information_requests_requested_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_information_requests")),
        sa.UniqueConstraint("dedupe_key", name=op.f("uq_information_requests_dedupe_key")),
    )
    op.create_index(
        "ix_information_requests_complaint_id",
        "information_requests",
        ["complaint_id"],
        unique=False,
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("complaint_id", sa.BigInteger(), nullable=True),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("dedupe_key", sa.String(length=100), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_notifications_complaint_id_complaints"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_notifications_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.UniqueConstraint("dedupe_key", name=op.f("uq_notifications_dedupe_key")),
    )
    op.create_index(
        "ix_notifications_user_id_read_at", "notifications", ["user_id", "read_at"], unique=False
    )
    op.create_table(
        "complaint_files",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("complaint_id", sa.BigInteger(), nullable=False),
        sa.Column("uploaded_by", sa.BigInteger(), nullable=False),
        sa.Column("storage_key", sa.String(length=200), nullable=False),
        sa.Column("original_name", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("media_kind", sa.String(length=20), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("purpose", sa.String(length=30), server_default="complaint", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "media_kind IN ('image', 'audio', 'document')",
            name=op.f("ck_complaint_files_media_kind_valid"),
        ),
        sa.CheckConstraint(
            "purpose IN ('complaint', 'completion_evidence')",
            name=op.f("ck_complaint_files_purpose_valid"),
        ),
        sa.CheckConstraint("size_bytes > 0", name=op.f("ck_complaint_files_size_positive")),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_complaint_files_complaint_id_complaints"),
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["users.id"], name=op.f("fk_complaint_files_uploaded_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_complaint_files")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_complaint_files_storage_key")),
    )
    op.create_index(
        "ix_complaint_files_complaint_id", "complaint_files", ["complaint_id"], unique=False
    )
    op.create_table(
        "file_extractions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("file_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("language", sa.String(length=20), nullable=True),
        sa.Column(
            "quality_flags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("processor", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('image_findings', 'transcript', 'document_text')",
            name=op.f("ck_file_extractions_kind_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["complaint_files.id"],
            name=op.f("fk_file_extractions_file_id_complaint_files"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_file_extractions")),
    )
    op.create_index("ix_file_extractions_file_id", "file_extractions", ["file_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_file_extractions_file_id", table_name="file_extractions")
    op.drop_table("file_extractions")
    op.drop_index("ix_complaint_files_complaint_id", table_name="complaint_files")
    op.drop_table("complaint_files")
    op.drop_index("ix_notifications_user_id_read_at", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_information_requests_complaint_id", table_name="information_requests")
    op.drop_table("information_requests")
    op.drop_table("feedback")
    op.drop_index("ix_duplicate_candidates_candidate_id", table_name="duplicate_candidates")
    op.drop_table("duplicate_candidates")
    op.drop_index("ix_complaint_events_complaint_id_created_at", table_name="complaint_events")
    op.drop_table("complaint_events")
    op.drop_index("ix_complaints_status", table_name="complaints")
    op.drop_index("ix_complaints_primary_complaint_id", table_name="complaints")
    op.drop_geospatial_index(
        "ix_complaints_location",
        table_name="complaints",
        postgresql_using="gist",
        column_name="location",
    )
    op.drop_index("ix_complaints_created_at", table_name="complaints")
    op.drop_index("ix_complaints_citizen_id", table_name="complaints")
    op.drop_index("ix_complaints_category_id", table_name="complaints")
    op.drop_index("ix_complaints_area_id", table_name="complaints")
    op.drop_geospatial_table("complaints")
    op.execute("DROP SEQUENCE complaint_reference_seq")
    op.drop_index("ix_jobs_status_run_after", table_name="jobs")
    op.drop_table("jobs")
