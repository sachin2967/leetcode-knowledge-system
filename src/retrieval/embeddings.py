"""Text embedders behind one small protocol.

``FastEmbedEmbedder`` runs a small ONNX sentence model locally (no PyTorch, no
API key, no text leaves the machine). ``HashingEmbedder`` is a deterministic
stand-in for tests and offline smoke runs; it is not a semantic model.
"""

import hashlib
from collections.abc import Sequence
from typing import Protocol

import numpy as np

from src.retrieval.bm25 import tokenize

DEFAULT_EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"


class Embedder(Protocol):
    name: str
    dimension: int

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray: ...

    def embed_query(self, text: str) -> np.ndarray: ...


def normalize_rows(matrix: np.ndarray) -> np.ndarray:
    matrix = np.asarray(matrix, dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    return matrix / np.where(norms == 0, 1, norms)


class FastEmbedEmbedder:
    """Local ONNX embedding model; downloads weights once into the cache dir."""

    def __init__(
        self, model: str = DEFAULT_EMBEDDING_MODEL, cache_dir: str | None = None
    ):
        try:
            from fastembed import TextEmbedding
        except ImportError as exc:  # pragma: no cover - depends on optional extra
            raise RuntimeError(
                "Install the retrieval extra: pip install -r requirements-rag.txt"
            ) from exc
        self.name = model
        self._model = TextEmbedding(model_name=model, cache_dir=cache_dir)
        self.dimension = int(self.embed_query("dimension probe").shape[0])

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        return normalize_rows(np.stack(list(self._model.passage_embed(list(texts)))))

    def embed_query(self, text: str) -> np.ndarray:
        # query_embed applies the model's query instruction prefix where needed.
        return normalize_rows(next(iter(self._model.query_embed([text]))))


class HashingEmbedder:
    """Feature-hashed bag of words: deterministic, dependency-free, test-only."""

    def __init__(self, dimension: int = 256):
        self.name = f"hashing-bow-{dimension}"
        self.dimension = dimension

    def _vector(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dimension, dtype=np.float32)
        for token in tokenize(text):
            bucket = int.from_bytes(hashlib.blake2b(token.encode()).digest()[:4], "big")
            vector[bucket % self.dimension] += 1.0
        return vector

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        return normalize_rows(np.stack([self._vector(t) for t in texts]))

    def embed_query(self, text: str) -> np.ndarray:
        return normalize_rows(self._vector(text))
