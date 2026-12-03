"""Validate the metadata import with synthetic account exports."""

import csv
from pathlib import Path

import pytest

from src.data.catalog import load_seed
from src.data.practice_export import read_practice_export, write_metadata_seed
from src.data.validation import CatalogValidationError, load_taxonomy_ids

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY = load_taxonomy_ids(ROOT / "docs/CONCEPT_TAXONOMY.md")
HEADERS = (
    "Problem No",
    "Problem Name",
    "Difficulty",
    "LeetCode URL",
    "Status",
    "Submission Info",
)


def make_export(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(HEADERS)
        writer.writerows(rows)


def test_export_filters_deduplicates_and_emits_only_public_metadata(tmp_path):
    source = tmp_path / "input.csv"
    seed = tmp_path / "seed.psv"
    two_sum = (1, "Two Sum", "Easy", "https://leetcode.com/problems/two-sum/")
    new = (
        999999,
        "Synthetic Title",
        "Hard",
        "https://leetcode.com/problems/synthetic-title/",
    )
    existing = load_seed(ROOT / "data/sample/problems_seed.psv", TAXONOMY)
    make_export(
        source,
        [
            (*new, " Accepted ", "private sample field"),
            (*two_sum, "Accepted", "irrelevant sample field"),
            (*new, "accepted", "a second synthetic attempt"),
            (12, "Excluded", "Easy", "", "Wrong Answer", "excluded"),
        ],
    )
    additions, audit = read_practice_export(source, existing, TAXONOMY, "2026-12-02")
    assert audit == {
        "input_rows": 4,
        "excluded_non_accepted_rows": 1,
        "duplicate_accepted_rows": 1,
        "distinct_accepted_ids": 2,
        "existing_catalog_matches": 1,
        "metadata_only_additions": 1,
        "serving_catalog_size": len(existing) + 1,
    }
    write_metadata_seed(seed, additions)
    assert load_seed(seed, TAXONOMY) == additions
    text = seed.read_text(encoding="utf-8")
    assert text.splitlines()[0] == "problem_id|title|difficulty|source|collected_at"
    assert "private sample field" not in text


@pytest.mark.parametrize(
    ("rows", "error"),
    [
        (
            [
                (
                    1,
                    "Other",
                    "Easy",
                    "https://leetcode.com/problems/other/",
                    "Accepted",
                    "",
                )
            ],
            "conflicts with curated ID 1",
        ),
        (
            [
                (
                    999990,
                    "First",
                    "Easy",
                    "https://leetcode.com/problems/first/",
                    "Accepted",
                    "",
                ),
                (
                    999990,
                    "Second",
                    "Easy",
                    "https://leetcode.com/problems/second/",
                    "Accepted",
                    "",
                ),
            ],
            "Conflicting accepted rows",
        ),
        (
            [
                (
                    999999,
                    "Wrong URL",
                    "Easy",
                    "https://example.org/problems/wrong-url/",
                    "Accepted",
                    "",
                )
            ],
            "unexpected source",
        ),
    ],
)
def test_export_rejects_identity_conflicts_and_invalid_sources(tmp_path, rows, error):
    source = tmp_path / "input.csv"
    make_export(source, rows)
    existing = load_seed(ROOT / "data/sample/problems_seed.psv", TAXONOMY)
    with pytest.raises(CatalogValidationError, match=error):
        read_practice_export(source, existing, TAXONOMY, "2026-12-02")
