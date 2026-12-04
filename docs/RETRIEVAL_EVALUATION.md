# Retrieval evaluation (RAG step 2)

**Report:** [`data/sample/retrieval_report_v1.json`](../data/sample/retrieval_report_v1.json) ·
**Queries:** [`data/sample/retrieval_queries_v1.json`](../data/sample/retrieval_queries_v1.json) ·
**Run:** `python -m scripts.evaluate_retrieval` (needs `requirements-rag.txt`)

## Setup

- **Corpus:** `knowledge-corpus-1`, 858 chunks: 217 concept-note sections (31 concepts × 7 sections) and 641 metadata-only problem cards.
- **Queries:** 62 learner-style questions, 22 dev and 40 test. They were committed in their own commit before any retriever was run against them. There are three types: *paraphrase* (describes the symptom without naming the technique, one per concept), *named* (names the technique), and *problem* (names a catalog problem).
- **Relevance:** grade 2 is the intent section of each gold concept, plus the anchor problem card. Grade 1 is any other section of a gold concept. Every method searches with the same hint-level filter that the mentor will use, and judgments are limited to the chunks that filter allows.
- **Methods:** all settings were fixed before the first run, with no tuning.

| Method | Description |
| --- | --- |
| `bm25` | In-repo Okapi BM25 (k1 1.5, b 0.75). This is the baseline. |
| `dense` | Exact cosine search over `BAAI/bge-small-en-v1.5` embeddings (local ONNX) |
| `hybrid_rrf` | Reciprocal rank fusion (k 60) of the top 50 from each retriever |
| `hybrid_rrf_rerank` | Top 30 fused candidates rescored by `Xenova/ms-marco-MiniLM-L-6-v2` (local cross-encoder) |

## Results: test split (40 queries)

Each mean comes with a 95% interval from 10,000 query bootstrap resamples (seed 42).

| Method | nDCG@10 | Recall@5 | MRR@10 | Hit@3 | Δ nDCG@10 vs BM25 (paired) | W / T / L |
| --- | --- | --- | --- | --- | --- | --- |
| bm25 | 0.466 [0.37, 0.56] | 0.508 | 0.488 | 0.825 | — | — |
| dense | 0.374 [0.28, 0.46] | 0.433 | 0.487 | 0.625 | −0.093 [−0.196, 0.006] | 12 / 6 / 22 |
| hybrid_rrf | 0.440 [0.35, 0.53] | 0.517 | 0.482 | 0.775 | −0.026 [−0.083, 0.024] | 13 / 10 / 17 |
| **hybrid_rrf_rerank** | **0.569 [0.48, 0.65]** | **0.646** | **0.632** | **0.875** | **+0.103 [+0.044, +0.170]** | 18 / 13 / 9 |

nDCG@10 by query type on the test split (10–20 queries each, so treat these as descriptive):

| Type | bm25 | dense | hybrid_rrf | hybrid_rrf_rerank |
| --- | --- | --- | --- | --- |
| paraphrase (20) | 0.419 | 0.262 | 0.364 | 0.531 |
| named (10) | 0.564 | 0.603 | 0.595 | 0.681 |
| problem (10) | 0.463 | 0.368 | 0.438 | 0.532 |

The dev split (22 queries) shows the same ordering: BM25 0.394, dense 0.302, hybrid 0.342, reranked 0.469.

## Findings

1. **Hybrid fusion plus cross-encoder reranking is the only method that beats BM25 by a clear margin.** The paired interval excludes zero (+0.103 nDCG@10). It wins on 18 test queries and loses on 9.
2. **Dense retrieval on its own does not beat BM25 here, and plain RRF fusion does not either.** Under the AGENTS.md rule, neither would be adopted alone.
3. **Why dense struggles: problem-card flooding.** Off-target problem cards fill 70% of dense top-5 slots, compared with 29% for BM25 (45% after reranking). The 641 short cards outnumber the 217 notes and sit close to many questions in embedding space. Dense does slightly better than BM25 on *named* queries but falls behind on *paraphrase* queries.
4. **Four test queries were missed by every method**, meaning no relevant chunk appeared in any method's top 3. In each case off-target problem cards crowd out the concept notes. One example is a level-1 Coin Change question: at level 1 the anchor card is hidden, and other problem cards outrank the knapsack notes.

## Next (step 3, tuned on dev only)

- Search concept notes and problem cards separately, so cards cannot crowd out hint material.
- Add prerequisite-graph query expansion.
- Re-measure on the untouched test split once, after the design is fixed on dev.

## Limitations

- The project author wrote both the queries and the concept notes, so shared vocabulary may favour BM25.
- Relevance comes from the gold concepts and intent section assigned to each query, not from independent per-chunk human judgments.
- Problem cards other than an anchor are graded 0 by design, because they are not hint material. This penalises retrievers that favour cards.
- No generation is evaluated here. Faithfulness and solution leakage come in step 4.
