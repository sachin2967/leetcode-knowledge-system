import numpy as np

from src.data.models import Problem
from src.retrieval.corpus import Chunk
from src.retrieval.embeddings import HashingEmbedder
from src.retrieval.index import KnowledgeIndex
from src.retrieval.routing import (
    RoutingConfig,
    TitleLinker,
    concept_votes,
    search_routed,
)


def _problem(pid, title, concepts=("stack",)):
    return Problem(pid, title, "Medium", (), concepts, None, "test", "2026-12-04", "")


def _note(concept, section, level):
    return Chunk(f"concept:{concept}:{section.lower()}", "concept_note",
                 f"{concept} {section} notes", (concept,), section, level, "test")


def _card(pid, title, concepts, level=2):
    return Chunk(f"problem:{pid}", "problem_card", f"Problem {pid}: {title}",
                 tuple(concepts), "Key insight", level, "test", pid)


CHUNKS = [
    _note("stack", "Recognition", 1),
    _note("stack", "Invariant", 3),
    _note("monotonic_stack", "Recognition", 1),
    _note("monotonic_stack", "Invariant", 3),
    _note("heap_priority_queue", "Recognition", 1),
    _card(739, "Daily Temperatures warmer day", ["monotonic_stack"]),
    _card(20, "Valid Parentheses brackets", ["stack"]),
]


class _Flat:
    name = "flat"

    def score(self, query, documents):
        return np.zeros(len(documents))


def test_title_linker_matches_multiword_titles_and_skips_ambiguity() -> None:
    linker = TitleLinker([
        _problem(739, "Daily Temperatures"),
        _problem(208, "Implement Trie (Prefix Tree)"),
        _problem(135, "Candy"),
        _problem(1, "Same Name"),
        _problem(2, "Same Name"),
    ])
    assert linker.link("stuck on daily temperatures, help") == 739
    assert linker.link("Implement Trie: node layout?") == 208
    assert linker.link("I like candy") is None
    assert linker.link("same name problem") is None
    assert linker.link("") is None


def test_concept_votes_use_cards_anchor_and_optional_prerequisites() -> None:
    index = KnowledgeIndex.build(CHUNKS, HashingEmbedder())
    votes = concept_votes(index, "warmer day temperatures", None, RoutingConfig())
    assert max(votes, key=votes.get) == "monotonic_stack"
    assert max(votes.values()) == 1.0

    anchored = concept_votes(index, "nothing matches", 20, RoutingConfig(card_votes=1))
    assert anchored["stack"] == 1.0

    expanded = concept_votes(
        index, "warmer day temperatures", None, RoutingConfig(prerequisite_factor=0.5)
    )
    assert expanded.get("stack", 0) > votes.get("stack", 0)


def test_routed_search_returns_notes_and_pins_only_an_allowed_anchor() -> None:
    index = KnowledgeIndex.build(CHUNKS, HashingEmbedder())
    linker = TitleLinker([_problem(739, "Daily Temperatures", ("monotonic_stack",))])
    config = RoutingConfig(concept_weight=1.0, expand_top_concepts=1)

    hits = search_routed(index, "daily temperatures hint", _Flat(), linker, 3, 10, config)
    assert hits[0].chunk.chunk_id == "problem:739"
    assert [h.rank for h in hits] == list(range(1, len(hits) + 1))
    assert all(h.chunk.kind == "concept_note" for h in hits[1:])
    # Voted-concept notes are injected and boosted above the rest.
    assert {h.chunk.chunk_id for h in hits[1:3]} == {
        "concept:monotonic_stack:recognition", "concept:monotonic_stack:invariant"
    }

    level_one = search_routed(index, "daily temperatures hint", _Flat(), linker, 1, 10, config)
    assert all(h.chunk.kind == "concept_note" for h in level_one)  # card hidden at level 1
    assert all(h.chunk.min_hint_level == 1 for h in level_one)
    assert level_one[0].chunk.chunk_id == "concept:monotonic_stack:recognition"
