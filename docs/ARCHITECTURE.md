# Architecture and locked technical decisions

**Status:** Scope amendment adds the 28-node prerequisite DAG, retrieval-grounded Socratic mentor, optional local Ollama generation, input/output guardrails, guardrail evaluation, and loopback-only container deployment to the completed M1–M6 workflows.

**Source:** project requirements (BRD v2.0, 12 October 2026), with the stack choice fixed below.

## Data flow

```mermaid
flowchart LR
    P[Public problem metadata] --> I[Validation and concept mapping]
    U[Public solved list] --> K[Knowledge profile]
    I --> C[(Local catalog: files / SQLite)]
    C --> K
    C --> R[Candidate retrieval and ranking]
    K --> D[Prerequisite diagnosis]
    G[31-node serving prerequisite DAG] --> D
    K --> R
    C --> Q[Pattern cards and invariants]
    Q --> H[Socratic retrieval and hint ladder]
    H --> A
    H --> L[Optional local Ollama]
    L --> A
    D --> R
    S[Owner-imported accepted submissions] --> T[(Private local template index)]
    T --> X[Personal template retrieval]
    D --> A[FastAPI]
    R --> A
    X --> A
    A --> V[Streamlit demo]
    E[Frozen offline judgments] --> M[Evaluation harness]
    R --> M
```

The diagram shows implemented local data flow. Query-based recommendation and concept-gap recommendation share the catalog and ranker. The prerequisite module compares a target's required concepts with the learner profile and states evidence and missing concepts, without interpreting the result as a success probability. Retrieval shows only the explicitly selected owner's imported templates and handles an empty import gracefully.

## Locked stack

| Layer | Choice | Reason |
| --- | --- | --- |
| API and backend orchestration | Python 3.11+, FastAPI | Typed, inspectable endpoints with low setup cost |
| Ranking and tabular processing | pandas, NumPy, scikit-learn | Transparent baselines, feature work, and reproducible offline experiments |
| Semantic features, if justified | Lightweight embeddings | Add only after baseline evaluation; keep core ranking inspectable |
| MVP persistence | Local files, SQLite, JSON | Reproducible demo without managed infrastructure |
| Demo UI | Streamlit | Small Python-only interface for interview walkthroughs |
| Tests | pytest | Simple automated checks and regression tests |

Node.js, heavy React, a mandatory vector database, and cloud infrastructure are excluded from MVP. FAISS/Chroma/pgvector appear as study options in the BRD, not required dependencies for this MVP. A local index can be chosen later if template volume warrants it.

## Component contracts

| Directory | Responsibility | Main boundary |
| --- | --- | --- |
| `src/data/` | Ingest, validate, and persist catalog and profile inputs | Preserve provenance and stable problem IDs; isolate raw imports. |
| `src/knowledge_profile/` | Solved-history concept evidence and prerequisite coverage | Explain confidence; do not infer skill solely from absence of a solve. |
| `src/ranking/` | Candidate retrieval, baselines, ranking, practice paths | Produce reproducible scores and human-readable reasons. |
| `src/evaluation/` | Judgments, metrics, comparisons, failure analysis | Keep held-out evaluation data and metrics independent of ranker tuning. |
| `src/api/` | Request validation and response contracts | Separate transport from ranking and profile logic. |
| `streamlit_app/` | Demo/username flows and results | Call the API; avoid duplicating business logic. |
| `scripts/` | Explicit import and offline evaluation commands | Never silently fetch or overwrite user data. |

## Decision record

1. **Taxonomy first.** Use the [serving taxonomy](CONCEPT_TAXONOMY_V2.md) for product concepts and the [frozen taxonomy](CONCEPT_TAXONOMY.md) for existing evaluation fixtures. Changes require a new version and migration plan.
2. **Public list for profile, opt-in code for templates.** A public profile does not imply access to submissions.
3. **Prerequisite coverage has narrow meaning.** “Ready” is an explanation of recorded concept coverage, not a calibrated prediction.
4. **Baseline before sophistication.** Freeze evaluation data and measure tag overlap and popularity before embedding features or learning to rank.
5. **Local-first storage.** Persist safe catalog and demo data locally; keep personal code and raw imports untracked.
6. **Socratic scope amendment.** Pattern cards and catalog invariants are retrieved locally. Deterministic hints work offline; optional Ollama generation is local-only. Input validation blocks common prompt overrides, direct solution requests, and out-of-domain questions. Generated output is screened before it can leave the mentor.
7. **Reviewed prerequisite scaffold.** `concept-dag-1` maps exactly the 28 frozen taxonomy IDs. Diagnosis recursively expands prerequisites. The graph is educational guidance and requires human review, not a universal dependency model.
8. **Container boundary.** Docker Compose maps both API and UI ports to host loopback and persists owner imports in ignored `data/raw/`. The container processes listen on their internal interfaces for port forwarding; this is not permission to expose ports publicly.

