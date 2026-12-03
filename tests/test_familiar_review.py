"""Exercise blind pooling and scoring using temporary synthetic grades."""

from collections import Counter
from pathlib import Path

import pytest

from scripts.evaluate_familiar_review import build_report
from scripts.grade_ranking_review import grade
from src.data.models import Problem
from src.evaluation.familiar_review import (
    MANIFEST,
    PROTOCOL,
    RANKINGS,
    URLS,
    WORKSHEET,
    mapping_sample,
    pool_rows,
    worksheet_sha256,
    write_json,
)
from src.evaluation.provenance import text_sha256
from src.evaluation.review import GRADE, NOTES, load_review, render_rows, save_review


def problem(identifier, difficulty="Easy", concept="arrays_hashing"):
    return Problem(
        identifier,
        f"Fixture {identifier}",
        difficulty,
        ("Fixture",),
        (concept,),
        None,
        f"https://leetcode.com/problems/fixture-{identifier}/",
        "2026-12-02",
        "Synthetic mapping.",
    )


def test_pool_unions_method_hits_and_blinds_rows():
    candidates = {idx: problem(idx) for idx in range(1, 8)}
    queries = [
        {
            "id": "example",
            "split": "test",
            "text": "Example",
            "methods": {"tag_overlap": [1, 2, 3], "candidate": [2, 4, 5]},
        }
    ]
    settings = {"seed": 42, "top_k": 2, "random_controls_per_query": 2}
    rows = pool_rows(candidates, queries, **settings)
    assert rows == pool_rows(candidates, queries, **settings)
    assert {1, 2, 4} <= {int(row["problem_id"]) for row in rows}
    assert len(rows) == 5
    assert all(not row[GRADE] and not row[NOTES] for row in rows)
    assert all("methods" not in row and "rank" not in row for row in rows)


def test_mapping_audit_spans_difficulty_and_required_concepts():
    topics = tuple(
        problem(i, difficulty, concept)
        for i, (difficulty, concept) in enumerate(
            (
                ("Easy", "arrays_hashing"),
                ("Easy", "simulation"),
                ("Medium", "arrays_hashing"),
                ("Medium", "string_processing"),
                ("Hard", "arrays_hashing"),
                ("Hard", "computational_geometry"),
                ("Hard", "arrays_hashing"),
            ),
            1,
        )
    )
    eligible = {1, 2, 3, 4, 5, 6}
    selected = mapping_sample(
        topics,
        eligible,
        seed=7,
        n_per_difficulty=2,
        required_concepts=["simulation", "string_processing", "computational_geometry"],
    )
    assert {p.problem_id for p in selected} == eligible
    assert Counter(p.difficulty for p in selected) == {
        "Easy": 2,
        "Medium": 2,
        "Hard": 2,
    }


@pytest.fixture
def local_bundle(tmp_path: Path):
    candidates = {idx: problem(idx) for idx in range(1, 4)}
    methods = {
        "tag_overlap": [1, 2, 3],
        "taxonomy_tfidf": [3, 1, 2],
        "oracle_concepts": [2, 1, 3],
    }
    queries = [
        {"id": name, "text": f"Synthetic {name}", "split": split, "methods": methods}
        for name, split in (("dev", "development"), ("held", "test"))
    ]
    rows = pool_rows(
        candidates, queries, seed=42, top_k=10, random_controls_per_query=0
    )
    worksheet = tmp_path / WORKSHEET
    save_review(worksheet, rows)
    frozen = render_rows(rows)
    write_json(
        tmp_path / RANKINGS, {"eligible_problem_ids": [1, 2, 3], "queries": queries}
    )
    write_json(
        tmp_path / URLS, {str(key): item.source for key, item in candidates.items()}
    )
    digest = worksheet_sha256(frozen)
    write_json(
        tmp_path / MANIFEST,
        {
            "protocol": PROTOCOL,
            "eligible_count": len(candidates),
            "catalog_version": "synthetic",
            "taxonomy_version": "synthetic",
            "popularity": {"status": "unavailable"},
            "pooling": {"top_k": 10},
            "worksheet_sha256_before_review": digest,
            "input_sha256": {
                filename: text_sha256(tmp_path / filename)
                for filename in (RANKINGS, URLS)
            },
        },
    )
    return worksheet, rows, digest


def test_test_only_scores_complete_test_and_ignores_blank_development(
    tmp_path, local_bundle
):
    worksheet, rows, _ = local_bundle
    with pytest.raises(ValueError, match="Every test pair"):
        build_report(tmp_path, worksheet, test_only=True)
    for row in rows:
        if row["split"] == "test":
            row[GRADE] = "2" if row["problem_id"] == "3" else "0"
    save_review(worksheet, rows)
    with pytest.raises(ValueError, match="blanks are unjudged"):
        build_report(tmp_path, worksheet)
    report = build_report(tmp_path, worksheet, test_only=True)
    assert report["evaluation_scope"] == "test only"
    assert set(report["splits"]) == {"test"}
    methods = report["splits"]["test"]["methods"]
    assert methods["taxonomy_tfidf"]["ndcg_at_10"] == {"mean": 1.0, "ci95": [1.0, 1.0]}
    assert methods["taxonomy_tfidf"]["paired_vs_tag_overlap"]["wins"] == 1
    assert methods["taxonomy_tfidf"]["judged_at_10"]["mean"] == 0.3
    assert report["queries"][0]["query_id"] == "held"


def test_frozen_rankings_can_never_change_after_grading(tmp_path, local_bundle):
    worksheet, rows, _ = local_bundle
    save_review(worksheet, [{**row, GRADE: "1"} for row in rows])
    with (tmp_path / RANKINGS).open("a", encoding="utf-8") as stream:
        stream.write(" ")
    with pytest.raises(ValueError, match="checksum changed"):
        build_report(tmp_path, worksheet)


def test_blind_grader_can_skip_development_and_keep_exact_problem_url(
    tmp_path, local_bundle, monkeypatch, capsys
):
    worksheet, rows, digest = local_bundle
    prompts = iter(["1", "", "q"])
    monkeypatch.setattr("builtins.input", lambda _: next(prompts))
    canonical = "https://leetcode.com/problems/exact-url/"
    grade(
        worksheet,
        rows,
        "Rubric",
        split="test",
        urls={row["problem_id"]: canonical for row in rows},
    )
    printed = capsys.readouterr().out
    assert "Synthetic held" in printed and "Synthetic dev" not in printed
    assert canonical in printed and "tag_overlap" not in printed
    assert "Pair 1/3" in printed
    persisted = load_review(worksheet, digest, require_complete=False)
    assert sum(bool(row[GRADE]) for row in persisted) == 1
    assert all(not row[GRADE] for row in persisted if row["split"] == "development")
