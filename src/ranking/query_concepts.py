"""Text-only taxonomy rankers with inspectable TF-IDF and phrase rules."""

import re
from collections import Counter
from collections.abc import Callable
from math import fsum, log, sqrt
from pathlib import Path

from src.data.models import Problem
from src.ranking.ranker import Recommendation, rank_problems

_WORD = re.compile(r"[a-z0-9]+")


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _unit_vector(words: list[str], idf: dict[str, float]) -> dict[str, float]:
    values = {
        word: count * idf[word] for word, count in Counter(words).items() if word in idf
    }
    norm = sqrt(fsum(value * value for value in values.values()))
    return {word: weight / norm for word, weight in values.items()}


def taxonomy_mapper(taxonomy: Path, top_k: int, stop_words: list[str]) -> Callable:
    """Fit on taxonomy labels and definitions only, one document per concept."""
    stop = set(stop_words)
    docs = {}
    for line in taxonomy.read_text(encoding="utf-8").splitlines():
        if line.startswith("| `"):
            _, concept_id, label, definition, _ = line.split("|")
            docs[concept_id.strip().strip("`")] = [
                word for word in _words(f"{label} {definition}") if word not in stop
            ]
    if not docs:
        raise ValueError("Taxonomy has no concept definitions.")
    frequencies = Counter(word for terms in docs.values() for word in set(terms))
    idf = {
        word: 1 + log((1 + len(docs)) / (1 + frequency))
        for word, frequency in frequencies.items()
    }
    vectors = {concept: _unit_vector(terms, idf) for concept, terms in docs.items()}

    def infer(query: str) -> tuple[str, ...]:
        vector = _unit_vector(_words(query), idf)
        scores = {
            concept: fsum(
                weight * vector.get(word, 0) for word, weight in terms.items()
            )
            for concept, terms in vectors.items()
        }
        ranked = sorted(
            (concept for concept, score in scores.items() if score > 0),
            key=lambda concept: (-scores[concept], concept),
        )
        return tuple(ranked[:top_k])

    return infer


def synonym_mapper(phrases: dict[str, list[str]]) -> Callable:
    """Match whole phrases and return their stable taxonomy IDs."""
    patterns = {
        concept: tuple(f" {' '.join(_words(phrase))} " for phrase in aliases)
        for concept, aliases in sorted(phrases.items())
    }

    def infer(query: str) -> tuple[str, ...]:
        text = f" {' '.join(_words(query))} "
        return tuple(
            concept
            for concept, aliases in patterns.items()
            if any(alias in text for alias in aliases)
        )

    return infer


def rank_from_text(
    problems: tuple[Problem, ...],
    query: str,
    infer: Callable[[str], tuple[str, ...]],
) -> tuple[Recommendation, ...]:
    """Reuse the product scoring and tie-breaking with inferred concepts."""
    return rank_problems(problems, query, concepts=infer(query), limit=len(problems))
