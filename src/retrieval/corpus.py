"""Knowledge corpus: concept notes and catalog problem cards as retrievable chunks.

Sources are deliberately limited to material this project may redistribute:
original concept notes under ``data/knowledge/concept_notes/`` and catalog
metadata (title, topics, concept mapping, curated note). Problem statements are
never stored. Personal accepted code is excluded; it stays in its own
owner-keyed index.

Every chunk carries ``min_hint_level``: the lowest Socratic hint level allowed to
see it. Retrieval for a level-1 hint must not surface an invariant or pitfall
chunk that would reveal more than the learner asked for.
"""

import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from src.data.catalog_topics import MAPPING_NOTE_PREFIX
from src.data.models import Problem
from src.knowledge_profile.prerequisite_graph import SERVING_DEPENDENCIES

CORPUS_VERSION = "knowledge-corpus-1"
CONCEPT_NOTES_VERSION = "concept-notes-v1"

# Section name -> lowest hint level that may see it (levels follow the mentor:
# 1 intuition, 2 data structure choice, 3 pseudocode invariant, 4 edge cases).
SECTION_LEVELS: dict[str, int] = {
    "Recognition": 1,
    "Core idea": 1,
    "Data structure": 2,
    "Complexity": 2,
    "Variants": 2,
    "Invariant": 3,
    "Pitfalls": 4,
}

_CONCEPT_HEADING = re.compile(r"^# ([a-z0-9_]+)\s*$")
_SECTION_HEADING = re.compile(r"^## (.+?)\s*$")
# Notes are prose. These catch pasted code (fences, definitions, C-style loops,
# subscript assignment) without flagging English words such as "return".
_CODE_MARKERS = re.compile(r"```|\bdef \w+\(|\bfor\s*\(.*;|\w+\[\w+\]\s*=")


class CorpusError(ValueError):
    """Knowledge sources are missing, malformed, or inconsistent with the taxonomy."""


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    kind: str  # "concept_note" or "problem_card"
    text: str  # contextualised text that is indexed and shown to the generator
    concepts: tuple[str, ...]
    section: str
    min_hint_level: int
    source: str
    problem_id: int | None = None

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, row: dict) -> "Chunk":
        return cls(**{**row, "concepts": tuple(row["concepts"])})


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.casefold()).strip("_")


def _concept_title(concept_id: str) -> str:
    return concept_id.replace("_", " ")


def parse_concept_notes(
    text: str, source: str, taxonomy_ids: frozenset[str]
) -> list[Chunk]:
    """Split one notes file into one chunk per (concept, section)."""
    chunks: list[Chunk] = []
    concept: str | None = None
    section: str | None = None
    body: list[str] = []

    def flush() -> None:
        if concept is None or section is None:
            return
        content = " ".join(line.strip() for line in body if line.strip())
        if not content:
            raise CorpusError(f"{source}: empty section {concept}/{section}")
        if _CODE_MARKERS.search(content):
            raise CorpusError(f"{source}: code-like text in {concept}/{section}")
        prerequisites = SERVING_DEPENDENCIES.get(concept, ())
        header = f"Concept: {_concept_title(concept)}. Section: {section}."
        if prerequisites:
            header += " Builds on: " + ", ".join(map(_concept_title, prerequisites)) + "."
        chunks.append(
            Chunk(
                chunk_id=f"concept:{concept}:{_slug(section)}",
                kind="concept_note",
                text=f"{header}\n{content}",
                concepts=(concept,),
                section=section,
                min_hint_level=SECTION_LEVELS[section],
                source=f"{CONCEPT_NOTES_VERSION}/{source}",
            )
        )

    for line in text.splitlines():
        if heading := _CONCEPT_HEADING.match(line):
            flush()
            concept, section, body = heading.group(1), None, []
            if concept not in taxonomy_ids:
                raise CorpusError(f"{source}: unknown concept ID {concept!r}")
            continue
        if heading := _SECTION_HEADING.match(line):
            flush()
            section, body = heading.group(1), []
            if concept is None:
                raise CorpusError(f"{source}: section {section!r} before any concept")
            if section not in SECTION_LEVELS:
                raise CorpusError(f"{source}: unknown section {section!r}")
            continue
        if line.startswith("# "):
            # File title: anything before the first concept heading is preamble.
            if concept is not None:
                raise CorpusError(f"{source}: unexpected heading {line!r}")
            continue
        if section is not None:
            body.append(line)
    flush()
    return chunks


def load_concept_notes(directory: Path, taxonomy_ids: frozenset[str]) -> list[Chunk]:
    """Load every notes file and require full, non-duplicated taxonomy coverage."""
    files = sorted(directory.glob("*.md"))
    if not files:
        raise CorpusError(f"No concept notes found in {directory}")
    chunks = [
        chunk
        for path in files
        for chunk in parse_concept_notes(
            path.read_text(encoding="utf-8"), path.name, taxonomy_ids
        )
    ]
    ids = [chunk.chunk_id for chunk in chunks]
    if len(ids) != len(set(ids)):
        raise CorpusError("Duplicate concept/section pairs across notes files")
    covered = {chunk.concepts[0] for chunk in chunks}
    if missing := sorted(taxonomy_ids - covered):
        raise CorpusError(f"Concept notes missing for: {', '.join(missing)}")
    for concept in covered:
        sections = {c.section for c in chunks if c.concepts[0] == concept}
        if missing_sections := sorted(set(SECTION_LEVELS) - sections):
            raise CorpusError(
                f"Concept {concept} lacks sections: {', '.join(missing_sections)}"
            )
    return chunks


def problem_card(problem: Problem) -> Chunk | None:
    """One metadata-only card per mapped problem; unmapped problems are skipped."""
    if not problem.concepts:
        return None
    curated = not problem.notes.startswith(MAPPING_NOTE_PREFIX)
    note = (
        problem.notes
        if curated
        else problem.notes.removeprefix(MAPPING_NOTE_PREFIX).strip()
    )
    text = (
        f"Problem {problem.problem_id}: {problem.title} ({problem.difficulty}).\n"
        f"Topics: {', '.join(problem.tags) or 'none listed'}. "
        f"Concepts: {', '.join(map(_concept_title, problem.concepts))}.\n"
        f"{'Key insight' if curated else 'Mapping rationale'}: {note}"
    )
    return Chunk(
        chunk_id=f"problem:{problem.problem_id}",
        kind="problem_card",
        text=text,
        concepts=tuple(problem.concepts),
        section="Key insight" if curated else "Mapping rationale",
        # A curated insight names the approach, so it is withheld from level 1.
        min_hint_level=2 if curated else 1,
        source=problem.source,
        problem_id=problem.problem_id,
    )


def build_corpus(
    notes_directory: Path,
    problems: Iterable[Problem],
    taxonomy_ids: frozenset[str],
) -> list[Chunk]:
    chunks = load_concept_notes(notes_directory, taxonomy_ids)
    chunks.extend(card for p in problems if (card := problem_card(p)) is not None)
    return chunks


def corpus_checksum(chunks: Iterable[Chunk]) -> str:
    """Stable fingerprint used to detect a stale persisted index."""
    digest = hashlib.sha256()
    for chunk in sorted(chunks, key=lambda c: c.chunk_id):
        digest.update(json.dumps(chunk.to_json(), sort_keys=True).encode("utf-8"))
    return digest.hexdigest()