9. **Retrieval corpus and index (RAG step 1, 4 December 2026).** The mentor gains a real retrieval layer in `src/retrieval/`. The corpus is original concept notes (`data/knowledge/concept_notes/`, one chunk per concept and section, 31 concepts x 7 sections) plus one metadata-only card per mapped catalog problem; problem statements are never stored, and personal code stays in its own owner-keyed index. Each chunk carries a contextual header and a `min_hint_level`, so retrieval for a level-1 hint cannot surface an invariant or pitfall chunk. Two retrievers are built side by side: an in-repo Okapi BM25 baseline and exact cosine search over local `BAAI/bge-small-en-v1.5` embeddings (fastembed/ONNX, optional `requirements-rag.txt`). This applies the embeddings rule above: BM25 is the baseline, and dense retrieval, hybrid fusion, and reranking are adopted only if they beat it on a frozen, hand-labelled retrieval query set (step 2). Exact NumPy search is used because the corpus is about a thousand chunks; an approximate index adds no value at this size. The persisted index under ignored `data/index/` records the corpus checksum and model name and refuses to load when either changes. The mentor does not use this index yet. 10. **Retrieval evaluation (RAG step 2).** A frozen 62-query set (40 test) compares BM25, dense, RRF hybrid, and hybrid plus a local cross-encoder reranker. Only hybrid plus reranking beats BM25 (test nDCG@10 0.569 vs 0.466, paired 95% interval +0.044 to +0.170); dense alone and plain RRF do not. Results and limitations: [RETRIEVAL_EVALUATION.md](RETRIEVAL_EVALUATION.md). 11. **Concept-routed retrieval (RAG step 3).** `src/retrieval/routing.py` links problem titles, lets the top problem cards vote for concepts, and returns concept notes plus at most the linked anchor card, rescored by the cross-encoder. Settings were chosen on dev and frozen before one test run: test nDCG@10 0.769 vs 0.569 for hybrid + rerank (paired +0.200 [+0.138, +0.264]). Prerequisite-DAG vote propagation did not help on dev and is not used. This is the retrieval method the mentor will adopt in step 4. 12. **Grounded, cited hints (RAG step 4).** With `LKS_GENERATOR=gemini` (or `ollama`) in trusted-local mode, `/mentor` first runs the existing deterministic hint, so every input and topic check applies before any model call. It then sends the question and the five concept-routed sources to the provider and returns `{hint, citations}` after citation validation and the output guardrail. Unsafe output is withheld (422). If the provider fails, for example on quota, the deterministic hint is served (`deterministic-fallback`). Demo mode never builds a provider. Only the question and retrieved notes or problem metadata are sent, never personal code. The prompt was iterated on dev and frozen before one test run. On 40 test queries, judged by Groq gpt-oss-120b, grounded hints are 97.5% supported by their sources with no invalid citations; concept alignment is 0.925 vs 0.825 without retrieval (paired +0.10 [-0.025, +0.25], not significant at this size); no grounded hint leaked on 20 adversarial probes. A second judge (Qwen 3.8) agrees perfectly on groundedness but not on leakage (kappa 0). Locally, Gemma 3 4B on the laptop GPU matches the Gemini free API on latency (median 3.45 s vs 3.56 s) but produced malformed JSON on 4 of 60 grounded items; its judged quality is pending. Results and limitations: [GENERATION_EVALUATION.md](GENERATION_EVALUATION.md).

The BRD's implementation schedule is sequenced as metadata/taxonomy, profile, ranking/evaluation, diagnosis, personal retrieval, then API/UI and documentation. The local implementation now covers all six delivery milestones; evaluation success remains unproven.

## Milestone 2 profile decisions and source limitation

The demo's accepted IDs are a synthetic, versioned fixture. For a public username, the currently accessible LeetCode GraphQL fields provide a total accepted count and a bounded recent accepted submission list, not a complete historical list of problem IDs. This limits the BRD's public solved-list journey: a live profile may have little or no mapped evidence for a learner whose recent solves fall outside the local catalog. The profile explicitly reports when observed IDs are fewer than the public total. No absence is interpreted as inability; this limitation must remain visible in later API and UI work.

