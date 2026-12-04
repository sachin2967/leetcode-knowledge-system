import json
from pathlib import Path

import numpy as np
import pytest

from src.evaluation.retrieval_eval import (
    concept_hit_at_k,
    judgments,
    mrr_at_k,
    ndcg_at_k,
    recall_at_k,
    summarize,
)
from src.retrieval.corpus import Chunk
from src.retrieval.embeddings import HashingEmbedder
from src.retrieval.hybrid import (
    reciprocal_rank_fusion,
    rerank,
    search_hybrid,
    search_hybrid_reranked,
)
from src.retrieval.index import KnowledgeIndex, SearchFilter, SearchHit

ROOT = Path(__file__).resolve().parents[1]
QUERIES = json.loads((ROOT / "data/sample/retrieval_queries_v1.json").read_text("utf-8"))


def _chunk(chunk_id, kind="concept_note", concepts=("stack",), section="Recognition",
           level=1, problem_id=None):
    return Chunk(chunk_id, kind, f"text about {chunk_id} {' '.join(concepts)}",
                 tuple(concepts), section, level, "test", problem_id)


CHUNKS = [
    _chunk("concept:stack:recognition"),
    _chunk("concept:stack:invariant", section="Invariant", level=3),
    _chunk("concept:stack:pitfalls", section="Pitfalls", level=4),
    _chunk("concept:heap:recognition", concepts=("heap_priority_queue",)),
    _chunk("problem:20", kind="problem_card", section="Key insight", level=2, problem_id=20),
    _chunk("problem:21", kind="problem_card", section="Key insight", level=2, problem_id=21),
]


def test_frozen_query_set_is_well_formed() -> None:
    queries = QUERIES["queries"]
    assert len(queries) == 62
    assert len({q["query_id"] for q in queries}) == len(queries)
    assert sum(q["split"] == "test" for q in queries) == 40
    assert all(1 <= q["level"] <= 4 and q["concepts"] for q in queries)


def test_judgments_follow_rubric_and_respect_hint_level() -> None:
    query = {"concepts": ["stack"], "intent_section": "Invariant", "level": 3,
             "anchor_problem": 20}
    assert judgments(query, CHUNKS) == {
        "concept:stack:recognition": 1,
        "concept:stack:invariant": 2,
        "problem:20": 2,
    }
    level_one = {**query, "level": 1}
    assert judgments(level_one, CHUNKS) == {"concept:stack:recognition": 1}


def test_metrics_on_a_known_ranking() -> None:
    relevance = {"a": 2, "b": 1, "c": 2}
    ranked = ["x", "a", "b", "c"]
    assert mrr_at_k(ranked, relevance) == pytest.approx(0.5)
    assert recall_at_k(ranked, relevance, 2) == pytest.approx(0.5)
    assert recall_at_k(ranked, relevance, 5) == pytest.approx(1.0)
    assert concept_hit_at_k(ranked, relevance, 1) == 0.0
    assert concept_hit_at_k(ranked, relevance, 3) == 1.0
    assert ndcg_at_k(["a", "c", "b"], relevance) == pytest.approx(1.0)
    assert 0 < ndcg_at_k(ranked, relevance) < 1
    assert ndcg_at_k(ranked, {}) == 0.0


def test_reciprocal_rank_fusion_rewards_agreement() -> None:
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["b", "a", "d"]], k=60)
    assert [item for item, _ in fused][:2] in (["a", "b"], ["b", "a"])
    assert fused[0][1] == pytest.approx(1 / 61 + 1 / 62)
    assert {item for item, _ in fused} == {"a", "b", "c", "d"}
    assert fused[-1][1] == pytest.approx(1 / 63)


class _PreferIds:
    name = "fake-reranker"

    def __init__(self, preferred: str):
        self.preferred = preferred

    def score(self, query, documents):
        return np.array([1.0 if self.preferred in d else 0.0 for d in documents])


def test_rerank_reorders_candidates_stably() -> None:
    hits = [SearchHit(c, 0.0, i + 1) for i, c in enumerate(CHUNKS[:3])]
    reranked = rerank("q", hits, _PreferIds("pitfalls"), k=3)
    assert [h.chunk.chunk_id for h in reranked] == [
        "concept:stack:pitfalls", "concept:stack:recognition", "concept:stack:invariant"
    ]
    assert [h.rank for h in reranked] == [1, 2, 3]
    assert rerank("q", [], _PreferIds("x")) == []


def test_hybrid_search_respects_filters() -> None:
    index = KnowledgeIndex.build(CHUNKS, HashingEmbedder())
    level_one = SearchFilter(max_hint_level=1)
    for hits in (
        search_hybrid(index, "stack invariant pitfalls", 10, level_one),
        search_hybrid_reranked(index, "stack", _PreferIds("heap"), 10, level_one),
    ):
        assert hits
        assert all(h.chunk.min_hint_level == 1 for h in hits)


def test_summarize_reports_paired_deltas_against_baseline() -> None:
    rows = [
        {"methods": {m: {"ndcg_at_10": v, "recall_at_5": v, "recall_at_10": v,
                          "mrr_at_10": v, "concept_hit_at_3": v}
                     for m, v in (("bm25", base), ("dense", base + delta))}}
        for base, delta in ((0.5, 0.2), (0.4, 0.0), (0.9, -0.1))
    ]
    summary = summarize(rows, "bm25")
    paired = summary["methods"]["dense"]["paired_vs_bm25"]
    assert (paired["wins"], paired["ties"], paired["losses"]) == (1, 1, 1)
    assert paired["ndcg_at_10_delta"]["mean"] == pytest.approx(0.0333, abs=1e-4)
    assert "paired_vs_bm25" not in summary["methods"]["bm25"]
    assert summarize([], "bm25") == {"query_count": 0, "methods": {}}
