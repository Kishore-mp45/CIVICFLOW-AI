"""Embedding model abstractions, BGE-M3 wrapper, and deterministic test fake."""

from __future__ import annotations

import hashlib
import math
import re
import struct
import threading
from collections.abc import Sequence
from functools import lru_cache
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from app.core.config import Settings

DEFAULT_EMBEDDING_MODEL = "BAAI/bge-m3"
_WORD_RE = re.compile(r"\w+", flags=re.UNICODE)


class EmbeddingError(RuntimeError):
    """Raised when an embedding model fails to load or encode text."""


class EmbeddingModelAPI(Protocol):
    """Interface for dense text embedding models producing unit-normalized vectors."""

    @property
    def model_name(self) -> str:
        """Identifier of the underlying embedding model."""
        ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch of policy passages."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a single search query."""
        ...


def _l2_normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        if not vector:
            return []
        normalized = [0.0] * len(vector)
        normalized[0] = 1.0
        return normalized
    return [value / norm for value in vector]


class BgeM3EmbeddingModel:
    """Lazy-loading SentenceTransformer wrapper (default ``BAAI/bge-m3``)."""

    def __init__(
        self,
        model_name: str = DEFAULT_EMBEDDING_MODEL,
        *,
        device: str | None = None,
    ) -> None:
        self.model_name = model_name
        self._device = device
        self._model: Any | None = None
        self._lock = threading.Lock()

    def _get_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                try:
                    from sentence_transformers import (
                        SentenceTransformer,
                    )

                    kwargs: dict[str, Any] = {}
                    if self._device is not None:
                        kwargs["device"] = self._device
                    self._model = SentenceTransformer(self.model_name, **kwargs)
                except Exception as exc:
                    raise EmbeddingError(
                        f"Failed to load embedding model '{self.model_name}': {exc}"
                    ) from exc
        return self._model

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._get_model()
        try:
            encoded = model.encode(
                list(texts),
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            return [_l2_normalize([float(val) for val in row]) for row in encoded]
        except Exception as exc:
            raise EmbeddingError(
                f"Failed to encode documents with '{self.model_name}': {exc}"
            ) from exc

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


class FakeEmbeddingModel:
    """Deterministic SHA-256 hash-based unit vectors for offline tests and evaluation."""

    def __init__(
        self,
        *,
        dimensions: int = 64,
        model_name: str = "fake-sha256-64",
    ) -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive")
        self.dimensions = dimensions
        self.model_name = model_name

    def _project_seed(self, seed: str) -> list[float]:
        values: list[float] = []
        block = 0
        while len(values) < self.dimensions:
            digest = hashlib.sha256(f"{seed}:{block}".encode()).digest()
            # 16 signed 16-bit ints per 32-byte SHA-256 digest
            shorts = struct.unpack(">16h", digest)
            for item in shorts:
                values.append(item / 32768.0)
                if len(values) == self.dimensions:
                    break
            block += 1
        return values

    def _embed_one(self, text: str) -> list[float]:
        tokens = _WORD_RE.findall(text.lower())
        seeds = tokens if tokens else [text]
        accumulator = [0.0] * self.dimensions
        for seed in seeds:
            projected = self._project_seed(seed)
            for idx, value in enumerate(projected):
                accumulator[idx] += value
        return _l2_normalize(accumulator)

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)


@lru_cache(maxsize=2)
def _shared_bge(model_name: str) -> BgeM3EmbeddingModel:
    """One loaded model per process: loading it takes seconds and gigabytes."""
    return BgeM3EmbeddingModel(model_name=model_name)


def get_embedding_model(settings: Settings) -> EmbeddingModelAPI:
    """Return the configured embedding model (defaulting to ``BAAI/bge-m3``)."""
    raw_name = getattr(settings, "rag_embedding_model", DEFAULT_EMBEDDING_MODEL)
    model_name = str(raw_name).strip() if raw_name else DEFAULT_EMBEDDING_MODEL
    if not model_name:
        model_name = DEFAULT_EMBEDDING_MODEL
    if model_name.lower() == "fake" or model_name.lower().startswith("fake-"):
        return FakeEmbeddingModel(model_name=model_name)
    return _shared_bge(model_name)