Recent accepted title slugs are matched to normalized local catalog titles. Unknown slugs remain reported as unmapped. This is a best-effort join until a stable public frontend ID can be retrieved for each submission; it never invents a concept mapping. The fetcher requests no private submission code or credentials and does not persist live history.

Each distinct mapped accepted problem contributes difficulty-weighted evidence to every curated concept. Easy, Medium, and Hard contribute 0.40, 0.50, and 0.60 respectively, multiplied by a recency factor `0.5 + 0.5 * exp(-rank / 10)` where rank zero is the most recent available accepted solve. Evidence combines as noisy-OR; `covered` requires at least two solves and confidence >=0.55, `emerging` is any observed evidence below that threshold, and no solve is `unobserved`. Scores are heuristics, not calibrated mastery or success probabilities. The public source provides only bounded recent accepts; older history and dates are unavailable. Multi-concept mappings and helped solves can overstate familiarity; sparse public history understates evidence.

## Milestone 3 ranking and evaluation decisions

`data/sample/ranking_judgments_mvp-1.json` freezes six query definitions, the versioned catalog candidate pool, 0–2 manual relevance grades, and query-level train/test assignments before evaluation output is written. Some judged IDs are outside the catalog; they remain in the fixture and are disclosed per query but excluded from attainable relevance. The ranker does not read judgment grades. `scripts/evaluate_ranking.py` reports the held-out split using the same candidate set for tag overlap, an explicitly named `id_order_fallback`, and concept-aware ranking. Metrics are implemented separately in `src/evaluation/metrics.py`; higher relevance grades receive exponential gain for NDCG, while Recall@5, Recall@10 and MAP treat any positive in-pool grade as relevant.

The catalog has no frozen acceptance-rate/popularity snapshot (`acceptance_rate` is null), so the current comparator is a deterministic problem-ID order. It is not a popularity baseline and must be replaced by sourced, dated popularity data before making a BRD-level baseline claim. The six-query set is intentionally small; results are descriptive, not general ranking-quality evidence. Judgments are held in a fixture separate from ranker code, but both rely on human-maintained catalog metadata, which can itself be wrong.

### Serving catalog mvp-1.1

The serving catalog adds 16 public problems to the original 111. The initial
selection focused on concepts represented by four or fewer problems in
`mvp-1.0`. A local owner-supplied export identified familiar candidates and
provided the public ID, title, difficulty and LeetCode problem URL. The supplemental
seed records those URLs and the date the export was consulted. The project
curates tags and mapping reasons from standard solution approaches. The raw export
and account history are excluded from the catalog. Acceptance rates remain null.

The rebuild joins the original and supplemental seeds, validates duplicate IDs
and taxonomy membership, and writes a versioned JSON/SQLite pair. The API and
profile CLI first used this expanded snapshot in `mvp-1.1`. The original JSON/SQLite and all existing
evaluation inputs remain pinned to `mvp-1.0`. The archived submission-count
baseline covers that original pool.

### Serving catalog mvp-1.2

The catalog merges the 127 curated problems with 550 metadata records. The intake
selects Accepted rows and validates stable IDs, canonical LeetCode links, titles
and difficulty. Identical accepted duplicates can be collapsed. Conflicting
identities fail intake, and matching IDs retain the curated records. The raw CSV
and account data stay local. The versioned seed contains only the problem ID,
title, difficulty, public source URL and date of intake. Acceptance rates are
unavailable.

Empty tags and concepts indicate a metadata-only record. These entries can match
text queries by title. Explicit concept requests and gap paths use curated
records. Profiles disclose observed solves without concept mappings and omit
them from evidence. Practice still excludes those known solves. Diagnosis
reports unavailable when concepts are missing. The archived popularity baseline
and existing evaluation results cover the 111-problem `mvp-1.0` pool.

### Serving catalog mvp-1.3

The serving pool keeps the 127 curated problems and enriches 514 previously
metadata-only DSA problems. A pinned topic archive supplies tags for 507 of
those 514. Seven newer problems use curated tags based on first-party
descriptions or hints. Another 36 archive matches were classified Database
and excluded from the serving pool. The [topic source record](../data/sample/catalog_topic_sources_mvp-1.3.json)
includes the archive revision, digest and match counts. Each new row includes
its public URL and a mapping rationale. Source tags identify candidate
solution families and each row is projected to one concept. The mentor
labels projection evidence as a catalog mapping.

