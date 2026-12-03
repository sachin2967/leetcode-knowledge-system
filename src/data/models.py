"""Typed, dependency-free catalog records."""

from dataclasses import dataclass

CATALOG_VERSION = "mvp-1.0"
CURATED_CATALOG_VERSION = "mvp-1.1"
CATALOG_METADATA_VERSION = "mvp-1.2"
SERVING_CATALOG_VERSION = "mvp-1.3"
LEGACY_PROBLEM_SOURCE = "LeetCode public problem page (manual curation)"
TAXONOMY_VERSION = "mvp-1"
SERVING_TAXONOMY_VERSION = "mvp-2"


@dataclass(frozen=True)
class ConceptMapping:
    problem_id: int
    concept_id: str
    reason: str


@dataclass(frozen=True)
class Problem:
    problem_id: int
    title: str
    difficulty: str
    tags: tuple[str, ...]
    concepts: tuple[str, ...]
    acceptance_rate: float | None
    source: str
    collected_at: str
    notes: str
