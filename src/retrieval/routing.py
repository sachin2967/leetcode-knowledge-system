"""Concept-routed retrieval: use the problem-concept graph to find hint material.

Step 2 showed that problem cards crowd concept notes out of the top results,
even though the cards a retriever finds usually carry the right concept labels.
This module turns that around and uses cards as evidence instead of as results:

1. **Title linking.** If the query names a catalog problem, that problem is the
   anchor. Its card is pinned first when the hint level allows it, and its
   concepts always vote.
2. **Concept voting.** Hybrid search over problem cards only, with no level
   filter, because labels guide routing and are never shown. The top cards'
   concept labels vote with weight 1/rank. Optionally, votes also flow to direct
   prerequisites in the serving DAG.
3. **Note retrieval.** Hybrid search over level-allowed concept notes, plus
   every allowed note of the top-voted concepts. The candidates are rescored by
   the cross-encoder, min-max normalised, and given a bonus of
   ``concept_weight * vote``.

Results contain concept notes and at most one problem card, the linked anchor.
Settings are chosen on the dev split only (see scripts/tune_routing_dev.py).
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

from src.data.models import Problem
from src.knowledge_profile.prerequisite_graph import SERVING_DEPENDENCIES
from src.retrieval.hybrid import Reranker, search_hybrid
from src.retrieval.index import KnowledgeIndex, SearchFilter, SearchHit

_WORD = re.compile(r"[a-z0-9]+")
_PARENTHETICAL = re.compile(r"\s*\([^)]*\)")


@dataclass(frozen=True)
class RoutingConfig:
    concept_weight: float = 1.0
    card_votes: int = 10
    note_depth: int = 30
    expand_top_concepts: int = 2
    prerequisite_factor: float = 0.0
    anchor_vote: float = 2.0


# Chosen on the dev split (data/sample/routing_dev_grid_v1.json) before any test
# run. Best dev nDCG@10 was w0.5/x2/p0.5 at 0.693, but w0.5/x2/p0.0 scored 0.691
# with a higher Hit@3. Prerequisite expansion added nothing meaningful, so the
# simpler setting without it is frozen.
FROZEN_ROUTING_CONFIG = RoutingConfig(
    concept_weight=0.5, expand_top_concepts=2, prerequisite_factor=0.0
)
# Ablation, declared before the test run: card/note separation and anchor
# pinning only, with no concept votes and no expansion.
SEPARATION_ONLY_CONFIG = RoutingConfig(
    concept_weight=0.0, expand_top_concepts=0, prerequisite_factor=0.0
)


class TitleLinker:
    """Find a catalog problem named in free text by exact multi-word title match."""

    def __init__(self, problems: Iterable[Problem]):
        variants: dict[tuple[str, ...], set[int]] = {}
        for problem in problems:
            for title in {problem.title, _PARENTHETICAL.sub("", problem.title)}:
                tokens = tuple(_WORD.findall(title.casefold()))
                if len(tokens) >= 2:  # single words ("Candy") are too ambiguous
                    variants.setdefault(tokens, set()).add(problem.problem_id)
        self._titles = {
            tokens: next(iter(ids)) for tokens, ids in variants.items() if len(ids) == 1
        }
        self._max_len = max((len(t) for t in self._titles), default=0)

    def link(self, query: str) -> int | None:
        words = _WORD.findall(query.casefold())
        for length in range(min(self._max_len, len(words)), 1, -1):
            for start in range(len(words) - length + 1):
                if (match := self._titles.get(tuple(words[start : start + length]))) is not None:
                    return match
        return None


def concept_votes(
    index: KnowledgeIndex,
    query: str,
    anchor: int | None,
    config: RoutingConfig,
) -> dict[str, float]:
    votes: dict[str, float] = {}
    cards = search_hybrid(
        index, query, config.card_votes, SearchFilter(kinds={"problem_card"})
    )
    for hit in cards:
        for concept in hit.chunk.concepts:
            votes[concept] = votes.get(concept, 0.0) + 1.0 / hit.rank
    if anchor is not None:
        for concept in index.get(f"problem:{anchor}").concepts:
            votes[concept] = votes.get(concept, 0.0) + config.anchor_vote
    if config.prerequisite_factor:
        for concept, vote in list(votes.items()):
            for parent in SERVING_DEPENDENCIES.get(concept, ()):
                votes[parent] = votes.get(parent, 0.0) + config.prerequisite_factor * vote
    top = max(votes.values(), default=0.0)
    return {c: v / top for c, v in votes.items()} if top else {}


def search_routed(
    index: KnowledgeIndex,
    query: str,
    reranker: Reranker,
    linker: TitleLinker,
    max_hint_level: int,
    k: int = 10,
    config: RoutingConfig = FROZEN_ROUTING_CONFIG,
) -> list[SearchHit]:
    anchor = linker.link(query)
    votes = concept_votes(index, query, anchor, config)
    note_filter = SearchFilter(max_hint_level=max_hint_level, kinds={"concept_note"})

    candidates = {
        hit.chunk.chunk_id: hit.chunk
        for hit in search_hybrid(index, query, config.note_depth, note_filter)
    }
    top_concepts = sorted(votes, key=lambda c: (-votes[c], c))[: config.expand_top_concepts]
    allowed = note_filter.mask(index.chunks)
    for chunk, ok in zip(index.chunks, allowed, strict=True):
        if ok and chunk.concepts[0] in top_concepts:
            candidates.setdefault(chunk.chunk_id, chunk)

    chunks = list(candidates.values())
    hits: list[SearchHit] = []
    if anchor is not None:
        card = index.get(f"problem:{anchor}")
        if card.min_hint_level <= max_hint_level:
            hits.append(SearchHit(card, float("inf"), 1))
    if chunks:
        raw = reranker.score(query, [c.text for c in chunks])
        spread = float(raw.max() - raw.min())
        norm = (raw - raw.min()) / spread if spread else np.zeros_like(raw)
        scores = [
            float(n) + config.concept_weight * max(votes.get(c, 0.0) for c in chunk.concepts)
            for n, chunk in zip(norm, chunks, strict=True)
        ]
        order = sorted(range(len(chunks)), key=lambda i: (-scores[i], chunks[i].chunk_id))
        for i in order[: k - len(hits)]:
            hits.append(SearchHit(chunks[i], scores[i], len(hits) + 1))
    return hits