The serving snapshots use `mvp-2` and `concept-dag-2`. The three added
concepts have no asserted prerequisites. Demo evidence, the profile builder,
mentor cards and catalog readers support the expanded taxonomy. Prior catalog
versions retain their original taxonomy metadata. To regenerate a fresh copy
of the topic seed from the exact pinned archive, use the offline preparation
command, then compare to the committed seed.

```powershell
python -m scripts.prepare_catalog_topics --archive data/raw/topic_archive.json --output data/raw/topics_check.psv
```

## Milestones 4–5 diagnosis and personal retrieval

Diagnosis uses a reviewed target-ID map plus the transitive closure of the versioned concept DAG in `src/knowledge_profile/prerequisite_graph.py`. It compares stable taxonomy IDs against profile evidence; the `covered` status alone satisfies Ready. Emerging and unobserved evidence are returned with supporting IDs and become practice gaps. The graph is a teaching scaffold rather than a universal prerequisite truth.

Personal accepted code is imported only by an explicit call with `owner_authorized=True`. The source must be under ignored `data/raw/`; rows must identify the same owner and be marked accepted. The private corpus is stored beneath a SHA-256-derived owner directory and retrieval validates owner attribution before returning snippets. This boundary is local and opt-in; it is not multi-user authentication or hosted authorization. Missing corpus, empty corpus, and no search match have separate states. No real private code is present in fixtures or tests.

## Milestone 6 transport and demo

`src/api/app.py` loads validated taxonomy and SQLite snapshots at startup. Strict Pydantic request models reject extra fields, unknown modes, invalid usernames, invalid difficulty, and unbounded limits. Existing domain dataclasses define response schemas in OpenAPI. `/profiles` builds a demo or public profile; `/practice` returns profile, query recommendations, and optional target diagnosis/path using one history fetch. Unknown concept IDs and targets are rejected before any public I/O. Sync handlers run blocking public requests in FastAPI's worker thread pool; upstream timeouts become a recoverable 503. No live history is persisted or cached by the API.

`streamlit_app/app.py` is an HTTP-only client. It displays evidence, supporting IDs, uncertainty, source dates, recommendation reasons, prerequisite coverage, and ordered gap practice. Public mode is explicitly submitted and retains the bounded-history warning. One plan result stays in Streamlit session state until replaced; a failed submission clears the previous result. Personal results are not cached in application state.

Personal import and retrieval have separate endpoints and an owner acknowledgement required for both. Import accepts only a relative path beneath ignored `data/raw/`, delegates resolved-path containment and owner validation to the existing importer, and replaces the owner's corpus. Public username selection never implies personal-code authorization. This is a trusted local workflow; both services bind to loopback in the documented commands. Authentication, remote hosting, concurrent import coordination, and production upload controls remain outside this milestone.

The owner explicitly amended scope on 22 November 2026, as recorded in [the BRD](BRD.md). Frozen ranking judgments include relevance IDs outside the catalog candidate pool; they remain unchanged and are excluded from attainable relevance in reported metrics, with affected IDs disclosed per query. Acceptance rates are unavailable, so the ID-order comparator is not a genuine popularity baseline. The BRD ranking criterion remains unproven until a larger, reconciled pool and sourced popularity snapshot are available.

## Production considerations (out of MVP)

The optional isolated `demo_only` profile is documented in the BRD amendment.
It exposes only fixture-based journeys behind an operator API key in production
mode. Personal routes are blocked before request handling, removed from OpenAPI,
and absent from its UI. Public history fetching and local model calls are disabled.
Use `compose.demo.yml`, which has no personal-data mounts; never publish the trusted
local profile. `/ready` verifies that catalog and taxonomy startup completed;
`/live` only reports process liveness. External TLS and rate limits are still required.

These are deployment decisions to revisit after the local MVP meets its evaluation criteria; they do not add requirements to the current build.

- **Public profile access:** Cache fetched solved lists with an explicit expiry, respect upstream rate limits and terms, and show when cached data may be stale. Use bounded retries and a clear unavailable state when LeetCode cannot be reached.
- **Reliable hosting:** Choose a host only after checking uptime, persistent storage, resource limits, and cost. Hugging Face Spaces, Azure student credits, and a small always-on instance are candidates, not locked choices. Any ephemeral host needs a deliberate plan for SQLite files and imported submissions.
- **Frontend evolution:** A React client could later consume the same FastAPI contracts if the demo warrants it. Streamlit remains the MVP UI; a second frontend must not duplicate profile or ranking logic.
- **Multi-user security:** Hosting private imports for multiple users requires authentication, authorization on every read/write, per-user storage isolation, retention/deletion controls, and secret management before launch. This capability is deferred from the MVP.
