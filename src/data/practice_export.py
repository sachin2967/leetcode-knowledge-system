"""Extract public catalog fields from a local practice-history export."""

import csv
from pathlib import Path

from .catalog import METADATA_FIELDS, UNMAPPED_NOTES
from .models import Problem
from .validation import (
    CatalogValidationError,
    problem_slug,
    validate_catalog,
    validate_problem,
)

_REQUIRED = {"Problem No", "Problem Name", "Difficulty", "LeetCode URL", "Status"}


def read_practice_export(
    source: Path,
    existing: tuple[Problem, ...],
    taxonomy_ids: frozenset[str],
    collected_at: str,
) -> tuple[tuple[Problem, ...], dict[str, int]]:
    """Select distinct accepted problems and preserve existing curated records."""
    accepted: dict[int, Problem] = {}
    rows = accepted_rows = 0
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or not _REQUIRED <= set(fields):
            raise CatalogValidationError(
                "Practice export columns are missing or duplicated"
            )
        for line, row in enumerate(reader, start=2):
            rows += 1
            if None in row or None in row.values():
                raise CatalogValidationError(f"Malformed practice export row {line}")
            if row["Status"].strip().casefold() != "accepted":
                continue
            accepted_rows += 1
            identifier = row["Problem No"].strip()
            if not identifier.isascii() or not identifier.isdecimal():
                raise CatalogValidationError(f"Invalid problem number on row {line}")
            problem = Problem(
                problem_id=int(identifier),
                title=row["Problem Name"].strip(),
                difficulty=row["Difficulty"].strip(),
                tags=(),
                concepts=(),
                acceptance_rate=None,
                source=row["LeetCode URL"].strip(),
                collected_at=collected_at,
                notes=UNMAPPED_NOTES,
            )
            validate_problem(problem, taxonomy_ids)
            previous = accepted.setdefault(problem.problem_id, problem)
            if previous != problem:
                raise CatalogValidationError(
                    f"Conflicting accepted rows for ID {problem.problem_id}"
                )

    if not accepted:
        raise CatalogValidationError("Practice export has no accepted rows")
    curated = {problem.problem_id: problem for problem in existing}
    shared = curated.keys() & accepted.keys()
    for identifier in sorted(shared):
        left, right = curated[identifier], accepted[identifier]
        if (left.title, left.difficulty, problem_slug(left)) != (
            right.title,
            right.difficulty,
            problem_slug(right),
        ):
            raise CatalogValidationError(
                f"Practice export conflicts with curated ID {identifier}"
            )
    expanded = validate_catalog(
        (
            *existing,
            *(problem for key, problem in accepted.items() if key not in curated),
        ),
        taxonomy_ids,
    )
    added = tuple(problem for problem in expanded if problem.problem_id not in curated)
    return added, {
        "input_rows": rows,
        "excluded_non_accepted_rows": rows - accepted_rows,
        "duplicate_accepted_rows": accepted_rows - len(accepted),
        "distinct_accepted_ids": len(accepted),
        "existing_catalog_matches": len(shared),
        "metadata_only_additions": len(added),
        "serving_catalog_size": len(expanded),
    }


def write_metadata_seed(path: Path, additions: tuple[Problem, ...]) -> None:
    """Write only the five public metadata fields to a fresh seed file."""
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="|", lineterminator="\n")
        writer.writerow(METADATA_FIELDS)
        writer.writerows(
            (p.problem_id, p.title, p.difficulty, p.source, p.collected_at)
            for p in additions
        )
