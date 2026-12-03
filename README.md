# LeetCode Knowledge-Aware Socratic Practice Mentor

[![CI](https://github.com/sachin2967/leetcode-knowledge-system/actions/workflows/ci.yml/badge.svg)](https://github.com/sachin2967/leetcode-knowledge-system/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A local-first practice mentor that turns a learner's solved history into concept
coverage, diagnoses missing prerequisites for a target problem, ranks what to practice
next, and gives progressive Socratic hints without handing over full solutions.

**At a glance**

| | |
| --- | --- |
| **Problem** | Turn a learner's solved-problem history into a diagnosis of missing prerequisites and a ranked plan of what to practise next |
| **Result** | A **28-concept prerequisite graph** over a **641-problem** catalog. On the held-out ranking set, the text-only ranker matches the tag-overlap baseline (NDCG@10 0.830); a blinded 20-query human review protocol is frozen and awaiting grades. 98 automated tests |
| **Engineering** | Evidence-based learner profiles, prerequisite diagnosis, frozen and checksummed ranking evaluation with paired bootstrap intervals, guarded progressive hints that withhold full solutions, FastAPI and Streamlit, optional local LLM via Ollama |
| **Stack** | Python · FastAPI · Streamlit · Ollama (optional) |

**Status:** complete local portfolio application (FastAPI + Streamlit), packaged for
trusted local use. Public hosting with personal-code access is deliberately not enabled.

> **Try the safe demo:** use the [isolated fixture-only setup](#isolated-demo) and view
> the [sample practice-plan preview](docs/images/fixture-practice-demo.png). Personal-code
> imports remain local-only; this project intentionally has no public hosted demo.

![Local practice plan displayed using the synthetic demo learner fixture](docs/images/fixture-practice-demo.png)

*The local API and Streamlit app are running in fixture-only mode (`LKS_SERVING_MODE=demo_only`).*

Author: Sachin Yadav · LeetCode profile: [sachin2967](https://leetcode.com/u/sachin2967/)

## Highlights

- **31-concept prerequisite DAG** with transitive diagnosis and an ordered Easy-to-Hard
  practice path. Diagnosis explains coverage; it is not a solve-probability estimate.
- **Evidence-based learner profile:** difficulty-weighted solves with recency decay and
  noisy-OR frequency aggregation; `covered` needs two distinct solves.
- **Ranking with baselines:** tag overlap, an ID-order fallback and concept-aware
  ranking, scored with NDCG@10, Recall@5/10 and MAP on a frozen, hand-judged set.
- **Four-level curated Socratic hints** that are retrieval-grounded (curated concept
  hints, no vector index), screened by regex and Python AST/code-shape output checks.
- **Privacy boundary:** personal accepted code is opt-in, owner-keyed, stored only under
  ignored `data/raw/`, and never retrieved by the mentor.
- **Offline by default:** deterministic hints; optional local Ollama generation only.

## Results

Frozen offline checks (see `data/sample/*_report_*.json`):

| Check | Result |
| --- | --- |
| Concept-aware ranking, 3-query test split | NDCG@10 0.9564, Recall@5 0.8571, MAP 0.9045 |
| Tag-overlap baseline, same split | NDCG@10 0.8302, Recall@5 0.6905, MAP 0.7917 |
| Guardrail challenge set (authored) | 16/16 input decisions, 11/11 output decisions |
| Test suite | 98 pytest tests (API, UI, ranking, evaluation) and ruff lint |
| Human-graded ranking review | **Ungraded.** Protocol and worksheet frozen; no reviewed metrics exist yet |

**Read these honestly.** The ranking benchmark has six hand-judged queries (three held
out for testing). The concept-aware ranker is *given* each query's concept IDs, and the
relevance rubric is also concept-based, so this is an oracle-concept-input regression
check, not evidence of general ranking quality or of inferring concepts from text. The
"popularity" comparator is only an ID-order fallback because the catalog has no sourced
popularity snapshot. The guardrail set is a small regression check, not a safety proof.
There is no FAISS or other vector index.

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

## Catalog intake

The local practice export contributed 635 distinct Accepted IDs. The metadata
intake matched 85 already in the curated catalog and added 550 public problem
records in `mvp-1.2`. Only public problem metadata (ID, title, difficulty, link,
collection date) is committed. The set of IDs reflects which problems the owner
has solved; accepted code, submission timestamps, cookies and account activity
stay in ignored `data/raw/`.

For `mvp-1.3`, a pinned public topic archive matched 543 of those 550 entries
by slug, problem ID, title and difficulty. The remaining seven use tags and
rationales derived from their public descriptions or hints. The serving pool
excludes the archive's 36 Database entries. All 514 added DSA entries have a
mapping rationale. Most use a deterministic projection from topic tags, and
explicit overrides handle selected problems that need a more specific mapping.
Mapping accuracy has yet to be independently measured. See the
[topic provenance](data/sample/catalog_topic_sources_mvp-1.3.json).

The 111-problem ranking benchmark and its archived popularity comparator retain
the `mvp-1.0` catalog and the `mvp-1` taxonomy. The 641-problem serving catalog
still needs its own evaluation pool and popularity coverage.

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

## Docker and optional local LLM

The containerized deployment keeps host ports on loopback. From the repository root:

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose ps
```

Open http://127.0.0.1:8501. The API docs are at http://127.0.0.1:8000/docs. `data/raw/` is mounted for the owner's explicit local imports and remains ignored by Git. Stop with `docker compose down`; persistent personal data remains in `data/raw/`. To rebuild after source changes, rerun `docker compose up --build -d`.

The app works offline using deterministic retrieval and hint cards. For optional local generation, install and start Ollama on the same machine, pull a model supported by your hardware, then set `LKS_OLLAMA_MODEL` in `.env`. The compose default points to `host.docker.internal:11434`. Restart the stack after changing `.env`. Model-generated text is passed through the same output guardrail; if local generation is unavailable the mentor returns a recoverable error. No remote model endpoint is accepted. The adapter uses Ollama's local `/api/chat` endpoint ([API reference](https://docs.ollama.com/api/chat)).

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

## Build a concept profile

```powershell
python -m scripts.build_profile --demo
python -m scripts.build_profile --username sachin2967   # any public LeetCode username
```

Demo mode reads the [synthetic solved fixture](data/sample/demo_solved_mvp-1.json) and requires no network. Username mode makes one public GraphQL request and prints a profile without storing the learner's history. The public endpoint currently exposes recent accepted submissions and a total count, not a full solved-problem list or solve timestamps. Recent list order is used as a recency proxy. Concept evidence combines difficulty-weighted solves with a recency decay and noisy-OR frequency aggregation; `covered` also requires two distinct solves. Confidence is a heuristic score, not a mastery or solve probability. Supporting problem IDs and uncertainty are returned with every profile. See [profile decisions](docs/ARCHITECTURE.md) for limitations.

## Rank recommendations and evaluate offline

```powershell
python -m scripts.evaluate_ranking
```

The ranker supports query-based recommendations and easier-to-harder practice paths. The evaluation uses six fixed queries, a versioned 111-problem candidate catalog, hand-graded relevance (0–2), and fixed train/test query splits. It reports NDCG@10, Recall@5, Recall@10, and MAP for tag overlap, the ID-order fallback, and concept-aware ranking in [the frozen report](data/sample/ranking_report_mvp-1.json). The concept-aware method is given each query's curated concept IDs; the relevance rubric is also concept-based. Treat this strictly as a small **oracle-concept-input regression check**: it does not evaluate whether the system can infer concepts from natural-language queries or establish general ranking quality. Judgments outside the candidate pool are excluded from attainable relevance and listed per query.

The three-query test split produces NDCG@10 **0.9564**, Recall@5 **0.8571**, and MAP **0.9045** for concept-aware ranking (tag overlap: **0.8302 / 0.6905 / 0.7917**). Because the benchmark supplies the target concept IDs and judges results using those concepts, these numbers mainly check consistency of taxonomy mappings and ranking behavior when intent is already known. They are not independent ranking-quality evidence. The “popularity” comparator is only an ID-order fallback because acceptance rates are unavailable. A larger independently judged pool, query-to-concept evaluation, and sourced dated popularity snapshot are needed before asserting the BRD's baseline success criterion.

Guardrails are evaluated independently with `python -m scripts.evaluate_guardrails`. The frozen [challenge set](data/sample/guardrail_cases_v1.json) covers injection, solution requests, out-of-scope input, benign help requests, and executable-output shapes. The current report records **16/16** input decisions and **11/11** output decisions on that small authored set; it is a regression check, not a guarantee. See [the report](data/sample/guardrail_report_v1.json) for confusion counts and limitations.

### Ranking-input audit and blinded review

The audit removes supplied concepts from the product path and compares it with
tag overlap and the oracle-concept condition on the same frozen judgments.

| Input condition | NDCG@10 | Recall@5 | MAP |
| --- | ---: | ---: | ---: |
| Text-only product path | 0.8302 | 0.6905 | 0.7917 |
| Tag overlap | 0.8302 | 0.6905 | 0.7917 |
| Supplied oracle concepts | 0.9564 | 0.8571 | 0.9045 |

The text-only path ties tag overlap on this three-query test split. These author
judgments are small and concept-centric. The oracle condition is supplied concept
IDs in advance and is a diagnostic, with no product-quality interpretation.

```powershell
python -m scripts.audit_ranking_inputs
```

See the [audit report](data/sample/ranking_input_audit_v1.json) for per-query results.

#### Grade the frozen worksheet

The [worksheet](data/sample/ranking_review_v1.csv) contains 20 authored queries
(6 development and 14 test) and 387 candidate pairs. The
[review manifest](data/sample/ranking_review_manifest_v1.json) records the frozen
identities and rubric. **The worksheet is ungraded:** all 387 grade cells are blank,
so no reviewed-ranking metrics are reported, and `evaluate_reviewed_ranking` refuses
to score until every pair has a 0, 1 or 2.

```powershell
python -m scripts.grade_ranking_review
```

The CLI shows the query, the title and difficulty of one problem, and its LeetCode
link. Enter a grade from the displayed rubric, then your optional notes. Each
completed pair is saved to the worksheet. Enter `q` at the grade prompt or press
Ctrl+C to pause, then rerun the same command to continue. Use one process per file.
Allow roughly 3–6 hours for 387 pairs at 30–55 seconds per pair. Unfamiliar problems
that require reading can take longer.

To keep grades outside the tracked template, initialize an ignored copy. For a
second rater, initialize a separate blank file and have them grade independently.
Run agreement after both raters have entered grades.

```powershell
python -m scripts.grade_ranking_review --worksheet data/raw/review_primary.csv --init
python -m scripts.grade_ranking_review --worksheet data/raw/review_primary.csv
python -m scripts.grade_ranking_review --worksheet data/raw/review_second.csv --init
python -m scripts.grade_ranking_review --worksheet data/raw/review_second.csv
python -m scripts.grade_ranking_review --worksheet data/raw/review_primary.csv --agreement-with data/raw/review_second.csv
```

#### Reviewed evaluation protocol

The scorer requires a complete primary worksheet and verifies the frozen hashes.
After grading, run the following with the primary worksheet path. Omit
`--worksheet` to use the tracked worksheet, or pass `--second-rater PATH` for
quadratic-weighted Cohen's kappa on overlapping grades. Ranking metrics use the
primary grades. The scorer creates `data/sample/reviewed_ranking_report_v1.json`
and requires a fresh output path for each run.

```powershell
python -m scripts.evaluate_reviewed_ranking --worksheet data/raw/review_primary.csv
```

The [ranker manifest](data/sample/review_rankers_v1.json) freezes taxonomy TF-IDF
and curated synonyms before grading. Both are offline experiments that reuse the
existing ranker. The scorer compares them on the same queries with the text-only
product, tag overlap, archived submission-count popularity and the supplied
oracle-concept diagnostic. The
[popularity snapshot](data/sample/review_popularity_v1.json) joins all 111 catalog
IDs to the archive uploaded on 12 April 2025. The original count collection date
is unknown. Counts include repeated submissions and reflect problem age and exposure.

The primary metric is judged-pool NDCG@10. Recall@5, Recall@10 and MAP also use
the judged pool. Unjudged results are removed before scoring, and judged@10 shows
the fraction of ten raw result slots with a grade, including the effect of short
rankings. The report includes per-query scores, query-bootstrap 95% intervals,
and paired NDCG@10 win/tie/loss counts against tag overlap. Development results
are for diagnostics. Evidence comes from the 14 held-out test queries and is
limited to this authored, incomplete pool.

### Familiar-problem review for the expanded catalog

This local benchmark uses catalog `mvp-1.3` and candidates marked Accepted in
the owner's practice export. The [protocol](data/sample/familiar_review_protocol_v1.json)
preserves the wording and split assignments of 14 existing queries. It pools
the raw top ten from the product scoring function, tag overlap, the two frozen
text rankers, and the supplied-concepts oracle diagnostic, with three random
controls per query. Complete rankings are frozen before grading. The method
comparison uses the same familiar candidate pool without a learner profile.

The local bundle lives in ignored `data/raw/familiar_review_v1/`. It includes
a 24-problem mapping audit with eight problems per difficulty. Enter an audit
verdict only after checking whether the mapped concept contributes to a
standard solution. The audit does not create relevance grades or change the
frozen benchmark. The archived popularity data covers only part of the new
eligible pool, so the frozen comparison marks popularity unavailable.

Grade the held-out split first. Use the existing relevance rubric and enter
`q` at the grade prompt to pause. This scores a complete test split with the
development diagnostics still optional.

```powershell
python -m scripts.grade_ranking_review --benchmark data/raw/familiar_review_v1 --split test
python -m scripts.evaluate_familiar_review --benchmark data/raw/familiar_review_v1 --test-only
```

Omit `--split` and `--test-only` to grade and score both splits. A second
rater can initialize a fresh worksheet with `--benchmark DIR --worksheet PATH --init`.
A second worksheet contributes to agreement only. Reports use
NDCG@10, Recall@5/10, MAP, judged@10, paired query-bootstrap intervals, and
wins, ties and losses against tag overlap. Claims apply to the held-out,
familiar-problem pool. The oracle remains a diagnostic condition.

To reproduce the private bundle from an owner-provided export, place the export
in ignored `data/raw/` and run the offline preparation script with a new target
directory. Keep raw exports, eligibility, worksheets and audit answers local.

```powershell
python -m scripts.prepare_familiar_review --source practice_history.csv --directory data/raw/familiar_review_v1
```

## Diagnose prerequisites

`src.knowledge_profile.prerequisite_graph` defines a versioned DAG across all 31 serving concept IDs. Diagnosis expands each curated target mapping through transitive prerequisites and reports evidence IDs. Only `covered` evidence meets the Ready threshold; emerging or unobserved concepts appear as gaps, and an ordered Easy-to-Hard practice path is returned. This is a coverage explanation, never a solve-probability estimate. The edges are a reviewed teaching scaffold, not universal requirements for every problem.

## Import and retrieve your accepted code (local only)

Place an owner-authorized JSON array in ignored `data/raw/` with fields `owner`, `problem_id`, `title`, `language`, `accepted`, and `code`. Call `import_accepted_code(owner, source, data_root, owner_authorized=True)` explicitly; it rejects imports outside `data/raw/`, mismatched owners, and non-accepted rows. The stored corpus goes under a SHA-256 owner-keyed directory in `data/raw/personal_corpora/`. `retrieve_templates` only reads that owner's corpus and returns `unavailable` (no corpus), `empty` (corpus has no accepted snippets), `available` (matches), or `no_matches`. This is a local opt-in boundary; it does not provide authentication for hosted multi-user use. Never put real personal submissions in Git or tests.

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
```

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
| FastAPI and Streamlit | Complete, local only |

Scope and taxonomy changes should be recorded in the docs before code changes; see
[AGENTS.md](AGENTS.md).

## License

MIT. See [LICENSE](LICENSE).
