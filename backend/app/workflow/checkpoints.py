"""PostgreSQL LangGraph checkpointing setup and connection lifecycle (P9-T02).

Checkpoint tables are managed exclusively by ``langgraph-checkpoint-postgres`` inside
their own schema (``langgraph_checkpoints``) and are kept separate from business records
and the audit trail (SYSTEM_ARCHITECTURE.md Section 7.4).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import sql
from psycopg.rows import DictRow, dict_row

CHECKPOINT_SCHEMA = "langgraph_checkpoints"

_IDENTIFIER_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,62}$")


def _validate_schema_name(schema: str) -> str:
    if not _IDENTIFIER_RE.match(schema):
        raise ValueError(f"Invalid PostgreSQL schema name: {schema!r}")
    return schema


def libpq_dsn(database_url: str) -> str:
    """Convert a SQLAlchemy database URL into a libpq/psycopg connection string."""
    cleaned = database_url.strip()
    if not cleaned:
        raise ValueError("database_url must not be empty.")
    if cleaned.startswith("postgresql+psycopg://"):
        return "postgresql://" + cleaned.removeprefix("postgresql+psycopg://")
    if cleaned.startswith("postgresql+psycopg2://"):
        return "postgresql://" + cleaned.removeprefix("postgresql+psycopg2://")
    return cleaned


def _configure_connection_schema(conn: psycopg.Connection[DictRow], schema: str) -> None:
    validated = _validate_schema_name(schema)
    conn.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(validated)))


def setup_checkpoint_schema(database_url: str, *, schema: str = CHECKPOINT_SCHEMA) -> None:
    """Create the checkpoint schema if missing and run LangGraph ``PostgresSaver`` migrations."""
    validated = _validate_schema_name(schema)
    dsn = libpq_dsn(database_url)
    with psycopg.Connection.connect(
        dsn,
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
    ) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(validated)))
        _configure_connection_schema(conn, validated)
        saver = PostgresSaver(conn)
        saver.setup()


@contextmanager
def postgres_checkpointer(
    database_url: str,
    *,
    schema: str = CHECKPOINT_SCHEMA,
    pipeline: bool = False,
) -> Iterator[PostgresSaver]:
    """Yield a configured ``PostgresSaver`` bound to ``schema``."""
    validated = _validate_schema_name(schema)
    dsn = libpq_dsn(database_url)
    with psycopg.Connection.connect(
        dsn,
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
    ) as conn:
        _configure_connection_schema(conn, validated)
        if pipeline:
            with conn.pipeline() as pipe:
                yield PostgresSaver(conn, pipe=pipe)
        else:
            yield PostgresSaver(conn)


__all__ = [
    "CHECKPOINT_SCHEMA",
    "libpq_dsn",
    "postgres_checkpointer",
    "setup_checkpoint_schema",
]
