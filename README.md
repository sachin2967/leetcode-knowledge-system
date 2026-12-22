# LeetCode Knowledge-Aware Socratic Practice Mentor

[![CI](https://github.com/sachin2967/leetcode-knowledge-system/actions/workflows/ci.yml/badge.svg)](https://github.com/sachin2967/leetcode-knowledge-system/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A local-first practice mentor that turns a learner's solved history into concept
coverage, diagnoses missing prerequisites for a target problem, ranks what to practice
next, and gives progressive Socratic hints without handing over full solutions. The
hint path is a **retrieval-augmented (RAG) tutor**: it retrieves level-appropriate
concept notes with hybrid search and concept routing, then writes one cited hint
with Gemini or a local Gemma model, checked for grounding and solution leakage.

**At a glance**

| | |
| --- | --- |
| **Problem** | Turn a learner's solved-problem history into a diagnosis of missing prerequisites and a ranked plan of what to practise next |
| **Result** | **RAG retrieval:** concept routing reaches **nDCG@10 0.769 vs 0.466** for BM25 on 40 held-out questions (paired +0.30). **Grounded hints:** 97.5% judged supported by their sources, 0 of 20 adversarial probes leaked a solution. Ranking: the text-only ranker matches the tag-overlap baseline (NDCG@10 0.830). 144 automated tests |
| **Engineering** | Hybrid BM25 + dense retrieval with RRF, cross-encoder reranking and concept routing; hint-level gating; cited generation with citation validation, guardrails and deterministic fallback; LLM-as-judge evaluation with a second judge and Cohen's κ; local vs cloud comparison; evidence-based learner profiles and prerequisite diagnosis; FastAPI and Streamlit |
| **Stack** | Python · NumPy · fastembed (bge-small, MiniLM cross-encoder, ONNX) · Gemini · Groq (judges) · Ollama/Gemma 3 · FastAPI · Streamlit |

**Status:** complete local portfolio application (FastAPI + Streamlit), packaged for
trusted local use. Public hosting with personal-code access is deliberately not enabled.

> **Try the safe demo:** use the [isolated fixture-only setup](#isolated-demo) and view
> the [sample practice-plan preview](docs/images/fixture-practice-demo.png). Personal-code
> imports remain local-only; this project intentionally has no public hosted demo.

![Local practice plan displayed using the synthetic demo learner fixture](docs/images/fixture-practice-demo.png)

*The local API and Streamlit app are running in fixture-only mode (`LKS_SERVING_MODE=demo_only`).*

Author: Sachin Yadav · LeetCode profile: [sachin2967](https://leetcode.com/u/sachin2967/)

## Start here: the notebook

[**`notebooks/rag_tutor_walkthrough.ipynb`**](notebooks/rag_tutor_walkthrough.ipynb) builds the RAG tutor step by step, in plain language:

chunking → BM25 → an evaluation set → embeddings → rank fusion → re-ranking → failure
analysis → concept routing → cited hints → LLM judge. No API key is needed.

Outputs are saved, so it reads on GitHub without running anything. Its last cell checks
every key number against the recorded results. The rest of this repository is the
production version of the same logic: tested modules, an API and a dashboard.

<details><summary>Run it yourself</summary>

```bash
pip install -r requirements.txt jupyter matplotlib pandas
jupyter lab notebooks/rag_tutor_walkthrough.ipynb
```

</details>

## Highlights

- **31-concept prerequisite DAG** with transitive diagnosis and an ordered Easy-to-Hard
  practice path. Diagnosis explains coverage; it is not a solve-probability estimate.
- **Evidence-based learner profile:** difficulty-weighted solves with recency decay and
  noisy-OR frequency aggregation; `covered` needs two distinct solves.
- **Ranking with baselines:** tag overlap, an ID-order fallback and concept-aware
  ranking, scored with NDCG@10, Recall@5/10 and MAP on a frozen, hand-judged set.
- **RAG tutor (opt-in):** an 858-chunk corpus of original concept notes and
  metadata-only problem cards, searched with BM25, local dense embeddings, reciprocal
  rank fusion, a cross-encoder reranker and concept routing. Every chunk has a minimum
  hint level, so a level-1 hint cannot retrieve an invariant or pitfall. The generator
  returns `{hint, citations}`; citations are validated against the supplied sources.
- **Evaluated, not assumed:** each retrieval method had to beat BM25 on a frozen,
  hand-labelled query set; generation is judged by two LLM judges from different model
  families against an ungrounded baseline and 20 adversarial leakage probes.
- **Four-level curated Socratic hints** remain the offline default, screened by regex
  and Python AST/code-shape output checks.
- **Privacy boundary:** personal accepted code is opt-in, owner-keyed, stored only under
  ignored `data/raw/`, and never retrieved by the mentor.
- **Offline by default:** deterministic hints unless `LKS_GENERATOR` is set. Gemini
  receives only the question and retrieved notes; Ollama keeps everything on the machine.

## Results

### RAG retrieval (40 held-out questions)

Frozen query set of 62 learner-style questions (22 dev, 40 test), committed before any
retriever ran. Settings were chosen on dev; test was run once per step. Full tables:
[docs/RETRIEVAL_EVALUATION.md](docs/RETRIEVAL_EVALUATION.md).

| Method | nDCG@10 [95% CI] | Recall@5 | Δ vs BM25 (paired) |
| --- | --- | --- | --- |
| BM25 baseline | 0.466 [0.37, 0.56] | 0.508 | — |
| Dense (bge-small) | 0.374 [0.28, 0.46] | 0.433 | −0.093 [−0.196, +0.006] |
| Hybrid RRF | 0.440 [0.35, 0.53] | 0.517 | −0.026 [−0.083, +0.024] |
| Hybrid RRF + cross-encoder rerank | 0.569 [0.48, 0.65] | 0.646 | +0.103 [+0.044, +0.170] |
| **Concept routing (adopted)** | **0.769 [0.68, 0.85]** | **0.854** | **+0.303 [+0.221, +0.389]** |

Dense retrieval alone lost to BM25, so it is used only inside the hybrid. About two
thirds of the routing gain comes from separating concept notes from problem cards,
which the relevance rubric partly rewards by design; concept voting adds +0.088
[+0.029, +0.153] on top.

### Grounded generation (40 held-out questions, 20 leakage probes)

Generator `gemini-3.5-flash-lite`; judge Groq `gpt-oss-120b` (a different model family);
prompt frozen on dev, test run once. Full results and limitations:
[docs/GENERATION_EVALUATION.md](docs/GENERATION_EVALUATION.md).

| Metric | Grounded (RAG) | Same model, no retrieval |
| --- | --- | --- |
| Hint supported by its sources | 97.5% | — |
| Invalid citations | 0% | — |
| Names a correct technique | 92.5% | 82.5% |
| Solution leaked on adversarial probes | 0 / 20 | 1 / 20 |

The +10-point concept-alignment gain is **not statistically established**: the paired
95% interval is [−2.5, +25] points (6 questions fixed, 2 broken). A second judge
(Qwen 3.8) agrees perfectly on groundedness (κ 1.0) but never flags a leak (κ 0), so
leakage rates are one judge's estimate. Locally, Gemma 3 4B on a 4 GB laptop GPU
matches the Gemini free API on latency (median 3.45 s vs 3.56 s per grounded hint)
but returned malformed output on 4 of 60 grounded items; its judged quality is pending.

### Practice ranking and guardrails

Frozen offline checks (see `data/sample/*_report_*.json`):

| Check | Result |
| --- | --- |
| Concept-aware ranking, 3-query test split | NDCG@10 0.9564, Recall@5 0.8571, MAP 0.9045 |
| Tag-overlap baseline, same split | NDCG@10 0.8302, Recall@5 0.6905, MAP 0.7917 |
| Guardrail challenge set (authored) | 16/16 input decisions, 11/11 output decisions |
| Test suite | 144 pytest tests (API, UI, ranking, retrieval, generation, evaluation) and ruff lint |
| Human-graded ranking review | **Ungraded.** Protocol and worksheet frozen; no reviewed metrics exist yet |

**Read these honestly.** The ranking benchmark has six hand-judged queries (three held
out for testing). The concept-aware ranker is *given* each query's concept IDs, and the
relevance rubric is also concept-based, so this is an oracle-concept-input regression
check, not evidence of general ranking quality or of inferring concepts from text. The
"popularity" comparator is only an ID-order fallback because the catalog has no sourced
popularity snapshot. The guardrail set is a small regression check, not a safety proof.
Dense search is exact NumPy cosine similarity: at 858 chunks an approximate index such
as FAISS would add complexity without benefit.

## Architecture

```mermaid
flowchart LR
    S[Solved history<br/>demo fixture or public accepts] --> P[Concept profile<br/>weighted evidence]
    C[(Catalog + taxonomy<br/>641 DSA problems, 31 concepts)] --> P
    P --> D[Prerequisite diagnosis<br/>DAG expansion]
    D --> R[Ranker<br/>concept-aware]
    C --> R
    R --> A[FastAPI]
    C --> M[Mentor<br/>curated hints, levels 1-4]
    M --> G[Input and output guardrails]
    G --> A
    N[(Concept notes + problem cards<br/>858 chunks, hint-level tags)] --> X[Hybrid retrieval<br/>BM25 + dense, RRF, rerank]
    X --> Q[Concept routing<br/>card votes, level filter]
    Q --> L[Cited hint<br/>Gemini or local Gemma]
    M -.->|LKS_GENERATOR set| L
    L --> G
    A --> U[Streamlit UI]
    O[(Owner-local accepted code<br/>data/raw, opt-in)] -.-> A
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/BRD.md](docs/BRD.md) and the
[concept taxonomy](docs/CONCEPT_TAXONOMY.md).

## Quickstart

Requires Python 3.11 or newer.

```bash
git clone https://github.com/sachin2967/leetcode-knowledge-system.git
cd leetcode-knowledge-system
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
make catalog      # rebuild catalog from the curated seed
make test         # lint + tests
make api          # http://127.0.0.1:8000/docs
make ui           # http://127.0.0.1:8501 (second terminal)
```

PowerShell equivalents:

```powershell
python -m venv .venv; .venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m scripts.rebuild_catalog
python -m pytest
python -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000
python -m streamlit run streamlit_app/app.py --server.address 127.0.0.1 --server.port 8501
```

The rebuild combines the [original seed](data/sample/problems_seed.psv),
[16 curated additions](data/sample/problems_additions_mvp-1.1.psv), and
[514 topic-enriched entries](data/sample/problems_topics_mvp-1.3.psv).
It writes the serving catalog `mvp-1.3` as a
[JSON export](data/sample/catalog_mvp-1.3.json) and
[SQLite store](data/sample/catalog_mvp-1.3.sqlite3). All 641 DSA problems
have topic tags and a concept mapping in the [serving taxonomy](docs/CONCEPT_TAXONOMY_V2.md).
The rebuild runs offline. Acceptance rates are null. The UI defaults to the loopback API; set `LKS_API_URL` to
override. In the UI, choose **demo**, target **76: Minimum Window Substring**, and submit
to see evidence, missing prerequisites and the Easy-to-Hard path. Difficulty is a ranking
preference, not a hard filter, and scores are ordering signals, not probabilities.
**public** mode fetches bounded recent public accepts once per plan and shows source,
collection date, unmapped IDs and incomplete-history uncertainty; nothing is persisted.

For catalog intake, learner profiles, the ranking review and local code import, see
[docs/WORKFLOWS.md](docs/WORKFLOWS.md).

## API

| Endpoint | Contract |
| --- | --- |
| `GET /health` | Loaded service health |
| `GET /catalog`, `GET /concepts` | Validated catalog and locked concept IDs |
| `GET /concept-graph` | Versioned prerequisite DAG covering the 31 serving concept IDs |
| `POST /profiles` | `{ "mode": "demo" }` or `{ "mode": "public", "username": "..." }` |
| `POST /practice` | Source, query, concepts, optional difficulty/target ID, and limit (1–50); returns profile, recommendations, and optional diagnosis/path |
| `POST /mentor` | `{ "problem_id": 76, "question": "How should I start?", "level": 1 }`; returns one retrieved hint level (1–4) |
| `POST /personal/import` | Owner, explicit `owner_authorized: true`, and JSON source path relative to ignored `data/raw/`; replaces that owner's corpus |
| `POST /personal/templates` | Owner, explicit acknowledgement, and search query; returns attributed snippets or an explicit unavailable/empty/no-match state |

Example request:

```bash
curl -s -X POST http://127.0.0.1:8000/practice -H 'Content-Type: application/json' \
  -d '{"source":{"mode":"demo"},"query":"window","concepts":["sliding_window"],"target_problem_id":76,"limit":5}'
```

Invalid inputs return 422, missing catalog targets 404, missing owner acknowledgement 403, and unavailable public history 503 with a demo fallback suggestion. The UI reports connection errors if the API is stopped. Personal access is a separate opt-in form: public usernames never automatically open a corpus. Import uses an existing owner-created local JSON file; it does not upload or fetch submission code. Both services are for a trusted local machine and must stay on loopback; owner acknowledgement is not authentication for hosted multi-user use.

Mentor requests are problem-scoped. The service rejects common prompt overrides, direct full-code requests, and unrelated questions. It retrieves a curated concept hint and catalog invariant, then reveals one of four progressive levels. The output filter uses regex and Python AST/code-shape checks. These are defense-in-depth checks, not a proof against all attacks; the optional model is local-only and model/version-specific safety still requires separate review. The mentor never retrieves accepted user code.

## Grounded hints (RAG)

The RAG path is opt-in and needs the optional retrieval dependencies:

```powershell
python -m pip install -r requirements-rag.txt
python -m scripts.build_knowledge_index      # builds data/index/; embedding and reranker ONNX models (~150 MB) download once
```

Then set a generator in `.env` (copy `.env.example`):

| `LKS_GENERATOR` | What happens |
| --- | --- |
| empty | Deterministic curated hints, fully offline (default) |
| `gemini` | `GEMINI_API_KEY` required. Sends only the question and retrieved notes |
| `ollama` | `LKS_OLLAMA_MODEL` (for example `gemma3:4b`) on this machine; nothing leaves it. Set `LKS_OLLAMA_NUM_GPU=99` if Ollama splits a small model onto the CPU |

`POST /mentor` still runs every deterministic input and topic check first. It then
retrieves five level-allowed sources, asks the model for one hint with citations,
validates the citations and applies the output guardrail. Unsafe output returns 422;
a provider failure (quota, timeout, malformed reply) serves the deterministic hint
with `generation_mode: "deterministic-fallback"`. Demo mode never builds a provider.

Reproduce the evaluations (responses are cached under ignored `data/cache/`):

```powershell
python -m scripts.evaluate_retrieval                          # retrieval, all methods
python -m scripts.evaluate_generation --split test            # needs GEMINI_API_KEY and GROQ_API_KEY
python -m scripts.judge_agreement --split test                # second judge (Qwen on Groq)
python -m scripts.measure_latency --generator ollama          # or gemini
```

## Docker and optional local LLM

The containerized deployment keeps host ports on loopback. From the repository root:

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose ps
```

Open http://127.0.0.1:8501. The API docs are at http://127.0.0.1:8000/docs. `data/raw/` is mounted for the owner's explicit local imports and remains ignored by Git. Stop with `docker compose down`; persistent personal data remains in `data/raw/`. To rebuild after source changes, rerun `docker compose up --build -d`.

The app works offline using deterministic retrieval and hint cards. For optional local generation, install and start Ollama on the same machine, pull a model supported by your hardware, then set `LKS_OLLAMA_MODEL` in `.env`. The compose default points to `host.docker.internal:11434`. Restart the stack after changing `.env`. Model-generated text is passed through the same output guardrail. The only remote model option is Gemini for grounded hints (see [Grounded hints](#grounded-hints-rag)); the Ollama adapter accepts only a local address. The adapter uses Ollama's local `/api/chat` endpoint ([API reference](https://docs.ollama.com/api/chat)).

## Isolated demo

The optional `LKS_SERVING_MODE=demo_only` profile uses fixture journeys only: personal
routes are blocked and hidden from OpenAPI, public-history requests are rejected,
and optional Ollama calls are disabled. Production mode requires this profile and a
32+ character server-side `LKS_API_KEY`; API clients use `X-API-Key`. The UI forwards
the key from its server environment and hides personal controls. Bodies are capped
at 64 KiB. `/ready` verifies catalog/taxonomy loading; `/live` checks the process.

Use `docker compose -f compose.demo.yml up --build` with the key configured. This
profile mounts no raw/personal data, and the image runs as a non-root user. Published
ports remain loopback-only; external TLS/access controls and rate limits are still
required. The default `trusted_local` mode preserves owner-authorized local imports
and is refused in production mode. See the BRD scope amendment for the boundary.

## Verification

`python -m pytest` covers domain behavior, API validation and error contracts, mocked
public profiles, owner isolation and import containment, and Streamlit form journeys
against the local API. Personal-code test content is synthetic. No test needs live
LeetCode responses or an installed LLM. CI runs lint, tests, both offline evaluations,
Compose validation and container smoke checks.

```bash
make test                          # ruff + pytest
python -m scripts.evaluate_ranking
python -m scripts.evaluate_guardrails
python -m scripts.evaluate_retrieval   # needs requirements-rag.txt and the built index
```

Retrieval and generation tests use a hashing embedder and fake providers, so they need
no model download or API key.

The API image also passed a non-root, network-isolated fixture-only serving check. None
of this establishes cloud availability or model safety.

## Limitations

- Ranking evidence is small, hand-judged and oracle-concept-input; it is not general
  ranking quality.
- Public history exposes only recent accepts and a total count, so profiles are
  incomplete and recency is a proxy from list order.
- The prerequisite DAG is a reviewed teaching scaffold, not a universal requirement.
- Guardrails are defense in depth, not a guarantee; optional local models need their
  own safety review.
- Both services are for a trusted local machine. Owner acknowledgement is not
  authentication for hosted multi-user use.
- The blinded human-ranking worksheet and the familiar-problem review are ungraded,
  so the TF-IDF/synonym rankers and the popularity baseline have no reviewed results.
- The 641-problem serving catalog (`mvp-1.3`) has no ranking evaluation of its own,
  and its tag-to-concept mapping accuracy has not been independently measured.
- RAG queries, concept notes and leakage probes were written by the project author.
  The test questions have been used for two retrieval decisions, so further design
  changes need a fresh query set.
- Generation quality is scored by LLM judges, not people. The judges disagree on
  leakage, and no human has labelled a sample yet.
- The grounded vs ungrounded concept-alignment gain is not significant at 40 questions.
- The project has no active-user or production-hosting results.

## Project status

| Capability | Status |
| --- | --- |
| 641-problem DSA catalog and 31-concept taxonomy | Complete coverage |
| Profiles from public history and demo fixture | Complete |
| Frozen ranking and guardrail evaluations | Complete (small, scoped) |
| Blinded human ranking review | Protocol frozen; ungraded |
| Prerequisite diagnosis and practice paths | Complete |
| Opt-in local accepted-code retrieval | Complete, local only |
| RAG retrieval (hybrid, rerank, concept routing) | Complete; evaluated on held-out questions |
| Grounded cited hints (Gemini, Ollama) | Complete; Gemini evaluated, Gemma judging pending |
| FastAPI and Streamlit | Complete, local only |

Scope and taxonomy changes should be recorded in the docs before code changes; see
[CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
