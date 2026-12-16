import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from geoalchemy2 import alembic_helpers
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import AuditLog
from tests.conftest import TEST_DATABASE_URL, make_department, make_user

pytestmark = pytest.mark.integration

EXPECTED_TABLES = {
    "administrative_areas",
    "agent_runs",
    "alembic_version",
    "audit_logs",
    "categories",
    "complaint_events",
    "complaint_files",
    "complaints",
    "config_versions",
    "department_responsibilities",
    "departments",
    "duplicate_candidates",
    "feedback",
    "file_extractions",
    "information_requests",
    "jobs",
    "notifications",
    "password_reset_tokens",
    "policy_chunks",
    "policy_documents",
    "policy_versions",
    "priority_assessments",
    "rate_limits",
    "review_tasks",
    "users",
    "work_order_citations",
    "work_order_notes",
    "work_orders",
    "workflow_runs",
}
# Created by the PostGIS extension, not by this application.
EXTENSION_TABLES = {"spatial_ref_sys"}


def app_tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - EXTENSION_TABLES


def test_migration_creates_the_expected_tables(engine: Engine) -> None:
    assert app_tables(engine) == EXPECTED_TABLES


def test_models_match_the_migration(engine: Engine) -> None:
    """If a model changes without a migration, this fails."""
    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection, opts={"include_object": alembic_helpers.include_object}
        )
        assert compare_metadata(context, Base.metadata) == []


def test_migration_runs_down_and_up_again(engine: Engine) -> None:
    config = Config("alembic.ini")
    config.attributes["url"] = TEST_DATABASE_URL
    command.downgrade(config, "base")
    assert app_tables(engine) == {"alembic_version"}
    command.upgrade(config, "head")
    assert app_tables(engine) == EXPECTED_TABLES


class TestUserConstraints:
    def test_an_officer_needs_a_department(self, db: Session) -> None:
        with pytest.raises(IntegrityError, match="officer_department"):
            db.execute(text("INSERT INTO users (email, role) VALUES ('o@example.com', 'officer')"))

    def test_only_officers_may_have_a_department(self, db: Session) -> None:
        department = make_department(db)
        with pytest.raises(IntegrityError, match="officer_department"):
            db.execute(
                text(
                    "INSERT INTO users (email, role, department_id) "
                    "VALUES ('c@example.com', 'citizen', :d)"
                ),
                {"d": department.id},
            )

    def test_unknown_roles_are_refused(self, db: Session) -> None:
        with pytest.raises(IntegrityError, match="role_valid"):
            db.execute(
                text("INSERT INTO users (email, role) VALUES ('x@example.com', 'superuser')")
            )

    def test_emails_must_be_lower_case(self, db: Session) -> None:
        with pytest.raises(IntegrityError, match="email_lowercase"):
            db.execute(
                text("INSERT INTO users (email, role) VALUES ('Mixed@Example.com', 'citizen')")
            )

    def test_emails_are_unique(self, db: Session) -> None:
        make_user(db, "same@example.com")
        with pytest.raises(IntegrityError):
            db.execute(
                text("INSERT INTO users (email, role) VALUES ('same@example.com', 'citizen')")
            )

    def test_department_names_are_unique(self, db: Session) -> None:
        make_department(db, "Water")
        with pytest.raises(IntegrityError):
            make_department(db, "Water")


class TestAuditTrailIsAppendOnly:
    @pytest.fixture
    def entry(self, db: Session) -> AuditLog:
        row = AuditLog(action="test.event", entity_type="test", entity_id="1")
        db.add(row)
        db.flush()
        return row

    def test_entries_can_be_added(self, db: Session, entry: AuditLog) -> None:
        assert entry.id is not None

    def test_entries_cannot_be_updated(self, db: Session, entry: AuditLog) -> None:
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(
                text("UPDATE audit_logs SET action = 'changed' WHERE id = :id"), {"id": entry.id}
            )

    def test_entries_cannot_be_deleted(self, db: Session, entry: AuditLog) -> None:
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text("DELETE FROM audit_logs WHERE id = :id"), {"id": entry.id})

    def test_the_table_cannot_be_emptied(self, db: Session, entry: AuditLog) -> None:
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text("TRUNCATE audit_logs"))
