"""Check the database connection, PostGIS and permissions before running migrations.

Run from the backend folder:   uv run python scripts/check_database.py
Checks DATABASE_URL, and TEST_DATABASE_URL too if it is set. Changes nothing.
"""

import sys

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.db.health import inspect_database


def check(label: str, url: str) -> bool:
    print(f"\n{label}")
    try:
        report = inspect_database(create_engine(url))
    except SQLAlchemyError as error:
        reason = str(error.__cause__ or error).splitlines()[0]
        print(f"  CANNOT CONNECT: {reason}")
        return False
    print(f"  database: {report.database} (signed in as {report.user})")
    print(f"  PostgreSQL {report.postgres_version}")
    print(f"  PostGIS: {report.postgis_version or 'NOT ENABLED'}")
    print(f"  can create tables: {'yes' if report.can_create_tables else 'NO'}")
    print(f"  migrations applied up to: {report.migration_revision or '(none yet)'}")
    for problem in report.problems:
        print(f"  PROBLEM: {problem}")
    return not report.problems


def main() -> int:
    settings = get_settings()
    ok = check("Application database (DATABASE_URL)", settings.database_url)
    test_url = settings.test_database_url
    if test_url:
        ok = check("Test database (TEST_DATABASE_URL)", test_url) and ok
    print("\nAll good." if ok else "\nFix the problems above, then run this again.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
