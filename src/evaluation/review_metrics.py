"""Pooled ranking metrics and paired query bootstrap for the reviewed benchmark."""

from math import isclose
from random import Random
from statistics import mean, quantiles

from src.evaluation.metrics import mean_average_precision, ndcg_at_k, recall_at_k

PRIMARY = "ndcg_at_10"
METRICS = (PRIMARY, "recall_at_5", "recall_at_10", "map", "judged_at_10")
BOOTSTRAP_SEED = 42
BOOTSTRAP_RESAMPLES = 10_000


def score_ranking(ids: list[int], relevance: dict[int, int]) -> dict:
    judged = [item for item in ids if item in relevance]
    top = ids[:10]
    unjudged = [item for item in top if item not in relevance]
    return {
        PRIMARY: ndcg_at_k(judged, relevance),
        "recall_at_5": recall_at_k(judged, relevance, k=5),
        "recall_at_10": recall_at_k(judged, relevance),
        "map": mean_average_precision(judged, relevance),
        "judged_at_10": (len(top) - len(unjudged)) / 10,
        "returned_count": len(ids),
        "top_10_ids": top,
        "unjudged_top_10_ids": unjudged,
    }


def _bootstrap(values: list[float], samples: list[list[int]]) -> dict:
    estimates = [
        sum(values[index] for index in sample) / len(sample) for sample in samples
    ]
    cuts = quantiles(estimates, n=40, method="inclusive")
    return {"mean": mean(values), "ci95": [cuts[0], cuts[-1]]}


def summarize(queries: list[dict]) -> dict:
    rng = Random(BOOTSTRAP_SEED)
    n = len(queries)
    samples = [rng.choices(range(n), k=n) for _ in range(BOOTSTRAP_RESAMPLES)]
    baseline = [query["methods"]["tag_overlap"][PRIMARY] for query in queries]
    methods = {}
    for name in queries[0]["methods"]:
        estimates = {
            metric: _bootstrap([q["methods"][name][metric] for q in queries], samples)
            for metric in METRICS
        }
        deltas = [
            query["methods"][name][PRIMARY] - base
            for query, base in zip(queries, baseline, strict=True)
        ]
        wins = sum(
            delta > 0 and not isclose(delta, 0, abs_tol=1e-12) for delta in deltas
        )
        losses = sum(
            delta < 0 and not isclose(delta, 0, abs_tol=1e-12) for delta in deltas
        )
        methods[name] = {
            **estimates,
            "paired_vs_tag_overlap": {
                "wins": wins,
                "ties": n - wins - losses,
                "losses": losses,
                "ndcg_at_10_delta": _bootstrap(deltas, samples),
            },
        }
    return {"query_count": n, "methods": methods}
