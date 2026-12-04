from pathlib import Path

import numpy as np
import pytest

from src.data.catalog import read_json
from src.data.models import SERVING_CATALOG_VERSION, SERVING_TAXONOMY_VERSION, Problem
from src.data.validation import load_serving_taxonomy
from src.mentor.guardrails import contains_executable_solution
from src.retrieval.bm25 import BM25Index, tokenize
from src.retrieval.corpus import (
    SECTION_LEVELS,
    CorpusError,
    build_corpus,
    load_concept_notes,
    parse_concept_notes,
    problem_card,
)
from src.retrieval.embeddings import HashingEmbedder
from src.retrieval.index import KnowledgeIndex, SearchFilter, StaleIndexError

ROOT = Path(__file__).resolve().parents[1]
NOTES = ROOT / "data/knowledge/concept_notes"
TAXONOMY = load_serving_taxonomy(ROOT)
CATALOG = read_json(
    ROOT / f"data/sample/catalog_{SERVING_CATALOG_VERSION}.json",
    TAXONOMY,
    version=SERVING_CATALOG_VERSION,
    taxonomy_version=SERVING_TAXONOMY_VERSION,
)


@pytest.fixture(scope="module")
def corpus():
    return build_corpus(NOTES, CATALOG, TAXONOMY)


@pytest.fixture(scope="module")
def index(corpus):
    return KnowledgeIndex.build(corpus, HashingEmbedder())


def test_concept_notes_cover_every_serving_concept_and_section() -> None:
    chunks = load_concept_notes(NOTES, TAXONOMY)
    assert len(chunks) == len(TAXONOMY) * len(SECTION_LEVELS)
    assert {c.concepts[0] for c in chunks} == set(TAXONOMY)


def test_concept_notes_contain_no_executable_solutions() -> None:
    for chunk in load_concept_notes(NOTES, TAXONOMY):
        assert not contains_executable_solution(chunk.text), chunk.chunk_id


def test_chunks_carry_context_header_and_hint_level() -> None:
    chunk = next(
        c
        for c in load_concept_notes(NOTES, TAXONOMY)
        if c.chunk_id == "concept:monotonic_stack:invariant"
    )
    assert chunk.text.startswith("Concept: monotonic stack. Section: Invariant.")
    assert "Builds on: stack." in chunk.text
    assert chunk.min_hint_level == 3


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("# not_a_concept\n## Recognition\nx", "unknown concept"),
        ("# stack\n## Secret answer\nx", "unknown section"),
        ("# stack\n## Recognition\n", "empty section"),
        ("# stack\n## Recognition\ndef solve(nums):", "code-like"),
    ],
)
def test_malformed_notes_are_rejected(text: str, message: str) -> None:
    with pytest.raises(CorpusError, match=message):
        parse_concept_notes(text, "bad.md", TAXONOMY)


def test_problem_cards_are_metadata_only_and_gate_curated_insights(corpus) -> None:
    cards = [c for c in corpus if c.kind == "problem_card"]
    assert len(cards) == sum(1 for p in CATALOG if p.concepts)
    two_sum = next(c for c in cards if c.problem_id == 1)
    assert two_sum.min_hint_level == 2
    assert "Key insight: Hash lookup finds the needed complement." in two_sum.text
    unmapped = Problem(9999, "Unmapped", "Easy", (), (), None, "test", "2026-12-04", "")
    assert problem_card(unmapped) is None


def test_bm25_prefers_documents_with_rare_matching_terms() -> None:
    bm25 = BM25Index(["heap of tasks", "stack of plates", "stack stack monotonic"])
    scores = bm25.scores("monotonic stack")
    assert int(np.argmax(scores)) == 2
    assert scores[0] == 0
    assert tokenize("What is the Heap?") == ["heap"]


def test_bm25_retrieves_the_matching_concept(index) -> None:
    hits = index.search_bm25("next greater element histogram rectangle", k=3)
    assert hits[0].chunk.concepts == ("monotonic_stack",)
    assert [h.rank for h in hits] == [1, 2, 3]


def test_filters_enforce_hint_level_concept_and_kind(index) -> None:
    level_one = SearchFilter(max_hint_level=1, concepts={"sliding_window"})
    for search in (index.search_bm25, index.search_dense):
        hits = search("window invariant pitfalls shrink", 50, level_one)
        assert hits
        assert all(h.chunk.min_hint_level == 1 for h in hits)
        assert all("sliding_window" in h.chunk.concepts for h in hits)
    notes_only = index.search_dense("graph", 20, SearchFilter(kinds={"concept_note"}))
    assert all(h.chunk.kind == "concept_note" for h in notes_only)


def test_search_is_deterministic_and_bm25_skips_non_matches(index) -> None:
    first = [h.chunk.chunk_id for h in index.search_dense("union find components", 10)]
    second = [h.chunk.chunk_id for h in index.search_dense("union find components", 10)]
    assert first == second
    assert index.search_bm25("zzzqqq", 5) == []


def test_index_round_trip_and_stale_detection(tmp_path: Path, corpus, index) -> None:
    manifest = index.save(tmp_path)
    assert manifest["chunk_count"] == len(corpus)
    loaded = KnowledgeIndex.load(tmp_path, HashingEmbedder(), expected_chunks=corpus)
    assert loaded.chunks == index.chunks
    assert np.allclose(loaded.embeddings, index.embeddings)

    with pytest.raises(StaleIndexError, match="built with"):
        KnowledgeIndex.load(tmp_path, HashingEmbedder(dimension=64))
    with pytest.raises(StaleIndexError, match="sources changed"):
        KnowledgeIndex.load(tmp_path, HashingEmbedder(), expected_chunks=corpus[:-1])
