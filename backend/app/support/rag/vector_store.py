"""Vector store abstractions, ChromaDB HTTP client wrapper, and in-memory store."""

from __future__ import annotations

import math
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from app.core.config import Settings

DEFAULT_COLLECTION_NAME = "municipal_policies"
DEFAULT_CHROMA_HOST = "localhost"
DEFAULT_CHROMA_PORT = 8001


class VectorStoreError(RuntimeError):
    """Raised when the vector store cannot be reached or fails an operation."""


@dataclass(frozen=True)
class VectorChunk:
    """Metadata stored alongside a chunk embedding in the vector index."""

    chunk_id: int
    document_id: int
    version_id: int
    chunk_index: int


@dataclass(frozen=True)
class VectorMatch:
    """Single vector search result with cosine similarity clamped to ``[0.0, 1.0]``."""

    chunk_id: int
    score: float
    metadata: dict[str, Any]


class VectorStoreAPI(Protocol):
    """Interface for dense vector indexing and similarity search."""

    def upsert_chunks(
        self,
        chunks: Sequence[VectorChunk],
        embeddings: Sequence[Sequence[float]],
    ) -> None:
        """Insert or update chunk embeddings and their version/document metadata."""
        ...

    def delete_version(self, version_id: int) -> None:
        """Delete all vectors belonging to ``version_id``."""
        ...

    def query(
        self,
        embedding: Sequence[float],
        *,
        active_version_ids: Sequence[int],
        top_k: int = 20,
    ) -> list[VectorMatch]:
        """Return top-k matches restricted to ``active_version_ids``."""
        ...

    def reset_collection(self) -> None:
        """Drop and recreate the collection for a full index rebuild."""
        ...


