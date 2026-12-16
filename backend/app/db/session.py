from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings

# One connection for each request that may run at once (see core/middleware.py). PostgreSQL
# allows 100 by default, which leaves room for a second API instance and the worker.
POOL_SIZE = 20
POOL_OVERFLOW = 20


@lru_cache
def get_engine() -> Engine:
    # pool_pre_ping drops connections the database has closed, e.g. after a restart.
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        pool_size=POOL_SIZE,
        max_overflow=POOL_OVERFLOW,
    )


def get_db() -> Iterator[Session]:
    """One session per request. Services commit; anything uncommitted is rolled back."""
    with Session(get_engine()) as session:
        yield session
