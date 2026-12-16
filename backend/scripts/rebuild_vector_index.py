"""Rebuild the ChromaDB policy vector index from PostgreSQL ``PolicyChunk`` rows.

Run from the backend folder:
  uv run python scripts/rebuild_vector_index.py
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models.knowledge import PolicyChunk, PolicyVersion
from app.db.session import get_engine
from app.support.rag.embeddings import EmbeddingError, EmbeddingModelAPI, get_embedding_model
from app.support.rag.vector_store import (
    VectorChunk,
    VectorStoreAPI,
    VectorStoreError,
    get_vector_store,
)


def rebuild_vector_index(
    session: Session,
    *,
    settings: Settings | None = None,
    embedder: EmbeddingModelAPI | None = None,
    vector_store: VectorStoreAPI | None = None,
    batch_size: int = 64,
) -> int:
    """Reset the vector collection and upsert embeddings for indexed policy chunks."""
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")

    resolved_settings = settings or get_settings()
    resolved_embedder = embedder or get_embedding_model(resolved_settings)
    resolved_store = vector_store or get_vector_store(resolved_settings)

    stmt = (
        select(PolicyChunk, PolicyVersion.document_id)
        .join(PolicyVersion, PolicyChunk.version_id == PolicyVersion.id)
        .where(PolicyVersion.status == "indexed")
        .order_by(PolicyVersion.id, PolicyChunk.chunk_index, PolicyChunk.id)
    )
    rows = [(chunk, int(doc_id)) for chunk, doc_id in session.execute(stmt).all()]

    resolved_store.reset_collection()
    if not rows:
        return 0

    total = 0
    for start in range(0, len(rows), batch_size):
        batch = rows[start : start + batch_size]
        texts = [chunk.text for chunk, _ in batch]
        embeddings = resolved_embedder.embed_documents(texts)
        vector_chunks = [
            VectorChunk(
                chunk_id=int(chunk.id),
                document_id=doc_id,
                version_id=int(chunk.version_id),
                chunk_index=int(chunk.chunk_index),
            )
            for chunk, doc_id in batch
        ]
        resolved_store.upsert_chunks(vector_chunks, embeddings)
        total += len(batch)

    session.execute(
        update(PolicyVersion)
        .where(PolicyVersion.status == "indexed")
        .values(embedding_model=resolved_embedder.model_name[:100])
    )
    session.commit()
    return total


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Rebuild the ChromaDB vector index from indexed policy chunks."
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=64,
        help="Number of chunks to embed and upsert per batch (default: 64).",
    )
    args = parser.parse_args()

    if args.batch_size <= 0:
        print("--batch-size must be a positive integer.", file=sys.stderr)
        return 1

    settings = get_settings()
    try:
        with Session(get_engine()) as session:
            count = rebuild_vector_index(
                session,
                settings=settings,
                batch_size=args.batch_size,
            )
    except (VectorStoreError, EmbeddingError, ValueError) as exc:
        print(f"Vector index rebuild failed: {exc}", file=sys.stderr)
        return 1

    print(f"Vector index rebuilt: {count} chunks upserted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
