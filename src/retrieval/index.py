"""Persisted knowledge index with lexical (BM25) and dense (cosine) retrieval.

Dense search is exact cosine similarity over an in-memory NumPy matrix. At the
current corpus size (about a thousand chunks) this is faster than building an
approximate index and has no recall loss; FAISS or similar becomes worthwhile
only at a much larger scale and can sit behind the same ``search_dense`` call.

Hybrid fusion and reranking are deliberately absent: they are added only after
BM25 and dense retrieval are measured separately on a frozen query set.
"""

import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from src.retrieval.bm25 import BM25Index
from src.retrieval.corpus import CORPUS_VERSION, Chunk, corpus_checksum
from src.retrieval.embeddings import Embedder

INDEX_FORMAT = "knowledge-index-1"


class StaleIndexError(RuntimeError):
    """Persisted index no longer matches the corpus or embedding model."""


@dataclass(frozen=True)
class SearchFilter:
    """Restrict candidates before ranking. ``None`` means no restriction."""

    concepts: Collection[str] | None = None
    max_hint_level: int | None = None
    kinds: Collection[str] | None = None

    def mask(self, chunks: Sequence[Chunk]) -> np.ndarray:
        concepts = set(self.concepts) if self.concepts is not None else None
        kinds = set(self.kinds) if self.kinds is not None else None
        return np.array(
            [
                (concepts is None or bool(concepts.intersection(c.concepts)))
                and (self.max_hint_level is None or c.min_hint_level <= self.max_hint_level)
                and (kinds is None or c.kind in kinds)
                for c in chunks
            ],
            dtype=bool,
        )


@dataclass(frozen=True)
class SearchHit:
    chunk: Chunk
    score: float
    rank: int  # 1-based


class KnowledgeIndex:
    def __init__(
        self, chunks: Sequence[Chunk], embeddings: np.ndarray, embedder: Embedder
    ):
        if len(chunks) != embeddings.shape[0]:
            raise ValueError("One embedding row is required per chunk")
        if embeddings.shape[1] != embedder.dimension:
            raise ValueError("Embedding dimension does not match the embedder")
        self.chunks = tuple(chunks)
        self.embeddings = embeddings.astype(np.float32)
        self.embedder = embedder
        self.bm25 = BM25Index([c.text for c in self.chunks])
        self._positions = {c.chunk_id: i for i, c in enumerate(self.chunks)}

    @classmethod
    def build(cls, chunks: Sequence[Chunk], embedder: Embedder) -> "KnowledgeIndex":
        return cls(chunks, embedder.embed_documents([c.text for c in chunks]), embedder)

    def get(self, chunk_id: str) -> Chunk:
        return self.chunks[self._positions[chunk_id]]

    def _top_k(
        self, scores: np.ndarray, k: int, search_filter: SearchFilter | None
    ) -> list[SearchHit]:
        if k <= 0:
            raise ValueError("k must be positive")
        scores = scores.astype(float).copy()
        if search_filter is not None:
            scores[~search_filter.mask(self.chunks)] = -np.inf
        # Stable tie-break on corpus order keeps results deterministic.
        order = np.lexsort((np.arange(len(scores)), -scores))
        hits = []
        for i in order[:k]:
            if not np.isfinite(scores[i]):
                break
            hits.append(SearchHit(self.chunks[i], float(scores[i]), len(hits) + 1))
        return hits

    def search_bm25(
        self, query: str, k: int = 10, search_filter: SearchFilter | None = None
    ) -> list[SearchHit]:
        scores = self.bm25.scores(query)
        scores[scores <= 0] = -np.inf  # no lexical overlap is not a match
        return self._top_k(scores, k, search_filter)

    def search_dense(
        self, query: str, k: int = 10, search_filter: SearchFilter | None = None
    ) -> list[SearchHit]:
        return self._top_k(self.embeddings @ self.embedder.embed_query(query), k, search_filter)

    # ---- persistence -------------------------------------------------------

    def save(self, directory: Path) -> dict:
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / "chunks.jsonl").open("w", encoding="utf-8") as handle:
            for chunk in self.chunks:
                handle.write(json.dumps(chunk.to_json(), sort_keys=True) + "\n")
        np.save(directory / "embeddings.npy", self.embeddings)
        kinds: dict[str, int] = {}
        for chunk in self.chunks:
            kinds[chunk.kind] = kinds.get(chunk.kind, 0) + 1
        manifest = {
            "index_format": INDEX_FORMAT,
            "corpus_version": CORPUS_VERSION,
            "corpus_checksum": corpus_checksum(self.chunks),
            "embedding_model": self.embedder.name,
            "embedding_dimension": self.embedder.dimension,
            "chunk_count": len(self.chunks),
            "chunks_by_kind": dict(sorted(kinds.items())),
        }
        (directory / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        return manifest

    @classmethod
    def load(
        cls,
        directory: Path,
        embedder: Embedder,
        expected_chunks: Sequence[Chunk] | None = None,
    ) -> "KnowledgeIndex":
        """Load a saved index; refuse it if the model or corpus has changed."""
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        if manifest.get("index_format") != INDEX_FORMAT:
            raise StaleIndexError("Unsupported index format; rebuild the index")
        if manifest["embedding_model"] != embedder.name:
            raise StaleIndexError(
                f"Index was built with {manifest['embedding_model']}, not {embedder.name}"
            )
        with (directory / "chunks.jsonl").open(encoding="utf-8") as handle:
            chunks = [Chunk.from_json(json.loads(line)) for line in handle if line.strip()]
        if corpus_checksum(chunks) != manifest["corpus_checksum"]:
            raise StaleIndexError("Saved chunks do not match the manifest checksum")
        if expected_chunks is not None and (
            corpus_checksum(expected_chunks) != manifest["corpus_checksum"]
        ):
            raise StaleIndexError("Knowledge sources changed; rebuild the index")
        return cls(chunks, np.load(directory / "embeddings.npy"), embedder)
