"""Hybrid BM25 + dense vector policy passage retriever with PostgreSQL verification."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models.knowledge import PolicyChunk, PolicyDocument, PolicyVersion
from app.support.rag.bm25 import ActiveBM25Cache
from app.support.rag.embeddings import EmbeddingError, EmbeddingModelAPI, get_embedding_model
from app.support.rag.fusion import reciprocal_rank_fusion
from app.support.rag.vector_store import VectorStoreAPI, VectorStoreError, get_vector_store

logger = logging.getLogger("app.rag.retriever")

RetrievalStatus = Literal["found", "none_found", "failed"]

_DEFAULT_BM25_CACHE = ActiveBM25Cache()


@dataclass(frozen=True)
class RetrievedPassage:
    """Verified policy passage with provenance metadata and retrieval scores."""

    chunk_id: int
    document_id: int
    document_title: str
    version_id: int
    version_label: str
    section: str | None
    heading_path: str | None
    page_start: int | None
    page_end: int | None
    text: str
    rrf_score: float
    vector_similarity: float
    bm25_score: float


@dataclass(frozen=True)
class RetrievalResult:
    """Outcome of a policy retrieval query."""

    status: RetrievalStatus
    passages: list[RetrievedPassage]
    error: str | None = None


def retrieve_policy_passages(
    session: Session,
    query: str,
    *,
    settings: Settings | None = None,
    vector_store: VectorStoreAPI | None = None,
    embedder: EmbeddingModelAPI | None = None,
    bm25_cache: ActiveBM25Cache | None = None,
    top_k: int = 5,
    candidate_k: int = 20,
    min_vector_similarity: float | None = None,
    min_bm25_score: float | None = None,
) -> RetrievalResult:
    """Retrieve and verify active policy passages using hybrid BM25 + vector RRF search."""
    if not query.strip() or top_k <= 0 or candidate_k <= 0:
        return RetrievalResult(status="none_found", passages=[])

    active_stmt = (
        select(PolicyVersion.id)
        .where(PolicyVersion.is_active.is_(True), PolicyVersion.status == "indexed")
        .order_by(PolicyVersion.id)
    )
    active_version_ids = [int(vid) for vid in session.scalars(active_stmt).all()]
    if not active_version_ids:
        return RetrievalResult(status="none_found", passages=[])

    resolved_settings = settings or get_settings()
    resolved_embedder = embedder or get_embedding_model(resolved_settings)
    resolved_vector_store = vector_store or get_vector_store(resolved_settings)
    resolved_bm25_cache = bm25_cache or _DEFAULT_BM25_CACHE
    if min_vector_similarity is None:
        min_vector_similarity = resolved_settings.rag_min_vector_similarity
    if min_bm25_score is None:
        min_bm25_score = resolved_settings.rag_min_bm25_score

    stale = session.scalars(
        select(PolicyVersion.id).where(
            PolicyVersion.id.in_(active_version_ids),
            PolicyVersion.embedding_model != resolved_embedder.model_name[:100],
        )
    ).first()
    if stale is not None:
        message = "The policy index was built with another embedding model. Rebuild it."
        logger.warning("policy_index_model_mismatch", extra={"version_id": stale})
        return RetrievalResult(status="failed", passages=[], error=message)

    try:
        query_embedding = resolved_embedder.embed_query(query)
    except (EmbeddingError, RuntimeError, OSError, ValueError) as exc:
        logger.warning("policy_query_embedding_failed", exc_info=exc)
        return RetrievalResult(status="failed", passages=[], error=str(exc))

    try:
        vector_matches = resolved_vector_store.query(
            query_embedding,
            active_version_ids=active_version_ids,
            top_k=candidate_k,
        )
    except VectorStoreError as exc:
        logger.warning("policy_vector_query_failed", exc_info=exc)
        return RetrievalResult(status="failed", passages=[], error=str(exc))

    bm25_matches = resolved_bm25_cache.search(session, query, top_k=candidate_k)

    vector_scores = {match.chunk_id: match.score for match in vector_matches}
    bm25_scores = {match.chunk_id: match.score for match in bm25_matches}

    fused = reciprocal_rank_fusion(
        [
            [match.chunk_id for match in vector_matches],
            [match.chunk_id for match in bm25_matches],
        ],
        k=60,
    )
    fused_ids = [chunk_id for chunk_id, _ in fused]
    if not fused_ids:
        return RetrievalResult(status="none_found", passages=[])

    rows_stmt = (
        select(PolicyChunk, PolicyVersion, PolicyDocument)
        .join(PolicyVersion, PolicyChunk.version_id == PolicyVersion.id)
        .join(PolicyDocument, PolicyVersion.document_id == PolicyDocument.id)
        .where(
            PolicyChunk.id.in_(fused_ids),
            PolicyVersion.is_active.is_(True),
            PolicyVersion.status == "indexed",
        )
    )
    rows_by_chunk_id = {
        int(chunk.id): (chunk, version, document)
        for chunk, version, document in session.execute(rows_stmt).all()
    }

    passages: list[RetrievedPassage] = []
    for chunk_id, rrf_score in fused:
        record = rows_by_chunk_id.get(chunk_id)
        if record is None:
            continue
        vec_sim = vector_scores.get(chunk_id, 0.0)
        bm25_sc = bm25_scores.get(chunk_id, 0.0)
        # A passage must clear BOTH floors. Keeping it when only one is met let everyday words
        # shared with an unrelated question (BM25) pull in passages that do not answer it.
        if vec_sim < min_vector_similarity or bm25_sc < min_bm25_score:
            continue

        chunk, version, document = record
        passages.append(
            RetrievedPassage(
                chunk_id=int(chunk.id),
                document_id=int(document.id),
                document_title=document.title,
                version_id=int(version.id),
                version_label=version.version_label,
                section=chunk.section,
                heading_path=chunk.heading_path,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                text=chunk.text,
                rrf_score=rrf_score,
                vector_similarity=vec_sim,
                bm25_score=bm25_sc,
            )
        )
        if len(passages) >= top_k:
            break

    if not passages:
        return RetrievalResult(status="none_found", passages=[])
    return RetrievalResult(status="found", passages=passages)
