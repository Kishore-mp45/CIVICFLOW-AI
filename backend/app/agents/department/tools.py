"""Deterministic DB and RAG tools for the Department Agent (P8-T09)."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models.identity import Department
from app.db.models.reference import (
    AdministrativeArea,
    Category,
    DepartmentResponsibility,
)
from app.support.rag.retriever import RetrievedPassage, retrieve_policy_passages

logger = logging.getLogger("app.agents.department.tools")


def _build_area_chain(session: Session, area_id: int | None) -> list[tuple[int, str, str]]:
    """Return active ``(area_id, name, area_type)`` tuples from ``area_id`` up its parent chain."""
    if area_id is None:
        return []

    chain: list[tuple[int, str, str]] = []
    seen: set[int] = set()
    current_id: int | None = area_id

    while current_id is not None and current_id not in seen:
        seen.add(current_id)
        row = session.execute(
            select(
                AdministrativeArea.id,
                AdministrativeArea.name,
                AdministrativeArea.area_type,
                AdministrativeArea.parent_id,
                AdministrativeArea.is_active,
            ).where(AdministrativeArea.id == current_id)
        ).first()
        if row is None:
            break
        row_id, row_name, row_type, parent_id, is_active = row
        if bool(is_active):
            chain.append((int(row_id), str(row_name), str(row_type)))
        current_id = int(parent_id) if parent_id is not None else None

    return chain


def find_candidate_departments(
    session: Session,
    *,
    category_id: int | None,
    area_id: int | None,
) -> list[tuple[int, str]]:
    """Find active departments mapped to ``category_id`` at the finest matching area level.

    Checks active ``DepartmentResponsibility`` rows joined with ``Department.is_active == True``
    in order from ``area_id`` up its ancestor ``parent_id`` chain, falling back to
    ``area_id IS NULL``.
    """
    if category_id is None:
        return []

    area_ids_in_order: list[int | None] = [item[0] for item in _build_area_chain(session, area_id)]
    area_ids_in_order.append(None)

    for candidate_area_id in area_ids_in_order:
        stmt = (
            select(Department.id, Department.name)
            .join(
                DepartmentResponsibility,
                DepartmentResponsibility.department_id == Department.id,
            )
            .where(
                DepartmentResponsibility.category_id == category_id,
                DepartmentResponsibility.is_active.is_(True),
                Department.is_active.is_(True),
            )
            .order_by(Department.id.asc())
        )
        if candidate_area_id is None:
            stmt = stmt.where(DepartmentResponsibility.area_id.is_(None))
        else:
            stmt = stmt.where(DepartmentResponsibility.area_id == candidate_area_id)

        rows = session.execute(stmt).all()
        if rows:
            seen_ids: set[int] = set()
            candidates: list[tuple[int, str]] = []
            for dept_id, dept_name in rows:
                resolved_id = int(dept_id)
                if resolved_id in seen_ids:
                    continue
                seen_ids.add(resolved_id)
                candidates.append((resolved_id, str(dept_name)))
            return candidates

    return []


def get_category_name(session: Session, category_id: int | None) -> str | None:
    """Return the category name for ``category_id``, or ``None`` if unavailable."""
    if category_id is None:
        return None
    name = session.scalar(select(Category.name).where(Category.id == category_id))
    return str(name) if name is not None else None


def describe_jurisdiction(
    session: Session,
    *,
    area_id: int | None,
    address_text: str | None = None,
    verification: Mapping[str, Any] | None = None,
) -> str:
    """Build a concise jurisdiction summary without raw coordinates."""
    parts: list[str] = []
    chain = _build_area_chain(session, area_id)
    if chain:
        hierarchy = " > ".join(f"{name} ({area_type})" for _, name, area_type in chain)
        parts.append(f"Area hierarchy: {hierarchy}")
    elif verification:
        area_name = verification.get("area_name")
        area_type = verification.get("area_type")
        if area_name:
            label = f"{area_name} ({area_type})" if area_type else str(area_name)
            parts.append(f"Area: {label}")

    if verification and verification.get("jurisdiction_status"):
        parts.append(f"Jurisdiction status: {verification['jurisdiction_status']}")

    if address_text and address_text.strip():
        parts.append(f"Address: {address_text.strip()}")

    return "; ".join(parts) if parts else "Unknown / outside confirmed administrative areas"


def _passage_to_dict(passage: RetrievedPassage) -> dict[str, Any]:
    return {
        "chunk_id": int(passage.chunk_id),
        "document_id": int(passage.document_id),
        "document_title": passage.document_title,
        "version_id": int(passage.version_id),
        "version_label": passage.version_label,
        "section": passage.section,
        "heading_path": passage.heading_path,
        "page_start": passage.page_start,
        "page_end": passage.page_end,
        "text": passage.text,
        "rrf_score": float(passage.rrf_score),
        "vector_similarity": float(passage.vector_similarity),
        "bm25_score": float(passage.bm25_score),
    }


def retrieve_routing_policies(
    session: Session,
    *,
    query: str,
    settings: Settings,
) -> tuple[list[dict[str, Any]], set[int], str | None]:
    """Retrieve municipal policy passages for department routing without raising on RAG outages.

    Returns ``(passages, retrieved_chunk_ids, retrieval_error)``.
    """
    if not query.strip():
        return [], set(), None

    try:
        result = retrieve_policy_passages(session, query, settings=settings)
    except Exception as exc:
        logger.warning("department_policy_retrieval_exception", exc_info=exc)
        return [], set(), str(exc) or type(exc).__name__

    if result.status == "failed":
        return [], set(), result.error or "Policy retrieval failed."
    if result.status == "none_found" or not result.passages:
        return [], set(), None

    passages = [_passage_to_dict(passage) for passage in result.passages]
    chunk_ids = {int(passage["chunk_id"]) for passage in passages}
    return passages, chunk_ids, None
