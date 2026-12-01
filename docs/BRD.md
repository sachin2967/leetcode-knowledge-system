# Business Requirements — LeetCode Knowledge-Aware Practice System

**Status:** Original foundation MVP superseded by the explicit scope amendment below.

**Source:** *Final BRD & Implementation Guide | 3 ML Portfolio Projects*, Version 2.0, 12 October 2026, Project 1 (pages 2–3).

**Purpose:** Provide a concise, testable contract for implementation and interviews.

## Problem and outcome

Generic LeetCode lists and tag matching do not tell a learner whether they have the prerequisite concepts for a target problem or which practice problems will close a gap. The system should infer concept evidence from a public solved list, diagnose missing prerequisites, and rank a short, difficulty-aware practice sequence. A learner who imports their own accepted submissions should also be able to find a relevant personal template.

The goal is a useful, explainable practice recommendation, not a prediction that the learner will solve a problem. “Ready” means the defined prerequisite coverage is present; it is not a success probability.

## Users and modes

| User | Need |
| --- | --- |
| LeetCode learner with a public username | Personalized concept profile, diagnosis, and practice recommendations from their public solved list |
| Demo visitor | Immediate walkthrough using a preloaded, reproducible profile |
| Interviewer or reviewer | Inspect architecture, baselines, metrics, decisions, and failure cases |

Public solved history is sufficient for personalization. Personal code is only available after an explicit local or authorized import by its owner.

## MVP requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| M1 | Build a concept profile with confidence/evidence from a public solved list. | Given a valid username or demo fixture, show covered concepts and the solved problems supporting them. |
| M2 | Diagnose a target problem's prerequisites. | Return “Ready” or named missing concepts from the locked taxonomy, with an explanation based on coverage. |
| M3 | Rank practice recommendations for a query and for concept gaps. | Return an ordered list with relevant concepts, difficulty, and a reason for each item. |
| M4 | Order practice within a pattern family from easier to harder where appropriate. | A practice path exposes a defensible progression rather than an arbitrary list. |
| M5 | Retrieve personal code templates from accepted submissions imported by that user. | Opt-in import returns attributed snippets from that user's own corpus; no corpus means a clear unavailable state. |
| M6 | Expose core behavior through FastAPI and a simple Streamlit demo. | Demo mode and public-username mode can be exercised through the UI and API. |
| M7 | Evaluate ranking offline. | Reproducible results report NDCG@10, Recall@K, and MAP against tag-overlap and popularity baselines. |
| M8 | Diagnose prerequisites over a versioned DAG containing all 28 locked concept IDs. | Graph validates exact taxonomy coverage and acyclicity; diagnosis expands transitive ancestors with evidence. |
| M9 | Offer progressive retrieval-grounded hints with strict practice-mode safety checks. | Four-level hint endpoint; injection, solution request, out-of-domain and executable-output challenge set. |
| M10 | Package a repeatable local deployment. | Docker Compose configuration exposes UI/API on loopback and persists ignored local imports. |

Polished template cleaning and weak-area analytics remain later enhancements. The original foundation MVP did not require a full graph or mentor generation; owner scope amendment below adds these features.

## Boundaries and non-goals

- No private submissions from other users, credential sharing, or scraping private code.
- No full solution generation or automatic code writing from retrieved templates.
- No claim that prerequisite coverage estimates a user's probability of success.
- No LLM-only core ranker. Lightweight embeddings and a simple ranking model may improve a measured baseline later.
- No Node.js or heavy React frontend for MVP; no mandatory external vector database or cloud service.
- No production-scale multi-user hosting, real-time synchronization, or browser extension in MVP.

## Success criteria and evaluation

The MVP succeeds when the public-profile and demo journeys work end to end, diagnosis names traceable concepts, recommendations include understandable reasons, and imported personal snippets remain isolated to their owner. Ranking quality must **beat both** simple tag-overlap and popularity baselines on a frozen offline judgment set, with NDCG@10 as the primary comparison and Recall@K and MAP reported alongside it. The source BRD does not specify a numeric target or dataset size; those must be set and frozen with the evaluation set before tuning.

Record query definitions, candidate set, relevance rubric, split, baseline configuration, metric implementation, and random seeds. Report cold-start, sparse-history, mislabeled-concept, and no-submission cases as limitations or failure cases. Do not present unmeasured improvements as results.

## Data strategy

