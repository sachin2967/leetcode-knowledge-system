"""Build the mapped serving seed from the pinned public topic archive."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from src.data.catalog import load_seed
from src.data.catalog_topics import PUBLIC_PAGE_TAGS, project_topic
from src.data.models import CATALOG_METADATA_VERSION
from src.data.validation import CatalogValidationError, load_taxonomy_ids

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive", type=Path, required=True, help="Pinned local archive JSON"
    )
    parser.add_argument(
        "--output", type=Path, required=True, help="New mapped seed path"
    )
    args = parser.parse_args()
    try:
        sample = ROOT / "data/sample"
        provenance = json.loads(
            (sample / "catalog_topic_sources_mvp-1.3.json").read_text(encoding="utf-8")
        )
        payload = args.archive.read_bytes()
        if hashlib.sha256(payload).hexdigest() != provenance["archive"]["sha256"]:
            raise ValueError("Topic archive checksum differs from the pinned source.")
        archive = json.loads(payload)["data"]["problemsetQuestionList"]["questions"]
        by_slug = {row["titleSlug"]: row for row in archive}
        if len(by_slug) != len(archive):
            raise ValueError("Duplicate question slugs in the topic archive.")
        taxonomy = load_taxonomy_ids(ROOT / "docs/CONCEPT_TAXONOMY.md")
        metadata = load_seed(
            sample / f"problems_metadata_{CATALOG_METADATA_VERSION}.psv", taxonomy
        )
        rows = []
        excluded_database = 0
        page_matches = set()
        for problem in metadata:
            if problem.problem_id in PUBLIC_PAGE_TAGS:
                tags = PUBLIC_PAGE_TAGS[problem.problem_id]
                page_matches.add(problem.problem_id)
            else:
                slug = problem.source.rstrip("/").rsplit("/", 1)[1]
                match = by_slug.get(slug)
                if not match or (
                    int(match["frontendQuestionId"]),
                    match["title"],
                    match["difficulty"],
                ) != (problem.problem_id, problem.title, problem.difficulty):
                    raise CatalogValidationError(
                        f"Archive identity mismatch for problem {problem.problem_id}"
                    )
                tags = tuple(dict.fromkeys(tag["name"] for tag in match["topicTags"]))
            if not tags or any(not tag.strip() or ";" in tag for tag in tags):
                raise CatalogValidationError(
                    f"Invalid archive topics for problem {problem.problem_id}"
                )
            if "Database" in tags:
                excluded_database += 1
                continue
            concept, notes = project_topic(problem.problem_id, tags)
            rows.append(
                (
                    problem.problem_id,
                    problem.title,
                    problem.difficulty,
                    ";".join(tags),
                    concept,
                    notes,
                    problem.source,
                    problem.collected_at,
                )
            )
        if page_matches != set(provenance["public_page_curation"]["problem_ids"]) or (
            len(rows) + excluded_database - len(page_matches)
            != provenance["archive"]["matched_rows"]
            or excluded_database != provenance["archive"]["excluded_database_rows"]
        ):
            raise ValueError("Enrichment row counts differ from the provenance record.")
        with args.output.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="|", lineterminator="\n")
            writer.writerow(
                (
                    "problem_id",
                    "title",
                    "difficulty",
                    "tags",
                    "concepts",
                    "notes",
                    "source",
                    "collected_at",
                )
            )
            writer.writerows(rows)
        print(
            json.dumps(
                {
                    "mapped_rows": len(rows),
                    "excluded_database_rows": excluded_database,
                    "concept_counts": dict(
                        sorted(Counter(row[4] for row in rows).items())
                    ),
                },
                indent=2,
            )
        )
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
