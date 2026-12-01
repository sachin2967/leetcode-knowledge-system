"""Read and write deterministic JSON and SQLite catalog snapshots."""

import csv
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from .models import (
    CATALOG_VERSION,
    LEGACY_PROBLEM_SOURCE,
    TAXONOMY_VERSION,
    ConceptMapping,
    Problem,
)
from .validation import CatalogValidationError, validate_catalog

FIELDS = frozenset(Problem.__dataclass_fields__)
METADATA_FIELDS = ("problem_id", "title", "difficulty", "source", "collected_at")
UNMAPPED_NOTES = "Concept mapping pending."


def _problem_from_dict(data: dict) -> Problem:
    if not isinstance(data, dict):
        raise CatalogValidationError("Problem must be an object")
    missing = FIELDS - data.keys()
    extra = data.keys() - FIELDS
    if missing or extra:
        raise CatalogValidationError(
            f"Problem fields mismatch: missing={sorted(missing)}, extra={sorted(extra)}"
        )
    if not isinstance(data["tags"], list) or not isinstance(data["concepts"], list):
        raise CatalogValidationError("Tags and concepts must be lists")
    return Problem(
        **{**data, "tags": tuple(data["tags"]), "concepts": tuple(data["concepts"])}
    )


def load_seed(path: Path, taxonomy_ids: frozenset[str]) -> tuple[Problem, ...]:
    """Read a curated or metadata-only pipe-delimited seed offline."""
    problems = []
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="|")
        required = {"problem_id", "title", "difficulty", "tags", "concepts", "notes"}
        fields = set(reader.fieldnames or ())
        metadata_only = fields == set(METADATA_FIELDS)
        if len(fields) != len(reader.fieldnames or ()) or (
            not metadata_only
            and fields not in (required, required | {"source", "collected_at"})
        ):
            raise CatalogValidationError("Seed columns mismatch")
        for line, row in enumerate(reader, start=2):
            if None in row or None in row.values():
                raise CatalogValidationError(f"Invalid seed row {line}")
            try:
                problems.append(
                    Problem(
                        problem_id=int(row["problem_id"]),
                        title=row["title"],
                        difficulty=row["difficulty"],
                        tags=() if metadata_only else tuple(row["tags"].split(";")),
                        concepts=()
                        if metadata_only
                        else tuple(row["concepts"].split(";")),
                        acceptance_rate=None,
                        source=row.get("source", LEGACY_PROBLEM_SOURCE),
                        collected_at=row.get("collected_at", "2026-10-14"),
                        notes=UNMAPPED_NOTES if metadata_only else row["notes"],
                    )
                )
            except (TypeError, ValueError, AttributeError) as exc:
                raise CatalogValidationError(f"Invalid seed row {line}") from exc
    return validate_catalog(problems, taxonomy_ids)


def mappings_for(problem: Problem) -> tuple[ConceptMapping, ...]:
    return tuple(
        ConceptMapping(problem.problem_id, concept, problem.notes)
        for concept in problem.concepts
    )


def write_json(
    path: Path,
    problems: tuple[Problem, ...],
    taxonomy_ids: frozenset[str],
    *,
    version: str = CATALOG_VERSION,
    taxonomy_version: str = TAXONOMY_VERSION,
) -> None:
    problems = validate_catalog(problems, taxonomy_ids)
    payload = {
        "catalog_version": version,
        "taxonomy_version": taxonomy_version,
        "problems": [asdict(problem) for problem in problems],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def read_json(
    path: Path,
    taxonomy_ids: frozenset[str],
    *,
    version: str = CATALOG_VERSION,
    taxonomy_version: str = TAXONOMY_VERSION,
) -> tuple[Problem, ...]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if set(payload) != {"catalog_version", "taxonomy_version", "problems"} or (
        payload["catalog_version"] != version
        or payload["taxonomy_version"] != taxonomy_version
    ):
        raise CatalogValidationError("Catalog or taxonomy version mismatch")
    return validate_catalog(
        (_problem_from_dict(row) for row in payload["problems"]), taxonomy_ids
    )


def write_sqlite(
    path: Path,
    problems: tuple[Problem, ...],
    taxonomy_ids: frozenset[str],
    *,
    version: str = CATALOG_VERSION,
    taxonomy_version: str = TAXONOMY_VERSION,
) -> None:
    problems = validate_catalog(problems, taxonomy_ids)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Build a fresh snapshot so repeated runs have identical bytes. Replace only
    # after a successful commit; this path must never hold user imports.
    with tempfile.NamedTemporaryFile(
        dir=path.parent, suffix=".sqlite3", delete=False
    ) as handle:
        temporary_path = Path(handle.name)
    try:
        with closing(sqlite3.connect(temporary_path)) as db, db:
            db.executescript("""
                    CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                    CREATE TABLE problems (
                        problem_id INTEGER PRIMARY KEY, title TEXT NOT NULL, difficulty TEXT NOT NULL,
                        tags TEXT NOT NULL, acceptance_rate REAL, source TEXT NOT NULL,
                        collected_at TEXT NOT NULL, notes TEXT NOT NULL
                    );
                    CREATE TABLE concept_mappings (
                        problem_id INTEGER NOT NULL REFERENCES problems(problem_id),
                        concept_id TEXT NOT NULL, reason TEXT NOT NULL,
                        PRIMARY KEY (problem_id, concept_id)
                    );
            """)
            db.executemany(
                "INSERT INTO metadata VALUES (?, ?)",
                [
                    ("catalog_version", version),
                    ("taxonomy_version", taxonomy_version),
                ],
            )
            db.executemany(
                "INSERT INTO problems VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        p.problem_id,
                        p.title,
                        p.difficulty,
                        json.dumps(p.tags),
                        p.acceptance_rate,
                        p.source,
                        p.collected_at,
                        p.notes,
                    )
                    for p in problems
                ],
            )
            db.executemany(
                "INSERT INTO concept_mappings VALUES (?, ?, ?)",
                [
                    (m.problem_id, m.concept_id, m.reason)
                    for p in problems
                    for m in mappings_for(p)
                ],
            )
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def read_sqlite(
    path: Path,
    taxonomy_ids: frozenset[str],
    *,
    version: str = CATALOG_VERSION,
    taxonomy_version: str = TAXONOMY_VERSION,
) -> tuple[Problem, ...]:
    with closing(sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)) as db:
        metadata = dict(db.execute("SELECT key, value FROM metadata"))
        if metadata != {
            "catalog_version": version,
            "taxonomy_version": taxonomy_version,
        }:
            raise CatalogValidationError("Catalog or taxonomy version mismatch")
        rows = db.execute(
            "SELECT problem_id, title, difficulty, tags, acceptance_rate, source, collected_at, notes FROM problems ORDER BY problem_id"
        ).fetchall()
        mapping_rows = db.execute(
            "SELECT problem_id, concept_id, reason FROM concept_mappings ORDER BY rowid"
        ).fetchall()
    concepts: dict[int, list[str]] = {}
    for problem_id, concept_id, reason in mapping_rows:
        if not reason.strip():
            raise CatalogValidationError(
                f"Problem {problem_id}: missing mapping reason"
            )
        concepts.setdefault(problem_id, []).append(concept_id)
    return validate_catalog(
        (
            Problem(
                id_,
                title,
                difficulty,
                tuple(json.loads(tags)),
                tuple(concepts.get(id_, [])),
                rate,
                source,
                date_,
                notes,
            )
            for id_, title, difficulty, tags, rate, source, date_, notes in rows
        ),
        taxonomy_ids,
    )