def _cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    if len(vec_a) != len(vec_b) or not vec_a:
        return 0.0
    dot = sum(float(a) * float(b) for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(float(a) * float(a) for a in vec_a))
    norm_b = math.sqrt(sum(float(b) * float(b) for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    similarity = dot / (norm_a * norm_b)
    return max(0.0, min(1.0, similarity))


def _clamp_cosine_from_distance(distance: float) -> float:
    return max(0.0, min(1.0, 1.0 - float(distance)))


class ChromaVectorStore:
    """ChromaDB HTTP vector store using cosine distance on ``municipal_policies``."""

    def __init__(
        self,
        *,
        host: str = DEFAULT_CHROMA_HOST,
        port: int = DEFAULT_CHROMA_PORT,
        collection_name: str = DEFAULT_COLLECTION_NAME,
    ) -> None:
        self.host = host
        self.port = port
        self.collection_name = collection_name
        self._client: Any | None = None
        self._collection: Any | None = None
        self._lock = threading.Lock()

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        with self._lock:
            if self._client is None:
                try:
                    import chromadb

                    self._client = chromadb.HttpClient(host=self.host, port=self.port)
                except Exception as exc:
                    raise VectorStoreError(
                        f"Failed to connect to ChromaDB at {self.host}:{self.port}: {exc}"
                    ) from exc
        return self._client

    def _get_collection(self) -> Any:
        if self._collection is not None:
            return self._collection
        client = self._get_client()
        with self._lock:
            if self._collection is None:
                try:
                    self._collection = client.get_or_create_collection(
                        name=self.collection_name,
                        metadata={"hnsw:space": "cosine"},
                    )
                except Exception as exc:
                    raise VectorStoreError(
                        f"Failed to access ChromaDB collection '{self.collection_name}': {exc}"
                    ) from exc
        return self._collection

    def upsert_chunks(
        self,
        chunks: Sequence[VectorChunk],
        embeddings: Sequence[Sequence[float]],
    ) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError(
                f"chunks ({len(chunks)}) and embeddings ({len(embeddings)}) must have equal length"
            )
        if not chunks:
            return
        collection = self._get_collection()
        ids = [str(chunk.chunk_id) for chunk in chunks]
        metadatas = [
            {
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
                "version_id": chunk.version_id,
                "chunk_index": chunk.chunk_index,
            }
            for chunk in chunks
        ]
        vectors = [[float(value) for value in emb] for emb in embeddings]
        try:
            collection.upsert(ids=ids, embeddings=vectors, metadatas=metadatas)
        except Exception as exc:
            raise VectorStoreError(f"Failed to upsert chunks into ChromaDB: {exc}") from exc

    def delete_version(self, version_id: int) -> None:
        collection = self._get_collection()
        try:
            collection.delete(where={"version_id": version_id})
        except Exception as exc:
            raise VectorStoreError(
                f"Failed to delete version {version_id} from ChromaDB: {exc}"
            ) from exc

    def query(
        self,
        embedding: Sequence[float],
        *,
        active_version_ids: Sequence[int],
        top_k: int = 20,
    ) -> list[VectorMatch]:
        if not active_version_ids or top_k <= 0:
            return []
        collection = self._get_collection()
        version_filter = [int(vid) for vid in active_version_ids]
        try:
            raw = collection.query(
                query_embeddings=[[float(value) for value in embedding]],
                n_results=top_k,
                where={"version_id": {"$in": version_filter}},
                include=["distances", "metadatas"],
            )
        except Exception as exc:
            raise VectorStoreError(f"Failed to query ChromaDB: {exc}") from exc

        ids_batch = raw.get("ids") or [[]]
        distances_batch = raw.get("distances") or [[]]
        metadatas_batch = raw.get("metadatas") or [[]]

        ids = ids_batch[0] if ids_batch else []
        distances = distances_batch[0] if distances_batch else []
        metadatas = metadatas_batch[0] if metadatas_batch else []

        matches: list[VectorMatch] = []
        for idx, id_str in enumerate(ids):
            dist = distances[idx] if idx < len(distances) else 1.0
            meta_raw = metadatas[idx] if idx < len(metadatas) and metadatas[idx] else {}
            meta = dict(meta_raw)
            chunk_id = int(meta.get("chunk_id", int(id_str)))
            score = _clamp_cosine_from_distance(float(dist))
            matches.append(VectorMatch(chunk_id=chunk_id, score=score, metadata=meta))

        matches.sort(key=lambda item: (-item.score, item.chunk_id))
        return matches

    def reset_collection(self) -> None:
        client = self._get_client()
        with self._lock:
            try:
                existing = client.list_collections()
                existing_names = {
                    col.name if hasattr(col, "name") else str(col) for col in existing
                }
                if self.collection_name in existing_names:
                    client.delete_collection(name=self.collection_name)
                self._collection = client.get_or_create_collection(
                    name=self.collection_name,
                    metadata={"hnsw:space": "cosine"},
                )
            except Exception as exc:
                self._collection = None
                raise VectorStoreError(
                    f"Failed to reset ChromaDB collection '{self.collection_name}': {exc}"
                ) from exc


class InMemoryVectorStore:
    """In-memory cosine similarity vector store for unit tests and offline evaluation."""

    def __init__(self) -> None:
        self._entries: dict[int, tuple[VectorChunk, list[float]]] = {}
        self._lock = threading.Lock()

    def upsert_chunks(
        self,
        chunks: Sequence[VectorChunk],
        embeddings: Sequence[Sequence[float]],
    ) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError(
                f"chunks ({len(chunks)}) and embeddings ({len(embeddings)}) must have equal length"
            )
        with self._lock:
            for chunk, embedding in zip(chunks, embeddings, strict=True):
                self._entries[chunk.chunk_id] = (chunk, [float(value) for value in embedding])

    def delete_version(self, version_id: int) -> None:
        with self._lock:
            to_delete = [
                chunk_id
                for chunk_id, (chunk, _) in self._entries.items()
                if chunk.version_id == version_id
            ]
            for chunk_id in to_delete:
                del self._entries[chunk_id]

    def query(
        self,
        embedding: Sequence[float],
        *,
        active_version_ids: Sequence[int],
        top_k: int = 20,
    ) -> list[VectorMatch]:
        if not active_version_ids or top_k <= 0:
            return []
        active_set = {int(vid) for vid in active_version_ids}
        query_vec = [float(value) for value in embedding]
        matches: list[VectorMatch] = []
        with self._lock:
            items = list(self._entries.values())
        for chunk, stored_vec in items:
            if chunk.version_id not in active_set:
                continue
            score = _cosine_similarity(query_vec, stored_vec)
            matches.append(
                VectorMatch(
                    chunk_id=chunk.chunk_id,
                    score=score,
                    metadata={
                        "chunk_id": chunk.chunk_id,
                        "document_id": chunk.document_id,
                        "version_id": chunk.version_id,
                        "chunk_index": chunk.chunk_index,
                    },
                )
            )
        matches.sort(key=lambda item: (-item.score, item.chunk_id))
        return matches[:top_k]

    def reset_collection(self) -> None:
        with self._lock:
            self._entries.clear()


def get_vector_store(settings: Settings) -> VectorStoreAPI:
    """Return a ChromaDB HTTP vector store configured from ``settings``."""
    raw_host = getattr(settings, "chroma_host", DEFAULT_CHROMA_HOST)
    host = str(raw_host).strip() if raw_host else DEFAULT_CHROMA_HOST
    raw_port = getattr(settings, "chroma_port", DEFAULT_CHROMA_PORT)
    port = int(raw_port) if raw_port is not None else DEFAULT_CHROMA_PORT
    return ChromaVectorStore(host=host, port=port)
