"""Synthetic grades cover both splits without touching the real worksheet."""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from scripts.evaluate_reviewed_ranking import (
    build_report,
    config_sha256,
    load_popularity,
    load_ranker_manifest,
)
from src.data.catalog import read_json, write_json
from src.data.validation import load_taxonomy_ids
from src.evaluation.provenance import text_sha256
from src.evaluation.review import GRADE, NOTES, load_manifest, load_review, render_rows
from src.evaluation.review_metrics import score_ranking
from src.ranking.query_concepts import synonym_mapper, taxonomy_mapper

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data/sample"


def write_json_file(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return text_sha256(path)


def test_registered_inputs_and_popularity_match_frozen_catalog():
    manifest = load_manifest(SAMPLE)
    rankers = load_ranker_manifest(ROOT)
    rows = load_review(
        SAMPLE / "ranking_review_v1.csv",
        manifest["worksheet_sha256_before_review"],
        require_complete=False,
    )
    assert len(rows) == 387
    taxonomy = load_taxonomy_ids(ROOT / "docs/CONCEPT_TAXONOMY.md")
    problems = read_json(SAMPLE / "catalog_mvp-1.0.json", taxonomy)
    ranking, source = load_popularity(
        SAMPLE, rankers["popularity"], {problem.problem_id for problem in problems}
    )
    assert len(ranking) == 111
    assert source["metric"] == "total_submissions"


def test_text_mappers_use_taxonomy_and_whole_phrase_boundaries():
    tfidf = taxonomy_mapper(ROOT / "docs/CONCEPT_TAXONOMY.md", 1, [])
    synonym = synonym_mapper({"union_find": ["disjoint set", "dsu"]})
    assert tfidf("topological ordering") == ("topological_sort",)
    assert tfidf("quux") == ()
    assert synonym("DISJOINT-set") == ("union_find",)
    assert synonym("dsuffix") == ()


def test_unjudged_candidates_are_condensed_but_reduce_raw_coverage():
    ids = [7, 8, 2, 1]
    # 2 is explicitly irrelevant; 7 and 8 are unjudged and therefore removed.
    scores = score_ranking(ids, {1: 2, 2: 0, 3: 1})
    assert scores["unjudged_top_10_ids"] == [7, 8]
    assert scores["judged_at_10"] == 0.2
    assert scores["recall_at_5"] == scores["recall_at_10"] == 0.5
    assert scores["map"] == 0.25
    assert 0 < scores["ndcg_at_10"] < 1


@pytest.fixture
def scored_fixture(tmp_path):
    directory = tmp_path / "data/sample"
    directory.mkdir(parents=True)
    taxonomy_path = tmp_path / "docs/CONCEPT_TAXONOMY.md"
    taxonomy_path.parent.mkdir()
    taxonomy_path.write_bytes((ROOT / "docs/CONCEPT_TAXONOMY.md").read_bytes())
    taxonomy = load_taxonomy_ids(taxonomy_path)
    original = read_json(SAMPLE / "catalog_mvp-1.0.json", taxonomy)[:3]
    problems = tuple(
        replace(
            problem,
            title=title,
            tags=(tag,),
            concepts=(concept,),
        )
        for problem, (title, tag, concept) in zip(
            original,
            (
                ("Beacon Word", "plain", "arrays_hashing"),
                ("Mapped Beacon", "graph", "binary_search"),
                ("Other Synthetic Title", "other", "sliding_window"),
            ),
            strict=True,
        )
    )
    catalog = directory / "catalog_mvp-1.0.json"
    write_json(catalog, problems, taxonomy)
    queries = [
        {"id": query_id, "split": split, "text": "plain beacon"}
        for query_id, split in (
            ("dev", "development"),
            ("test1", "test"),
            ("test2", "test"),
        )
    ]
    queries_file = directory / "review_queries_v1.json"
    queries_hash = write_json_file(
        queries_file,
        {"version": "synthetic", "purpose": "test fixture", "queries": queries},
    )
    rows = []
    for query, grades in zip(
        queries, (("0", "2"), ("0", "2"), ("2", "0")), strict=True
    ):
        for problem, value in zip(problems[:2], grades, strict=True):
            rows.append(
                {
                    "query_id": query["id"],
                    "split": query["split"],
                    "query": query["text"],
                    "problem_id": str(problem.problem_id),
                    "title": problem.title,
                    "difficulty": problem.difficulty,
                    GRADE: value,
                    NOTES: "",
                }
            )
    rows.append({**rows[-1], "problem_id": "9999", GRADE: "2"})
    worksheet = directory / "synthetic.csv"
    worksheet.write_bytes(render_rows(rows).encode())
    manifest_file = directory / "ranking_review_manifest_v1.json"
    write_json_file(
        manifest_file,
        {
            "queries_sha256": queries_hash,
            "catalog_sha256": text_sha256(catalog),
            "worksheet_sha256_before_review": hashlib.sha256(
                render_rows(rows, blank=True).encode()
            ).hexdigest(),
            "seed": 42,
            "rubric": "Synthetic grades.",
        },
    )
    oracle_file = directory / "review_oracle_concepts_v1.json"
    oracle_hash = write_json_file(
        oracle_file,
        {
            "concept_ids": {q["id"]: ["binary_search"] for q in queries},
            "provenance": "synthetic",
        },
    )
    configs = {
        "taxonomy_tfidf": {"top_k": 1, "stop_words": []},
        "curated_synonyms": {"phrases": {"binary_search": ["beacon"]}},
    }
    snapshot = directory / "counts.json"
    counts_hash = write_json_file(
        snapshot,
        {
            "metric": "total_submissions",
            "counts": {
                str(p.problem_id): value
                for p, value in zip(problems, (20, 12, 30), strict=True)
            },
            "provenance": {
                "source": "synthetic",
                "terms": "synthetic",
                "snapshot_date": "2020-01-01",
                "retrieved_on": "2026-12-02",
                "date_basis": "synthetic",
            },
        },
    )
    write_json_file(
        directory / "review_rankers_v1.json",
        {
            "rankers": {
                name: {
                    "configuration": config,
                    "configuration_sha256": config_sha256(config),
                }
                for name, config in configs.items()
            },
            "input_sha256": {str(oracle_file.relative_to(tmp_path)): oracle_hash},
            "popularity": {
                "status": "available",
                "file": snapshot.name,
                "sha256": counts_hash,
            },
        },
    )
    return worksheet, rows


def test_scored_report_is_reproducible_and_keeps_splits_separate(
    tmp_path, scored_fixture
):
    worksheet, rows = scored_fixture
    secondary = tmp_path / "second-rater.csv"
    secondary.write_bytes(
        render_rows([rows[0], *({**row, GRADE: ""} for row in rows[1:])]).encode()
    )
    report = build_report(tmp_path, worksheet, secondary)
    assert report == build_report(tmp_path, worksheet, secondary)
    assert report["grader_count"] == 2
    assert report["graders_used_for_ranking_metrics"] == 1
    assert report["inter_rater_agreement"]["overlap"] == 1
    development, test = (report["splits"][key] for key in ("development", "test"))
    assert development["purpose"] == "diagnostics only"
    assert development["query_count"] == 1
    assert test["query_count"] == 2
    assert set(test["methods"]) == {
        "tag_overlap",
        "text_only_product",
        "oracle_concepts",
        "popularity",
        "taxonomy_tfidf",
        "curated_synonyms",
    }
    synonym = test["methods"]["curated_synonyms"]
    paired = synonym["paired_vs_tag_overlap"]
    assert (paired["wins"], paired["ties"], paired["losses"]) == (1, 0, 1)
    assert paired["ndcg_at_10_delta"]["mean"] == pytest.approx(0)
    assert synonym["ndcg_at_10"]["ci95"][1] == 1
    assert synonym["ndcg_at_10"]["ci95"][0] < 1
    assert report["queries"][2]["judgments_outside_catalog"] == [9999]
    assert report["queries"][2]["methods"]["popularity"]["judged_at_10"] == 0.2


def test_report_rejects_blanks_and_mutated_ranker_configuration(
    tmp_path, scored_fixture
):
    worksheet, rows = scored_fixture
    worksheet.write_bytes(render_rows(rows, blank=True).encode())
    with pytest.raises(ValueError, match="blanks are unjudged"):
        build_report(tmp_path, worksheet)
    worksheet.write_bytes(render_rows(rows).encode())
    path = tmp_path / "data/sample/review_rankers_v1.json"
    changed = json.loads(path.read_text(encoding="utf-8"))
    changed["rankers"]["taxonomy_tfidf"]["configuration"]["top_k"] = 2
    write_json_file(path, changed)
    with pytest.raises(ValueError, match="configuration checksum"):
        build_report(tmp_path, worksheet)


def test_popularity_refuses_incomplete_or_changed_file(tmp_path):
    assert load_popularity(tmp_path, {"status": "unavailable"}, {1})[0] is None
    path = tmp_path / "incomplete.json"
    frozen = {
        "status": "available",
        "file": path.name,
        "sha256": write_json_file(
            path,
            {
                "metric": "total_submissions",
                "counts": {"1": 123},
                "provenance": {
                    "source": "synthetic",
                    "terms": "synthetic",
                    "snapshot_date": "2020-01-01",
                    "retrieved_on": "2026-12-02",
                    "date_basis": "synthetic",
                },
            },
        ),
    }
    with pytest.raises(ValueError, match="every catalog ID"):
        load_popularity(tmp_path, frozen, {1, 2})
    write_json_file(path, {})
    with pytest.raises(ValueError, match="checksum"):
        load_popularity(tmp_path, frozen, {1})
