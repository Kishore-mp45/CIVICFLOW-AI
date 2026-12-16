"""BM25 keyword index and active-version PostgreSQL cache."""

from __future__ import annotations

import math
import threading
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.knowledge import PolicyChunk, PolicyVersion

# Filler words would otherwise make any English question look relevant to any English policy.
_STOPWORDS = frozenset(
    """a about an and any are as at be been by can do does for from has have how i if in into is it
    its may more must my no not of on or our should so than that the their then there these this
    those to was we were what when where which who why will with within would you your""".split()  # noqa: SIM905
)
_JOINERS = {"\u200c", "\u200d"}  # used inside words in Malayalam, among others


def tokenize(text: str) -> list[str]:
    """Lowercase words in any script, without English filler words.

    The regex ``\\w`` leaves out combining marks, which would cut Tamil, Hindi, Malayalam and
    Telugu words apart, so letters, marks and numbers are picked by Unicode category instead.
    """
    cleaned = "".join(
        char if unicodedata.category(char)[0] in "LMN" or char in _JOINERS else " "
        for char in text.lower()
    )
    return [word for word in cleaned.split() if word not in _STOPWORDS]


def _bm25_model(corpus: list[list[str]]) -> Any:
    """BM25 with Lucene's word weighting, which stays positive in a small collection.

    The library's own weighting is zero for a word found in half of the passages, so a
    knowledge base with only a few passages would never match anything.
    """
    from rank_bm25 import BM25Okapi  # type: ignore[import-untyped]

    class LuceneWeighted(BM25Okapi):  # type: ignore[misc]
        def _calc_idf(self, nd: dict[str, int]) -> None:
            for word, found_in in nd.items():
                ratio = (self.corpus_size - found_in + 0.5) / (found_in + 0.5)
                self.idf[word] = math.log(1 + ratio)

    return LuceneWeighted(corpus)


@dataclass(frozen=True)
class BM25Match:
    """Single BM25 keyword search match."""

    chunk_id: int
    score: float


class BM25Index:
    """In-memory BM25Okapi index over ``(chunk_id, text)`` pairs."""

    def __init__(self) -> None:
        self._chunk_ids: list[int] = []
        self._bm25: Any | None = None

    def build(self, chunks: Sequence[tuple[int, str]]) -> None:
        """Build or rebuild the BM25 index from ``(chunk_id, text)`` tuples."""
        self._chunk_ids = [int(chunk_id) for chunk_id, _ in chunks]
        if not self._chunk_ids:
            self._bm25 = None
            return

        tokenized_corpus = [tokenize(text) for _, text in chunks]
        if all(not tokens for tokens in tokenized_corpus):
            self._bm25 = None
            return

        self._bm25 = _bm25_model(tokenized_corpus)

    def search(self, query: str, *, top_k: int = 20) -> list[BM25Match]:
        """Search the index and return up to ``top_k`` positive-scoring matches."""
        if self._bm25 is None or top_k <= 0 or not self._chunk_ids:
            return []

        query_tokens = tokenize(query)
        if not query_tokens:
            return []

        scores = self._bm25.get_scores(query_tokens)
        matches = [
            BM25Match(chunk_id=chunk_id, score=float(score))
            for chunk_id, score in zip(self._chunk_ids, scores, strict=True)
            if float(score) > 0.0
        ]
        matches.sort(key=lambda item: (-item.score, item.chunk_id))
        return matches[:top_k]


class ActiveBM25Cache:
    """Caches a ``BM25Index`` keyed by the sorted tuple of active indexed ``PolicyVersion.id``s."""

    def __init__(self) -> None:
        self._version_signature: tuple[int, ...] = ()
        self._initialized = False
        self._index = BM25Index()
        self._lock = threading.Lock()

    @property
    def version_signature(self) -> tuple[int, ...]:
        """Tuple of active indexed ``PolicyVersion.id``s represented by the cached index."""
        with self._lock:
            return self._version_signature

    def invalidate(self) -> None:
        """Clear the cached signature so the next query rebuilds from PostgreSQL."""
        with self._lock:
            self._version_signature = ()
            self._initialized = False
            self._index = BM25Index()

    def get_index(self, session: Session) -> BM25Index:
        """Return a fresh ``BM25Index``, rebuilding whenever active indexed versions change."""
        active_ids_stmt = (
            select(PolicyVersion.id)
            .where(PolicyVersion.is_active.is_(True), PolicyVersion.status == "indexed")
            .order_by(PolicyVersion.id)
        )
        active_signature = tuple(int(vid) for vid in session.scalars(active_ids_stmt).all())

        with self._lock:
            if self._initialized and active_signature == self._version_signature:
                return self._index

        if not active_signature:
            new_index = BM25Index()
        else:
            chunks_stmt = (
                select(PolicyChunk.id, PolicyChunk.text)
                .where(PolicyChunk.version_id.in_(active_signature))
                .order_by(PolicyChunk.version_id, PolicyChunk.chunk_index, PolicyChunk.id)
            )
            rows = [(int(cid), str(text)) for cid, text in session.execute(chunks_stmt).all()]
            new_index = BM25Index()
            new_index.build(rows)

        with self._lock:
            self._version_signature = active_signature
            self._initialized = True
            self._index = new_index
            return self._index

    def search(self, session: Session, query: str, *, top_k: int = 20) -> list[BM25Match]:
        """Ensure the cache matches active PostgreSQL versions and run BM25 search."""
        index = self.get_index(session)
        return index.search(query, top_k=top_k)
