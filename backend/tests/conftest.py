"""Shared test setup.

Unit tests need nothing. Integration tests need a PostgreSQL database whose name ends in
``_test``, given in TEST_DATABASE_URL. That database is wiped and rebuilt on every run.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from dotenv import dotenv_values

# From the environment, or from the `.env` file in the repository root.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or dotenv_values(
    Path(__file__).resolve().parents[2] / ".env"
).get("TEST_DATABASE_URL")
TEST_JWT_SECRET = "test-only-secret-that-is-at-least-32-characters-long"

# Set before the app is imported, so settings load in test mode and never read a real .env.
os.environ["APP_ENV"] = "test"
os.environ["PLACES_LOOKUP_URL"] = ""  # tests never call OpenStreetMap
os.environ["JWT_SECRET"] = TEST_JWT_SECRET
os.environ["DATABASE_URL"] = TEST_DATABASE_URL or "postgresql+psycopg://unused@127.0.0.1:1/unused"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from argon2 import PasswordHasher  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import Engine, create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core import security  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.db.models import Department, User  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.workflow.runner import _ensure_checkpoint_schema  # noqa: E402

PASSWORD = "correct-horse-battery"

# Removes everything the application created, but keeps what PostGIS installed.
# (Dropping the whole schema would also remove the PostGIS extension, which an ordinary
# database user is not allowed to install again.)
RESET_SQL = """
DO $$
DECLARE r record;
BEGIN
    FOR r IN
        SELECT c.relname, c.relkind FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'S')
          AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = c.oid AND d.deptype = 'e')
          AND NOT (c.relkind = 'S' AND EXISTS (
              SELECT 1 FROM pg_depend d WHERE d.objid = c.oid AND d.deptype IN ('a', 'i')))
    LOOP
        EXECUTE format('DROP %s IF EXISTS public.%I CASCADE',
            CASE r.relkind WHEN 'S' THEN 'SEQUENCE' WHEN 'v' THEN 'VIEW'
                 WHEN 'm' THEN 'MATERIALIZED VIEW' ELSE 'TABLE' END, r.relname);
    END LOOP;
    FOR r IN
        SELECT p.oid::regprocedure AS signature FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public'
          AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')
    LOOP
        EXECUTE 'DROP FUNCTION ' || r.signature || ' CASCADE';
    END LOOP;
END $$;
"""


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if not os.environ.get("RUN_SARVAM_TESTS"):
        hold = pytest.mark.skip(
            reason="real Sarvam tests spend credits; set RUN_SARVAM_TESTS=1 to run them"
        )
        for item in items:
            if "sarvam" in item.keywords:
                item.add_marker(hold)
    if TEST_DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL is not set, so database tests cannot run")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True, scope="session")
def cheap_password_hashing() -> None:
    """Real argon2 settings are deliberately slow. Tests use the cheapest valid ones."""
    security._hasher = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    security._dummy_hash.cache_clear()


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "test",
        "database_url": os.environ["DATABASE_URL"],
        "jwt_secret": TEST_JWT_SECRET,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    assert TEST_DATABASE_URL
    database = make_url(TEST_DATABASE_URL).database or ""
    if not database.endswith("_test"):
        raise RuntimeError(
            f"Refusing to wipe database '{database}'. A test database name must end in '_test'."
        )
    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as connection:
        try:
            connection.execute(text("SELECT postgis_version()"))
        except Exception as error:
            raise RuntimeError(
                "PostGIS is not enabled in the test database. As the database administrator run: "
                "CREATE EXTENSION postgis;  (in the test database)"
            ) from error
        connection.execute(text(RESET_SQL))
    config = Config("alembic.ini")
    config.attributes["url"] = TEST_DATABASE_URL
    command.upgrade(config, "head")
    # Build the LangGraph checkpoint tables now, before any test holds its outer transaction open:
    # their CREATE INDEX CONCURRENTLY would otherwise wait on that transaction for ever.
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS langgraph_checkpoints CASCADE"))
    _ensure_checkpoint_schema(TEST_DATABASE_URL)
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """A session whose changes are all undone after the test.

    The code under test calls commit(); inside this wrapper that only releases a savepoint,
    and the outer transaction is rolled back at the end.
    """
    connection = engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    outer.rollback()
    connection.close()


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def client(db: Session, settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as test_client:
        yield test_client


# ----- helpers --------------------------------------------------------------------------------


def make_department(db: Session, name: str = "Roads", *, active: bool = True) -> Department:
    department = Department(name=name, is_active=active)
    db.add(department)
    db.flush()
    return department


def make_user(
    db: Session,
    email: str,
    role: str = "citizen",
    *,
    password: str | None = PASSWORD,
    department: Department | None = None,
    active: bool = True,
) -> User:
    if role == "officer" and department is None:
        department = make_department(db, f"Dept for {email}")
    user = User(
        email=email,
        password_hash=security.hash_password(password) if password else None,
        role=role,
        department_id=department.id if department else None,
        is_active=active,
    )
    db.add(user)
    db.flush()
    return user


def sign_in(client: TestClient, email: str, password: str = PASSWORD) -> None:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text


def csrf(client: TestClient) -> dict[str, str]:
    """The header a signed-in browser sends on data-changing requests."""
    return {"X-CSRF-Token": client.cookies.get("csrf_token") or ""}
