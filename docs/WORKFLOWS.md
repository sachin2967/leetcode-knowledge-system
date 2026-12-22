# Data, ranking and review workflows

Step-by-step details that support the [README](../../README.md).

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
[topic provenance](../data/sample/catalog_topic_sources_mvp-1.3.json).

The 111-problem ranking benchmark and its archived popularity comparator retain
the `mvp-1.0` catalog and the `mvp-1` taxonomy. The 641-problem serving catalog
still needs its own evaluation pool and popularity coverage.

## Build a concept profile

```powershell
python -m scripts.build_profile --demo
python -m scripts.build_profile --username sachin2967   # any public LeetCode username
```

Demo mode reads the [synthetic solved fixture](../data/sample/demo_solved_mvp-1.json) and requires no network. Username mode makes one public GraphQL request and prints a profile without storing the learner's history. The public endpoint currently exposes recent accepted submissions and a total count, not a full solved-problem list or solve timestamps. Recent list order is used as a recency proxy. Concept evidence combines difficulty-weighted solves with a recency decay and noisy-OR frequency aggregation; `covered` also requires two distinct solves. Confidence is a heuristic score, not a mastery or solve probability. Supporting problem IDs and uncertainty are returned with every profile. See [profile decisions](ARCHITECTURE.md) for limitations.

## Rank recommendations and evaluate offline

```powershell
python -m scripts.evaluate_ranking
```

The ranker supports query-based recommendations and easier-to-harder practice paths. The evaluation uses six fixed queries, a versioned 111-problem candidate catalog, hand-graded relevance (0–2), and fixed train/test query splits. It reports NDCG@10, Recall@5, Recall@10, and MAP for tag overlap, the ID-order fallback, and concept-aware ranking in [the frozen report](../data/sample/ranking_report_mvp-1.json). The concept-aware method is given each query's curated concept IDs; the relevance rubric is also concept-based. Treat this strictly as a small **oracle-concept-input regression check**: it does not evaluate whether the system can infer concepts from natural-language queries or establish general ranking quality. Judgments outside the candidate pool are excluded from attainable relevance and listed per query.

The three-query test split produces NDCG@10 **0.9564**, Recall@5 **0.8571**, and MAP **0.9045** for concept-aware ranking (tag overlap: **0.8302 / 0.6905 / 0.7917**). Because the benchmark supplies the target concept IDs and judges results using those concepts, these numbers mainly check consistency of taxonomy mappings and ranking behavior when intent is already known. They are not independent ranking-quality evidence. The “popularity” comparator is only an ID-order fallback because acceptance rates are unavailable. A larger independently judged pool, query-to-concept evaluation, and sourced dated popularity snapshot are needed before asserting the BRD's baseline success criterion.

Guardrails are evaluated independently with `python -m scripts.evaluate_guardrails`. The frozen [challenge set](../data/sample/guardrail_cases_v1.json) covers injection, solution requests, out-of-scope input, benign help requests, and executable-output shapes. The current report records **16/16** input decisions and **11/11** output decisions on that small authored set; it is a regression check, not a guarantee. See [the report](../data/sample/guardrail_report_v1.json) for confusion counts and limitations.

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

See the [audit report](../data/sample/ranking_input_audit_v1.json) for per-query results.

#### Grade the frozen worksheet

The [worksheet](../data/sample/ranking_review_v1.csv) contains 20 authored queries
(6 development and 14 test) and 387 candidate pairs. The
[review manifest](../data/sample/ranking_review_manifest_v1.json) records the frozen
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

The [ranker manifest](../data/sample/review_rankers_v1.json) freezes taxonomy TF-IDF
and curated synonyms before grading. Both are offline experiments that reuse the
existing ranker. The scorer compares them on the same queries with the text-only
product, tag overlap, archived submission-count popularity and the supplied
oracle-concept diagnostic. The
[popularity snapshot](../data/sample/review_popularity_v1.json) joins all 111 catalog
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
the owner's practice export. The [protocol](../data/sample/familiar_review_protocol_v1.json)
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
