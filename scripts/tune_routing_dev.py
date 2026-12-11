"""Choose concept-routing settings on the DEV split only.

    python -m scripts.tune_routing_dev

Test queries are dropped before anything is searched. This script writes
``data/sample/routing_dev_grid_v1.json``; the chosen setting is then frozen as
``FROZEN_ROUTING_CONFIG`` and scored once on test by scripts.evaluate_retrieval.
"""

import itertools
import json
from pathlib import Path

from scripts.build_knowledge_index import MODEL_CACHE, load_chunks, load_problems
from scripts.evaluate_retrieval import QUERIES, load_index
from src.evaluation.retrieval_eval import judgments, score_ranking, summarize
from src.retrieval.embeddings import DEFAULT_EMBEDDING_MODEL, FastEmbedEmbedder
from src.retrieval.hybrid import (
    CachingReranker,
    FastEmbedReranker,
    search_hybrid_reranked,
)
from src.retrieval.index import SearchFilter
from src.retrieval.routing import RoutingConfig, TitleLinker, search_routed

ROOT = Path(__file__).resolve().parents[1]
GRID_REPORT = ROOT / "data/sample/routing_dev_grid_v1.json"
GRID = {
    "concept_weight": (0.0, 0.5, 1.0, 2.0),
    "expand_top_concepts": (0, 2),
    "prerequisite_factor": (0.0, 0.5),
}


def main() -> None:
    dataset = json.loads(QUERIES.read_text(encoding="utf-8"))
    dev = [q for q in dataset["queries"] if q["split"] == "dev"]
    chunks = load_chunks()
    index = load_index(chunks, FastEmbedEmbedder(DEFAULT_EMBEDDING_MODEL, cache_dir=str(MODEL_CACHE)))
    reranker = CachingReranker(FastEmbedReranker(cache_dir=str(MODEL_CACHE)))
    linker = TitleLinker(load_problems())

    configs = {"hybrid_rrf_rerank": None}
    for values in itertools.product(*GRID.values()):
        settings = dict(zip(GRID, values, strict=True))
        name = "routed_w{concept_weight}_x{expand_top_concepts}_p{prerequisite_factor}".format(**settings)
        configs[name] = RoutingConfig(**settings)

    rows = []
    for query in dev:
        relevance = judgments(query, chunks)
        row = {"query_id": query["query_id"], "linked": linker.link(query["query"]), "methods": {}}
        for name, config in configs.items():
            if config is None:
                hits = search_hybrid_reranked(
                    index, query["query"], reranker, 10, SearchFilter(max_hint_level=query["level"])
                )
            else:
                hits = search_routed(index, query["query"], reranker, linker, query["level"], 10, config)
            row["methods"][name] = score_ranking([h.chunk.chunk_id for h in hits], relevance)
        rows.append(row)

    summary = summarize(rows, "hybrid_rrf_rerank")
    ranked = sorted(
        summary["methods"].items(), key=lambda item: -item[1]["ndcg_at_10"]["mean"]
    )
    GRID_REPORT.write_text(
        json.dumps(
            {
                "split": "dev",
                "query_count": len(dev),
                "grid": GRID,
                "title_links": {r["query_id"]: r["linked"] for r in rows},
                "results": summary,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"dev ({len(dev)} queries), sorted by nDCG@10")
    for name, stats in ranked:
        paired = stats.get("paired_vs_hybrid_rrf_rerank", {})
        wtl = f"{paired['wins']}/{paired['ties']}/{paired['losses']}" if paired else "-"
        print(
            f"  {name:<32}{stats['ndcg_at_10']['mean']:.3f}  R@5 {stats['recall_at_5']['mean']:.3f}"
            f"  MRR {stats['mrr_at_10']['mean']:.3f}  Hit@3 {stats['concept_hit_at_3']['mean']:.3f}  W/T/L {wtl}"
        )
    print("title links:", {r["query_id"]: r["linked"] for r in rows if r["linked"]})


if __name__ == "__main__":
    main()