| Data | Source and use | Boundary |
| --- | --- | --- |
| Problem catalog | Public metadata: ID/title, difficulty, tags/topics, company tags where available, acceptance rate, and descriptions where permitted | Track source, collection date, license/terms, missing fields, and stable IDs; do not assume every public field is freely redistributable. |
| Solved list | Public LeetCode profile for a supplied username | Store only data needed to construct concept evidence; handle unavailable profiles and limited history explicitly. |
| Personal accepted submissions | One-time or occasional owner-authorized local import | Local-only by default; never commit raw code or mix users' corpora. |
| Demo and evaluation fixtures | Small, reproducible samples with documented provenance | Keep safe sample fixtures in Git; keep raw imports and generated personal data out of Git. |

The locked taxonomy in [CONCEPT_TAXONOMY.md](CONCEPT_TAXONOMY.md) is the controlled vocabulary for problem mappings, profile evidence, and missing-concept explanations. Concept extraction and profile scoring remain implementation work.

## Scope amendment — Socratic mentor and deployment (22 November 2026)

The project owner explicitly requested completion of the portfolio concept **LeetCode Knowledge-Aware RAG & Socratic Practice Mentor**, overriding the original foundation-MVP non-goals. This amendment adds difficulty/recency/frequency-weighted profile evidence, a versioned prerequisite DAG over the existing 28 taxonomy IDs, retrieval-grounded progressive hints, request/output safety checks, guardrail evaluation, and a reproducible local container deployment. It does not change any taxonomy ID or its meaning.

The mentor uses a deterministic local retrieval index over curated pattern cards and catalog invariants. It uses deterministic hints by default and can optionally call an Ollama model on the same machine. No remote LLM is called. The output filter screens generated text before returning it. The mentor refuses common code requests, prompt overrides, and unrelated questions. “RAG” means retrieval-grounded hint assembly; optional local generation is not a measured model-quality claim.

Deployment means a containerized trusted local application with both ports bound to loopback and local persistent storage. Public hosting and multi-user exposure remain out of scope until authentication, authorization, rate limiting, retention, and operational controls are implemented. No production security claim should be made for the owner acknowledgement field.

## Scope amendment — isolated demonstration pilot (22 November 2026)

The owner requested production engineering upgrades across the existing portfolio.
An optional `demo_only` serving profile now permits a separate fixture-only pilot:
personal-code endpoints are disabled and omitted from OpenAPI, public profile
fetching is rejected, and optional Ollama generation is disabled. Production mode
requires this profile plus a server-side operator API key. The UI does not offer
private imports in this profile. Its image contains only the safe sample catalog;
the dedicated Compose profile mounts no raw/personal data. Request bodies are
bounded and the image runs as a non-root user. This is not authenticated multi-user
hosting: TLS, external access controls, and per-client rate limits remain deployment
requirements. Trusted local behavior and the frozen evaluation set are preserved.

## Scope amendment — catalog coverage expansion (2 December 2026)

The owner approved a first catalog expansion guided by an owner-supplied practice
export. Select problems marked Accepted whose public metadata and standard
solutions support underrepresented concepts in the existing taxonomy. The catalog
ships public problem metadata and curated mappings. Account identifiers,
submission statuses, dates, counts and code stay out of the catalog and repository.

The serving catalog advances to `mvp-1.1`. Existing evaluations retain their
111-problem `mvp-1.0` snapshot and frozen judgments. Evaluating the expanded
catalog requires its own frozen pool and matching baseline coverage.

## Scope amendment — full catalog metadata import (2 December 2026)

The owner approved importing all 635 distinct problems marked Accepted in the
practice export. This expands the serving catalog to 677 public problems in
`mvp-1.2`. Catalog rows without curated concepts support title-based discovery.
Concept-based recommendations, prerequisite diagnosis, grounded hints and learner
evidence continue to require curated mappings. The original benchmark remains
pinned to its own version and pool.

## Scope amendment — complete serving catalog metadata (2 December 2026)

The owner requested topic tags and concept mappings for the DSA problems and
excluded SQL. The 641-problem serving catalog uses `mvp-2`, which preserves the
existing 28 concept IDs and definitions and adds string processing, state
simulation and computational geometry. The serving catalog, graph, profile and mentor use the new
version. The frozen benchmark retains its original taxonomy and inputs. Imported
topic-to-concept mappings record their evidence and need independent review before
claims about mapping accuracy or ranking quality.

## Scope amendment — familiar-problem ranking review (2 December 2026)

The owner approved a separate mapping audit and blinded evaluation for the
`mvp-1.3` DSA catalog. Eligible candidates are accepted problems in the
owner's local practice export that belong to that catalog. Existing query
wording and split assignments may be reused, while the new candidate pools,
method rankings and rubric are frozen before human labels. The original
benchmark keeps its input hashes. Mapping audit answers, relevance grades,
eligibility and candidate artifacts derived from the owner export stay local.
