"""Integrity checks and local persistence for the frozen blinded review."""

import csv
import hashlib
import io
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from src.evaluation.provenance import text_sha256

FIELDS = (
    "query_id",
    "split",
    "query",
    "problem_id",
    "title",
    "difficulty",
    "grade_0_1_2",
    "reviewer_notes",
)
GRADE = "grade_0_1_2"
NOTES = "reviewer_notes"
GRADES = {"0", "1", "2"}


def load_manifest(directory: Path) -> dict:
    manifest = json.loads(
        (directory / "ranking_review_manifest_v1.json").read_text(encoding="utf-8")
    )
    for filename, key in (
        ("review_queries_v1.json", "queries_sha256"),
        ("catalog_mvp-1.0.json", "catalog_sha256"),
    ):
        if text_sha256(directory / filename) != manifest[key]:
            raise ValueError(f"Frozen review input checksum changed: {filename}")
    return manifest


def render_rows(rows: list[dict[str, str]], *, blank: bool = False) -> str:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDS)
    writer.writeheader()
    for row in rows:
        writer.writerow({**row, GRADE: "", NOTES: ""} if blank else row)
    return stream.getvalue()


def load_review(
    path: Path, expected_blank_sha256: str, *, require_complete: bool = True
) -> list[dict[str, str]]:
    """Reconstruct the original blank worksheet to verify all frozen fields and order."""
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("Review schema or rows are missing.")
        rows = list(reader)
    if not rows:
        raise ValueError("Review schema or rows are missing.")
    if any(None in row or None in row.values() for row in rows):
        raise ValueError("Malformed review row.")
    digest = hashlib.sha256(render_rows(rows, blank=True).encode("utf-8")).hexdigest()
    if digest != expected_blank_sha256:
        raise ValueError("Frozen pairs changed; edit only grades and reviewer notes.")
    allowed = GRADES if require_complete else GRADES | {""}
    if any(row[GRADE] not in allowed for row in rows):
        raise ValueError(
            "Every frozen pair needs an explicit 0, 1 or 2; blanks are unjudged."
        )
    return rows


def save_review(path: Path, rows: list[dict[str, str]]) -> None:
    """Replace the worksheet atomically after the complete CSV has been written."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(render_rows(rows).encode("utf-8"))
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def agreement(
    first: list[dict[str, str]], second: list[dict[str, str]]
) -> dict[str, int | float | str | None]:
    """Quadratic-weighted Cohen's kappa for matching frozen rows graded by both raters."""
    pairs = [
        (int(a[GRADE]), int(b[GRADE]))
        for a, b in zip(first, second, strict=True)
        if a[GRADE] and b[GRADE]
    ]
    n = len(pairs)
    result = {"weights": "quadratic", "overlap": n, "kappa": None}
    if not n:
        return result
    left, right = zip(*pairs)
    observed = sum((a - b) ** 2 for a, b in pairs) * n
    expected = sum(
        (a - b) ** 2 * left.count(a) * right.count(b)
        for a in range(3)
        for b in range(3)
    )
    if expected:
        result["kappa"] = 1 - observed / expected
    return result
