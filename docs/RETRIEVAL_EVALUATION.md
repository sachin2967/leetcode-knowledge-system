# Retrieval evaluation (RAG steps 2 and 3)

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
2. **Dense retrieval on its own does not beat BM25 here, and plain RRF fusion does not either.** Under the project's [baseline-first rule](../CONTRIBUTING.md), neither would be adopted alone.
3. **Why dense struggles: problem-card flooding.** Off-target problem cards fill 70% of dense top-5 slots, compared with 29% for BM25 (45% after reranking). The 641 short cards outnumber the 217 notes and sit close to many questions in embedding space. Dense does slightly better than BM25 on *named* queries but falls behind on *paraphrase* queries.
4. **Four test queries were missed by every method**, meaning no relevant chunk appeared in any method's top 3. In each case off-target problem cards crowd out the concept notes. One example is a level-1 Coin Change question: at level 1 the anchor card is hidden, and other problem cards outrank the knapsack notes.

## Step 3: concept-routed retrieval

**Report:** [`data/sample/retrieval_report_v2.json`](../data/sample/retrieval_report_v2.json) ·
**Dev grid:** [`data/sample/routing_dev_grid_v1.json`](../data/sample/routing_dev_grid_v1.json) ·
**Code:** [`src/retrieval/routing.py`](../src/retrieval/routing.py)

Step 2 showed that problem cards crowd out notes, even though the cards a retriever finds usually carry the right concept labels. Concept routing therefore uses cards as evidence rather than as results:

1. **Title linking.** If the query names a catalog problem (exact match on a title of two or more words), that problem becomes the anchor. Its card is pinned first when the hint level allows it, and its concepts always vote.
2. **Concept voting.** Hybrid search runs over problem cards only. The concept labels of the top 10 cards vote with weight 1/rank. Labels steer routing and are never shown, so this search ignores the hint level.
3. **Note retrieval.** Candidates are the hybrid search results over level-allowed notes, plus every allowed note of the top two voted concepts. The cross-encoder scores them, the scores are min-max normalised, and each note gets a bonus of `0.5 × vote`.

**Protocol.** A 16-setting grid was scored on the 22 dev queries only: concept weight {0, 0.5, 1, 2} × concept expansion {off, top 2} × prerequisite-DAG vote propagation {0, 0.5}. The chosen setting and one ablation were frozen and committed (`63dd658`) before the test split ran once. Dev winner: weight 0.5 with expansion and no prerequisite propagation. Prerequisite propagation added only +0.002 nDCG@10 on dev, so it was not adopted.

### Test results (40 queries)

| Method | nDCG@10 | Recall@5 | MRR@10 | Hit@3 |
| --- | --- | --- | --- | --- |
| bm25 (baseline) | 0.466 [0.37, 0.56] | 0.508 | 0.488 | 0.825 |
| hybrid_rrf_rerank (step 2 best) | 0.569 [0.48, 0.65] | 0.646 | 0.632 | 0.875 |
| routed_separation_only (ablation) | 0.681 [0.59, 0.77] | 0.733 | 0.673 | 0.950 |
| **concept_routed** | **0.769 [0.68, 0.85]** | **0.854** | **0.694** | **0.950** |

Paired nDCG@10 deltas for `concept_routed`, with 95% bootstrap intervals:

| Compared with | Δ nDCG@10 | W / T / L |
| --- | --- | --- |
| bm25 | +0.303 [+0.221, +0.389] | 31 / 5 / 4 |
| hybrid_rrf_rerank | +0.200 [+0.138, +0.264] | 31 / 3 / 6 |
| routed_separation_only | +0.088 [+0.029, +0.153] | 22 / 9 / 9 |

nDCG@10 by query type: paraphrase 0.678 (vs 0.531 for hybrid + rerank), named 0.852 (vs 0.681), problem 0.868 (vs 0.532).

### What the ablation shows

- **Separating notes from cards and pinning the anchor accounts for about two thirds of the gain** over hybrid + rerank (0.569 → 0.681). Part of this comes from how the rubric was built: cards other than the anchor are graded 0 because they are not hint material. Dropping them is a product decision the rubric rewards; it is not a pure ranking improvement.
- **Concept voting accounts for the rest** (0.681 → 0.769). Its paired interval excludes zero. Most of it shows up on *problem* queries (0.585 → 0.868), where the anchor's concept labels pull in the right notes. Example: a level-1 Coin Change question, where the card is hidden but its knapsack and DP labels still route to the right notes.
- **The prerequisite DAG did not help retrieval** on dev, so it is not part of the frozen method. Its role stays in diagnosis and practice paths.
- **Remaining misses (Hit@3 = 0):** p03 (a sliding-window paraphrase routed to string-processing notes) and p27 (a bit-manipulation paraphrase routed to hashing and math notes). In both cases the lexical cues point to a neighbouring concept.

## Limitations

- The project author wrote both the queries and the concept notes, so shared vocabulary may favour BM25.
- Relevance comes from the gold concepts and intent section assigned to each query, not from independent per-chunk human judgments.
- Problem cards other than an anchor are graded 0 by design, because they are not hint material. This penalises retrievers that favour cards.
- The test split has now been used twice: once in step 2, then once for the frozen routing method. A fresh query set would be needed to evaluate further design changes without reusing test.
- No generation is evaluated here. Faithfulness and solution leakage are evaluated in [GENERATION_EVALUATION.md](GENERATION_EVALUATION.md).
