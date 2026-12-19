"""Tools for the Resolution Agent (P8-T10): RAG policy retrieval and label lookups."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models.identity import Department
from app.db.models.reference import AdministrativeArea, Category
from app.support.rag.retriever import RetrievalResult, retrieve_policy_passages

logger = logging.getLogger("app.agents.resolution.tools")


def retrieve_sop_passages(
    session: Session,
    *,
    query: str,
    settings: Settings,
) -> tuple[list[dict[str, Any]], set[int], str | None]:
    """Retrieve approved municipal policy passages via hybrid RAG search.

    Returns ``(passages, retrieved_chunk_ids, error_message)``. Missing matches
    yield ``([], set(), None)``; retrieval failures yield ``([], set(), error)``
    without raising so the agent can still draft a fallback work order for review.
    """
    try:
        result: RetrievalResult = retrieve_policy_passages(
            session,
            query,
            settings=settings,
        )
    except Exception as exc:
        logger.warning("resolution_policy_retrieval_exception", exc_info=exc)
        return [], set(), str(exc) or type(exc).__name__
    if result.status == "failed":
        return [], set(), result.error or "Policy retrieval failed."
    if result.status == "none_found" or not result.passages:
        return [], set(), None

    passages: list[dict[str, Any]] = []
    chunk_ids: set[int] = set()
    for passage in result.passages:
        chunk_id = int(passage.chunk_id)
        chunk_ids.add(chunk_id)
        passages.append(
            {
                "chunk_id": chunk_id,
                "document_id": int(passage.document_id),
                "document_title": passage.document_title,
                "version_id": int(passage.version_id),
                "version_label": passage.version_label,
                "section": passage.section,
                "heading_path": passage.heading_path,
                "page_start": passage.page_start,
                "page_end": passage.page_end,
                "text": passage.text,
                "rrf_score": passage.rrf_score,
                "vector_similarity": passage.vector_similarity,
                "bm25_score": passage.bm25_score,
            }
        )
    return passages, chunk_ids, None


def get_category_name(session: Session, category_id: int) -> str | None:
    """Look up a Category's name by ID, returning None if unavailable."""
    name = session.scalar(select(Category.name).where(Category.id == category_id))
    return name if isinstance(name, str) and name.strip() else None


def get_department_name(session: Session, department_id: int) -> str | None:
    """Look up a Department's name by ID, returning None if unavailable."""
    name = session.scalar(select(Department.name).where(Department.id == department_id))
    return name if isinstance(name, str) and name.strip() else None


def get_area_name(session: Session, area_id: int) -> str | None:
    """Look up an AdministrativeArea's name by ID, returning None if unavailable."""
    name = session.scalar(select(AdministrativeArea.name).where(AdministrativeArea.id == area_id))
    return name if isinstance(name, str) and name.strip() else None
