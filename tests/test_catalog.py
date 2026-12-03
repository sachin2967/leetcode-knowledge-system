"""Local contract tests for curated catalog validation and storage."""

import json
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from src.data.catalog import load_seed, read_json, read_sqlite, write_json, write_sqlite
from src.data.catalog_topics import project_topic
from src.data.models import (
    CATALOG_METADATA_VERSION,
    SERVING_CATALOG_VERSION,
    SERVING_TAXONOMY_VERSION,
)
from src.data.validation import (
    CatalogValidationError,
    load_serving_taxonomy,
    load_taxonomy_ids,
    validate_catalog,
    validate_problem,
)

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY = load_taxonomy_ids(ROOT / "docs/CONCEPT_TAXONOMY.md")


@pytest.fixture(scope="module")
def problems():
    return load_seed(ROOT / "data/sample/problems_seed.psv", TAXONOMY)


def test_seed_size_coverage_and_known_mappings(problems) -> None:
    assert 80 <= len(problems) <= 120
    assert set().union(*(p.concepts for p in problems)) == TAXONOMY
    by_id = {p.problem_id: p for p in problems}
    assert by_id[1].title == "Two Sum"
    assert by_id[1].concepts == ("arrays_hashing",)
    assert by_id[20].concepts == ("stack",)
    assert by_id[146].concepts == ("arrays_hashing", "linked_lists")
    assert by_id[200].concepts == ("graph_traversal",)
    assert by_id[322].concepts == ("knapsack_dp", "dynamic_programming")
    assert by_id[2276].concepts == ("segment_tree", "lazy_propagation", "intervals")


@pytest.mark.parametrize(
    "changes",
    [
        {"problem_id": 0},
        {"title": ""},
        {"difficulty": "Expert"},
        {"tags": ()},
        {"concepts": ("unknown_id",)},
        {"source": ""},
        {"source": "https://leetcode.com.example.org/problems/two-sum/"},
        {"collected_at": "yesterday"},
        {"acceptance_rate": 101.0},
        {"notes": ""},
    ],
)
def test_invalid_problem_fields_rejected(problems, changes) -> None:
    with pytest.raises(CatalogValidationError):
        validate_problem(replace(problems[0], **changes), TAXONOMY)


def test_duplicate_id_rejected(problems) -> None:
    with pytest.raises(CatalogValidationError, match="Duplicate problem_id"):
        validate_catalog((problems[0], problems[0]), TAXONOMY)


def test_json_and_sqlite_round_trip(tmp_path: Path, problems) -> None:
    json_path = tmp_path / "catalog.json"
    sqlite_path = tmp_path / "catalog.sqlite3"
    write_json(json_path, problems, TAXONOMY)
    write_sqlite(sqlite_path, problems, TAXONOMY)
    assert read_json(json_path, TAXONOMY) == problems
    assert read_sqlite(sqlite_path, TAXONOMY) == problems
    first_snapshot = sqlite_path.read_bytes()
    write_sqlite(sqlite_path, problems, TAXONOMY)
    assert sqlite_path.read_bytes() == first_snapshot
    with sqlite3.connect(sqlite_path) as db:
        reason = db.execute(
            "SELECT reason FROM concept_mappings WHERE problem_id=1"
        ).fetchone()[0]
    assert "complement" in reason


def test_committed_catalog_exports_match_seed(problems) -> None:
    sample = ROOT / "data/sample"
    assert read_json(sample / "catalog_mvp-1.0.json", TAXONOMY) == problems
    assert read_sqlite(sample / "catalog_mvp-1.0.sqlite3", TAXONOMY) == problems


def test_serving_catalog_fully_maps_current_dsa_pool(problems) -> None:
    sample = ROOT / "data/sample"
    taxonomy = load_serving_taxonomy(ROOT)
    prior = read_json(
        sample / f"catalog_{CATALOG_METADATA_VERSION}.json",
        TAXONOMY,
        version=CATALOG_METADATA_VERSION,
    )
    curated = {row.problem_id: row for row in prior if row.concepts}
    assert len(curated) == 127
    assert all(curated[row.problem_id] == row for row in problems)
    assert set(TAXONOMY) < taxonomy
    topics = load_seed(
        sample / f"problems_topics_{SERVING_CATALOG_VERSION}.psv", taxonomy
    )
    expected = validate_catalog((*curated.values(), *topics), taxonomy)
    assert len(topics) == 514 and len(expected) == 641
    assert all(
        item.tags and item.concepts and "Database" not in item.tags for item in expected
    )

    json_path = sample / f"catalog_{SERVING_CATALOG_VERSION}.json"
    sqlite_path = sample / f"catalog_{SERVING_CATALOG_VERSION}.sqlite3"
    release = {
        "version": SERVING_CATALOG_VERSION,
        "taxonomy_version": SERVING_TAXONOMY_VERSION,
    }
    assert read_json(json_path, taxonomy, **release) == expected
    assert read_sqlite(sqlite_path, taxonomy, **release) == expected
    with pytest.raises(CatalogValidationError, match="version"):
        read_json(json_path, taxonomy, version=SERVING_CATALOG_VERSION)
    with pytest.raises(CatalogValidationError, match="version"):
        read_sqlite(sqlite_path, taxonomy, version=SERVING_CATALOG_VERSION)

    removed = {p.problem_id for p in prior} - {p.problem_id for p in expected}
    assert len(removed) == 36 and {175, 1934, 2356} <= removed
    assert all(item.acceptance_rate is None for item in topics)


def test_topic_projection_prefers_specific_evidence_and_rejects_unsupported_topics() -> (
    None
):
    assert project_topic(1, ("Array", "Trie"))[0] == "trie"
    assert project_topic(2801, ("String", "Dynamic Programming"))[0] == "digit_dp"
    assert project_topic(4081, ("Dynamic Programming", "Math"))[0] == "knapsack_dp"
    with pytest.raises(CatalogValidationError, match="No supported concept"):
        project_topic(1, ("Database",))


def test_json_rejects_missing_fields_and_wrong_version(
    tmp_path: Path, problems
) -> None:
    path = tmp_path / "catalog.json"
    write_json(path, problems, TAXONOMY)
    payload = json.loads(path.read_text(encoding="utf-8"))
    del payload["problems"][0]["source"]
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CatalogValidationError, match="missing"):
        read_json(path, TAXONOMY)
    payload["catalog_version"] = "mvp-2.0"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CatalogValidationError, match="version"):
        read_json(path, TAXONOMY)


def test_seed_rejects_unknown_concept(tmp_path: Path) -> None:
    path = tmp_path / "seed.psv"
    path.write_text(
        "problem_id|title|difficulty|tags|concepts|notes\n"
        "1|Two Sum|Easy|Array|made_up|Unknown mapping\n",
        encoding="utf-8",
    )
    with pytest.raises(CatalogValidationError, match="unknown concepts"):
        load_seed(path, TAXONOMY)
