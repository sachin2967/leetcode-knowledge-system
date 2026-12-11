"""Compare BM25, dense, hybrid (RRF), and hybrid + cross-encoder retrieval.

    python -m scripts.evaluate_retrieval

Uses the frozen query set ``data/sample/retrieval_queries_v1.json`` and writes
``data/sample/retrieval_report_v2.json`` (v1 is the step-2 report). Dev and test splits are reported
separately; only test numbers should be quoted. Needs requirements-rag.txt.
"""

import json
import platform
from pathlib import Path

import fastembed

from scripts.build_knowledge_index import (
    INDEX_DIR,
    MODEL_CACHE,
    load_chunks,
    load_problems,
)
from src.evaluation.provenance import text_sha256
from src.evaluation.retrieval_eval import judgments, score_ranking, summarize
from src.retrieval.corpus import CORPUS_VERSION, corpus_checksum
from src.retrieval.embeddings import DEFAULT_EMBEDDING_MODEL, FastEmbedEmbedder
from src.retrieval.hybrid import (
    FUSION_DEPTH,
    RERANK_DEPTH,
    RRF_K,
    CachingReranker,
    FastEmbedReranker,
    search_hybrid,
    search_hybrid_reranked,
)
from src.retrieval.index import KnowledgeIndex, SearchFilter, StaleIndexError
from src.retrieval.routing import (
    FROZEN_ROUTING_CONFIG,
    SEPARATION_ONLY_CONFIG,
    TitleLinker,
    search_routed,
)

ROOT = Path(__file__).resolve().parents[1]
QUERIES = ROOT / "data/sample/retrieval_queries_v1.json"
REPORT = ROOT / "data/sample/retrieval_report_v2.json"
BASELINE = "bm25"
K = 10


def load_index(chunks, embedder) -> KnowledgeIndex:
    try:
        return KnowledgeIndex.load(INDEX_DIR, embedder, expected_chunks=chunks)
    except (FileNotFoundError, StaleIndexError):
        index = KnowledgeIndex.build(chunks, embedder)
        index.save(INDEX_DIR)
        return index


def main() -> None:
    dataset = json.loads(QUERIES.read_text(encoding="utf-8"))
    if dataset["corpus_version"] != CORPUS_VERSION:
        raise SystemExit("Query set targets a different corpus version")
    chunks = load_chunks()
    embedder = FastEmbedEmbedder(DEFAULT_EMBEDDING_MODEL, cache_dir=str(MODEL_CACHE))
    reranker = CachingReranker(FastEmbedReranker(cache_dir=str(MODEL_CACHE)))
    linker = TitleLinker(load_problems())
    index = load_index(chunks, embedder)

    methods = {
        "bm25": lambda q, f: index.search_bm25(q, K, f),
        "dense": lambda q, f: index.search_dense(q, K, f),
        "hybrid_rrf": lambda q, f: search_hybrid(index, q, K, f),
        "hybrid_rrf_rerank": lambda q, f: search_hybrid_reranked(index, q, reranker, K, f),
        "routed_separation_only": lambda q, f: search_routed(
            index, q, reranker, linker, f.max_hint_level, K, SEPARATION_ONLY_CONFIG
        ),
        "concept_routed": lambda q, f: search_routed(
            index, q, reranker, linker, f.max_hint_level, K, FROZEN_ROUTING_CONFIG
        ),
    }

    rows = []
    for query in dataset["queries"]:
        search_filter = SearchFilter(max_hint_level=query["level"])
        relevance = judgments(query, chunks)
        row = {
            key: query[key]
            for key in ("query_id", "type", "split", "level", "concepts", "query")
        }
        row["relevant_count"] = len(relevance)
        row["methods"], row["top_5"] = {}, {}
        for name, search in methods.items():
            ranked = [hit.chunk.chunk_id for hit in search(query["query"], search_filter)]
            row["methods"][name] = score_ranking(ranked, relevance)
            row["top_5"][name] = [
                f"{chunk_id} ({relevance.get(chunk_id, 0)})" for chunk_id in ranked[:5]
            ]
        rows.append(row)

    def subset(**conditions):
        return [r for r in rows if all(r[k] == v for k, v in conditions.items())]

    test = subset(split="test")
    report = {
        "dataset_version": dataset["dataset_version"],
        "query_set_sha256": text_sha256(QUERIES),
        "corpus_version": CORPUS_VERSION,
        "corpus_checksum": corpus_checksum(chunks),
        "chunk_count": len(chunks),
        "python_version": platform.python_version(),
        "fastembed_version": fastembed.__version__,
        "configuration": {
            "embedding_model": embedder.name,
            "reranker_model": reranker.name,
            "k": K,
            "rrf_k": RRF_K,
            "fusion_depth_per_retriever": FUSION_DEPTH,
            "rerank_depth": RERANK_DEPTH,
            "concept_routed": vars(FROZEN_ROUTING_CONFIG),
            "routed_separation_only": vars(SEPARATION_ONLY_CONFIG),
            "hint_level_filter": "max_hint_level = query level for every method",
            "tuning": "step-2 methods: none. Routing settings chosen on dev only (routing_dev_grid_v1.json) and frozen before the single test run.",
            "bootstrap": "10,000 query resamples, seed 42, percentile 95% interval",
        },
        "rubric": dataset["rubric"],
        "primary_metric": "ndcg_at_10 on the test split",
        "baseline": BASELINE,
        "results": {
            "test": summarize(test, BASELINE),
            "dev": summarize(subset(split="dev"), BASELINE),
            "test_vs_hybrid_rrf_rerank": summarize(test, "hybrid_rrf_rerank"),
            "test_vs_routed_separation_only": summarize(test, "routed_separation_only"),
            "test_by_type": {
                kind: summarize(subset(split="test", type=kind), BASELINE)
                for kind in dataset["query_types"]
            },
        },
        "test_failures": [
            {"query_id": r["query_id"], "query": r["query"], "top_5": r["top_5"]}
            for r in test
            if all(m["concept_hit_at_3"] == 0 for m in r["methods"].values())
        ],
        "limitations": [
            "62 queries (40 test) written by the project author, who also wrote the concept notes; vocabulary overlap between queries and notes may favour lexical retrieval.",
            "Relevance is derived from per-query gold concepts and intent sections, not from independent per-chunk human judgments.",
            "Problem cards other than an anchor are graded 0 by design (they are not hint material), which penalises retrievers that favour problem cards.",
            "Small per-type test subsets (10-20 queries) give wide intervals; treat type breakdowns as descriptive.",
        ],
        "per_query": rows,
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"Wrote {REPORT.relative_to(ROOT)}\n")
    for split in ("test", "dev"):
        summary = report["results"][split]
        print(f"{split} ({summary['query_count']} queries)")
        print(f"  {'method':<20}{'nDCG@10':>16}{'R@5':>8}{'MRR@10':>8}{'Hit@3':>8}")
        for name, stats in summary["methods"].items():
            ci = stats["ndcg_at_10"]["ci95"]
            print(
                f"  {name:<20}{stats['ndcg_at_10']['mean']:>7.3f} [{ci[0]:.2f},{ci[1]:.2f}]"
                f"{stats['recall_at_5']['mean']:>8.3f}{stats['mrr_at_10']['mean']:>8.3f}"
                f"{stats['concept_hit_at_3']['mean']:>8.3f}"
            )
    print(f"\nTest queries missed by every method: {len(report['test_failures'])}")


if __name__ == "__main__":
    main()
