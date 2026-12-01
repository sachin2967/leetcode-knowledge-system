"""Exercise human-entry flow with synthetic rows in temporary files."""

import hashlib

import pytest

from scripts.grade_ranking_review import grade
from src.evaluation.review import GRADE, NOTES, agreement, load_review, render_rows


def test_blind_grade_pause_and_resume(tmp_path, monkeypatch, capsys):
    path = tmp_path / "synthetic.csv"
    rows = [
        {
            "query_id": "synthetic",
            "split": "test",
            "query": "Example query",
            "problem_id": str(index),
            "title": title,
            "difficulty": difficulty,
            GRADE: "",
            NOTES: "",
        }
        for index, title, difficulty in (
            (76, "Minimum Window Substring", "Hard"),
            (208, "Implement Trie (Prefix Tree)", "Medium"),
        )
    ]
    path.write_bytes(render_rows(rows).encode())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    first = iter(["oops", "1", "Synthetic note", "q"])
    monkeypatch.setattr("builtins.input", lambda _: next(first))
    grade(path, load_review(path, digest, require_complete=False), "Rubric")
    assert "Enter 0, 1, 2 or q." in capsys.readouterr().out
    persisted = load_review(path, digest, require_complete=False)
    assert [row[GRADE] for row in persisted] == ["1", ""]
    assert persisted[0][NOTES] == "Synthetic note"

    second = iter(["2", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(second))
    grade(path, persisted, "Rubric")
    output = capsys.readouterr().out
    assert "Example query" in output
    assert "Implement Trie (Prefix Tree) (Medium)" in output
    assert "https://leetcode.com/problems/implement-trie-prefix-tree/" in output
    assert "Minimum Window Substring" not in output
    assert "Synthetic note" not in output
    assert "Worksheet complete." in output
    assert [row[GRADE] for row in load_review(path, digest)] == ["1", "2"]


@pytest.mark.parametrize(
    ("left", "right", "overlap", "kappa"),
    [
        ("0120", "021 ", 3, 0.5),
        ("02", "02", 2, 1.0),
        ("11", "11", 2, None),
        ("0 ", " 2", 0, None),
        ("02", "20", 2, -1.0),
    ],
)
def test_quadratic_weighted_agreement(left, right, overlap, kappa):
    def grades(text):
        return [{GRADE: character.strip()} for character in text]

    assert agreement(grades(left), grades(right)) == {
        "weights": "quadratic",
        "overlap": overlap,
        "kappa": kappa,
    }
