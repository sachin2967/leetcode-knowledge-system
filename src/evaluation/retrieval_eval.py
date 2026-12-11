"""Judgments, metrics, and paired comparisons for knowledge retrieval.

Relevance follows the rubric frozen in ``data/sample/retrieval_queries_v1.json``.
It is derived from each query's hand-assigned gold concepts, intent section,
and anchor problem; retrievers see only the query text and the hint-level
filter, never the gold labels.
"""

from collections.abc import Sequence
from math import isclose, log2
from random import Random
from statistics import mean, quantiles

from src.retrieval.corpus import Chunk

PRIMARY = "ndcg_at_10"
METRICS = (PRIMARY, "recall_at_5", "recall_at_10", "mrr_at_10", "concept_hit_at_3")
BOOTSTRAP_SEED = 42
BOOTSTRAP_RESAMPLES = 10_000


def judgments(query: dict, chunks: Sequence[Chunk]) -> dict[str, int]:
    """Graded relevance over the chunks this query's hint level may see."""
    gold = set(query["concepts"])
    relevance: dict[str, int] = {}
    for chunk in chunks:
        if chunk.min_hint_level > query["level"]:
            continue
        if chunk.kind == "problem_card":
            if chunk.problem_id == query.get("anchor_problem"):
                relevance[chunk.chunk_id] = 2
        elif gold.intersection(chunk.concepts):
            relevance[chunk.chunk_id] = 2 if chunk.section == query["intent_section"] else 1
    return relevance


def ndcg_at_k(ranked: Sequence[str], relevance: dict[str, int], k: int = 10) -> float:
    dcg = sum(
        (2 ** relevance.get(item, 0) - 1) / log2(i + 2) for i, item in enumerate(ranked[:k])
    )
    ideal = sorted(relevance.values(), reverse=True)[:k]
    idcg = sum((2**grade - 1) / log2(i + 2) for i, grade in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def recall_at_k(ranked: Sequence[str], relevance: dict[str, int], k: int) -> float:
    """Recall of grade-2 (directly useful) chunks."""
    targets = {item for item, grade in relevance.items() if grade == 2}
    return len(targets.intersection(ranked[:k])) / len(targets) if targets else 0.0


def mrr_at_k(ranked: Sequence[str], relevance: dict[str, int], k: int = 10) -> float:
    """Reciprocal rank of the first grade-2 chunk."""
    for i, item in enumerate(ranked[:k], start=1):
        if relevance.get(item, 0) == 2:
            return 1.0 / i
    return 0.0


def concept_hit_at_k(ranked: Sequence[str], relevance: dict[str, int], k: int = 3) -> float:
    """1 if any top-k result is relevant at all (a gold-concept note or the anchor)."""
    return float(any(relevance.get(item, 0) > 0 for item in ranked[:k]))


def score_ranking(ranked: Sequence[str], relevance: dict[str, int]) -> dict[str, float]:
    return {
        PRIMARY: ndcg_at_k(ranked, relevance),
        "recall_at_5": recall_at_k(ranked, relevance, 5),
        "recall_at_10": recall_at_k(ranked, relevance, 10),
        "mrr_at_10": mrr_at_k(ranked, relevance),
        "concept_hit_at_3": concept_hit_at_k(ranked, relevance),
    }


def _interval(values: list[float], samples: list[list[int]]) -> dict:
    estimates = [sum(values[i] for i in sample) / len(sample) for sample in samples]
    cuts = quantiles(estimates, n=40, method="inclusive")
    return {"mean": round(mean(values), 4), "ci95": [round(cuts[0], 4), round(cuts[-1], 4)]}


def summarize(per_query: list[dict], baseline: str) -> dict:
    """Mean metrics with query-bootstrap 95% intervals and paired deltas vs baseline.

    ``per_query`` rows look like ``{"methods": {name: {metric: value}}}``.
    """
    if not per_query:
        return {"query_count": 0, "methods": {}}
    rng = Random(BOOTSTRAP_SEED)
    n = len(per_query)
    samples = [rng.choices(range(n), k=n) for _ in range(BOOTSTRAP_RESAMPLES)]
    methods = {}
    for name in per_query[0]["methods"]:
        summary = {
            metric: _interval([row["methods"][name][metric] for row in per_query], samples)
            for metric in METRICS
        }
        if name != baseline:
            deltas = [
                row["methods"][name][PRIMARY] - row["methods"][baseline][PRIMARY]
                for row in per_query
            ]
            wins = sum(d > 0 and not isclose(d, 0, abs_tol=1e-12) for d in deltas)
            losses = sum(d < 0 and not isclose(d, 0, abs_tol=1e-12) for d in deltas)
            summary[f"paired_vs_{baseline}"] = {
                "wins": wins,
                "ties": n - wins - losses,
                "losses": losses,
                "ndcg_at_10_delta": _interval(deltas, samples),
            }
        methods[name] = summary
    return {"query_count": n, "methods": methods}
