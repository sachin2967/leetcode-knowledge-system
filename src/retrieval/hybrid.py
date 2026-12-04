"""Hybrid fusion and cross-encoder reranking on top of ``KnowledgeIndex``.

Settings are fixed before evaluation, from common defaults rather than tuning:
reciprocal rank fusion with k=60 (Cormack, Clarke and Buettcher, 2009) over the
top 50 of each retriever, and a cross-encoder that rescores the top 30 fused
candidates.
"""

from collections.abc import Sequence
from typing import Protocol

import numpy as np

from src.retrieval.index import KnowledgeIndex, SearchFilter, SearchHit

RRF_K = 60
FUSION_DEPTH = 50
RERANK_DEPTH = 30
DEFAULT_RERANKER_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[str]], k: int = RRF_K
) -> list[tuple[str, float]]:
    """Fuse ranked ID lists by summing 1 / (k + rank); ties keep first-seen order."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda pair: -pair[1])


def search_hybrid(
    index: KnowledgeIndex,
    query: str,
    k: int = 10,
    search_filter: SearchFilter | None = None,
    depth: int = FUSION_DEPTH,
) -> list[SearchHit]:
    lexical = [h.chunk.chunk_id for h in index.search_bm25(query, depth, search_filter)]
    dense = [h.chunk.chunk_id for h in index.search_dense(query, depth, search_filter)]
    fused = reciprocal_rank_fusion([lexical, dense])[:k]
    return [
        SearchHit(index.get(chunk_id), score, rank)
        for rank, (chunk_id, score) in enumerate(fused, start=1)
    ]


class Reranker(Protocol):
    name: str

    def score(self, query: str, documents: Sequence[str]) -> np.ndarray: ...


class FastEmbedReranker:
    """Local ONNX cross-encoder; scores each (query, chunk) pair jointly."""

    def __init__(self, model: str = DEFAULT_RERANKER_MODEL, cache_dir: str | None = None):
        try:
            from fastembed.rerank.cross_encoder import TextCrossEncoder
        except ImportError as exc:  # pragma: no cover - optional extra
            raise RuntimeError(
                "Install the retrieval extra: pip install -r requirements-rag.txt"
            ) from exc
        self.name = model
        self._model = TextCrossEncoder(model_name=model, cache_dir=cache_dir)

    def score(self, query: str, documents: Sequence[str]) -> np.ndarray:
        return np.fromiter(self._model.rerank(query, list(documents)), dtype=float)


class CachingReranker:
    """Memoise (query, document) scores; used when one query is scored many times."""

    def __init__(self, inner: Reranker):
        self.inner = inner
        self.name = inner.name
        self._cache: dict[tuple[str, str], float] = {}

    def score(self, query: str, documents: Sequence[str]) -> np.ndarray:
        missing = [d for d in dict.fromkeys(documents) if (query, d) not in self._cache]
        if missing:
            for doc, value in zip(missing, self.inner.score(query, missing), strict=True):
                self._cache[(query, doc)] = float(value)
        return np.array([self._cache[(query, d)] for d in documents])


def rerank(
    query: str,
    candidates: Sequence[SearchHit],
    reranker: Reranker,
    k: int = 10,
) -> list[SearchHit]:
    if not candidates:
        return []
    scores = reranker.score(query, [hit.chunk.text for hit in candidates])
    if len(scores) != len(candidates):
        raise ValueError("Reranker must return one score per candidate")
    # Stable on ties: earlier fused rank wins.
    order = sorted(range(len(candidates)), key=lambda i: (-scores[i], i))[:k]
    return [
        SearchHit(candidates[i].chunk, float(scores[i]), rank)
        for rank, i in enumerate(order, start=1)
    ]


def search_hybrid_reranked(
    index: KnowledgeIndex,
    query: str,
    reranker: Reranker,
    k: int = 10,
    search_filter: SearchFilter | None = None,
    depth: int = RERANK_DEPTH,
) -> list[SearchHit]:
    return rerank(query, search_hybrid(index, query, depth, search_filter), reranker, k)
