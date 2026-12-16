"""A summary of the database connection, for the setup check script and tests."""

from dataclasses import dataclass

from sqlalchemy import Engine, text


@dataclass
class DatabaseReport:
    database: str
    user: str
    postgres_version: str
    postgis_version: str | None
    can_create_tables: bool
    migration_revision: str | None

    @property
    def problems(self) -> list[str]:
        found = []
        if self.postgis_version is None:
            found.append(
                "PostGIS is not enabled in this database. As the database administrator run: "
                "CREATE EXTENSION postgis;"
            )
        if not self.can_create_tables:
            found.append("This database user cannot create tables, so migrations will fail.")
        return found


def inspect_database(engine: Engine) -> DatabaseReport:
    """Connect and report versions and permissions. Changes nothing (it rolls back its test)."""
    with engine.connect() as connection:
        database, user, version = connection.execute(
            text("SELECT current_database(), current_user, current_setting('server_version')")
        ).one()

        postgis = None
        try:
            with connection.begin_nested():
                postgis = connection.scalar(text("SELECT postgis_version()"))
        except Exception:
            postgis = None

        can_create = True
        try:
            with connection.begin_nested():
                connection.execute(text("CREATE TABLE _civicflow_permission_check (id int)"))
                connection.execute(text("DROP TABLE _civicflow_permission_check"))
        except Exception:
            can_create = False

        revision = None
        try:
            with connection.begin_nested():
                revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
        except Exception:
            revision = None
        connection.rollback()

    return DatabaseReport(
        database=database,
        user=user,
        postgres_version=version,
        postgis_version=str(postgis).split(" ")[0] if postgis else None,
        can_create_tables=can_create,
        migration_revision=revision,
    )
