"""Validation at the seed and catalog boundaries."""

import re
from collections.abc import Iterable
from datetime import date
from pathlib import Path

from .models import (
    LEGACY_PROBLEM_SOURCE,
    SERVING_TAXONOMY_VERSION,
    TAXONOMY_VERSION,
    Problem,
)

_LEETCODE_PROBLEM_URL = re.compile(
    r"https://leetcode\.com/problems/([a-z0-9]+(?:-[a-z0-9]+)*)/"
)


def problem_slug(problem: Problem) -> str:
    """Use the recorded platform slug when it differs from a normalized title."""
    match = _LEETCODE_PROBLEM_URL.fullmatch(problem.source)
    if match:
        return match[1]
    return re.sub(r"[^a-z0-9]+", "-", problem.title.lower()).strip("-")


class CatalogValidationError(ValueError):
    """Catalog data violates the frozen MVP schema or taxonomy."""


def load_taxonomy_ids(path: Path, *, version: str = TAXONOMY_VERSION) -> frozenset[str]:
    text = path.read_text(encoding="utf-8")
    expected = {TAXONOMY_VERSION: 28, SERVING_TAXONOMY_VERSION: 31}.get(version)
    if expected is None or f"**Version:** `{version}`" not in text:
        raise CatalogValidationError("Taxonomy version mismatch")
    ids = re.findall(r"^\| `([a-z][a-z0-9_]*)` \|", text, re.MULTILINE)
    if len(ids) != expected or len(set(ids)) != len(ids):
        raise CatalogValidationError(f"Expected {expected} unique taxonomy IDs")
    return frozenset(ids)


def load_serving_taxonomy(root: Path) -> frozenset[str]:
    return load_taxonomy_ids(
        root / "docs/CONCEPT_TAXONOMY_V2.md", version=SERVING_TAXONOMY_VERSION
    )


def validate_problem(problem: Problem, taxonomy_ids: frozenset[str]) -> None:
    if (
        isinstance(problem.problem_id, bool)
        or not isinstance(problem.problem_id, int)
        or problem.problem_id <= 0
    ):
        raise CatalogValidationError("problem_id must be a positive LeetCode number")
    if any(
        not isinstance(value, str) or not value.strip()
        for value in (problem.title, problem.source, problem.notes)
    ):
        raise CatalogValidationError(
            f"Problem {problem.problem_id}: title, source, and notes are required"
        )
    if problem.difficulty not in {"Easy", "Medium", "Hard"}:
        raise CatalogValidationError(
            f"Problem {problem.problem_id}: invalid difficulty"
        )
    if not isinstance(problem.tags, tuple) or any(
        not isinstance(tag, str) or not tag.strip() for tag in problem.tags
    ):
        raise CatalogValidationError(f"Problem {problem.problem_id}: invalid tags")
    if (
        not isinstance(problem.concepts, tuple)
        or any(not isinstance(concept, str) for concept in problem.concepts)
        or len(set(problem.concepts)) != len(problem.concepts)
    ):
        raise CatalogValidationError(
            f"Problem {problem.problem_id}: concepts must be nonblank and unique"
        )
    unknown = set(problem.concepts) - taxonomy_ids
    if unknown:
        raise CatalogValidationError(
            f"Problem {problem.problem_id}: unknown concepts {sorted(unknown)}"
        )
    if problem.acceptance_rate is not None and (
        isinstance(problem.acceptance_rate, bool)
        or not isinstance(problem.acceptance_rate, (int, float))
        or not 0 <= problem.acceptance_rate <= 100
    ):
        raise CatalogValidationError(
            f"Problem {problem.problem_id}: invalid acceptance_rate"
        )
    try:
        if not isinstance(problem.collected_at, str):
            raise TypeError("Expected ISO date string")
        date.fromisoformat(problem.collected_at)
    except (TypeError, ValueError) as exc:
        raise CatalogValidationError(
            f"Problem {problem.problem_id}: invalid collected_at"
        ) from exc
    has_public_url = bool(_LEETCODE_PROBLEM_URL.fullmatch(problem.source))
    if problem.source != LEGACY_PROBLEM_SOURCE and not has_public_url:
        raise CatalogValidationError(f"Problem {problem.problem_id}: unexpected source")
    if problem.concepts and not problem.tags:
        raise CatalogValidationError(
            f"Problem {problem.problem_id}: mapped problems need tags"
        )
    if not problem.concepts and (problem.tags or not has_public_url):
        raise CatalogValidationError(
            f"Problem {problem.problem_id}: metadata-only problems require a public URL and empty tags"
        )


def validate_catalog(
    problems: Iterable[Problem], taxonomy_ids: frozenset[str]
) -> tuple[Problem, ...]:
    result = tuple(problems)
    seen: set[int] = set()
    slugs: set[str] = set()
    for problem in result:
        validate_problem(problem, taxonomy_ids)
        if problem.problem_id in seen:
            raise CatalogValidationError(f"Duplicate problem_id: {problem.problem_id}")
        slug = problem_slug(problem)
        if not slug or slug in slugs:
            raise CatalogValidationError(
                f"Missing or duplicate problem slug for ID {problem.problem_id}"
            )
        seen.add(problem.problem_id)
        slugs.add(slug)
    if not result:
        raise CatalogValidationError("Catalog is empty")
    return tuple(sorted(result, key=lambda problem: problem.problem_id))
