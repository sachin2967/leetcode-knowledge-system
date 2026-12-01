"""Record one human's blinded review using a local terminal."""

import argparse
import json
import re
from pathlib import Path

from src.evaluation.familiar_review import URLS, WORKSHEET, load_bundle
from src.evaluation.review import (
    GRADE,
    GRADES,
    NOTES,
    agreement,
    load_manifest,
    load_review,
    render_rows,
    save_review,
)

DIRECTORY = Path(__file__).resolve().parents[1] / "data/sample"
DEFAULT_WORKSHEET = DIRECTORY / "ranking_review_v1.csv"


def problem_url(title: str) -> str:
    # LeetCode retains the roman numeral after stripping punctuation from titles.
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return f"https://leetcode.com/problems/{slug}/"


def grade(
    path: Path,
    rows: list[dict[str, str]],
    rubric: str,
    *,
    urls: dict[str, str] | None = None,
    split: str | None = None,
) -> None:
    selected = [row for row in rows if split is None or row["split"] == split]
    print(rubric)
    try:
        for index, row in enumerate(selected):
            if row[GRADE]:
                continue
            print(f"\nPair {index + 1}/{len(selected)}")
            print(row["query"])
            print(f"{row['title']} ({row['difficulty']})")
            print(
                urls[row["problem_id"]]
                if urls is not None
                else problem_url(row["title"])
            )
            while (
                value := input("Grade [0/1/2, or q to pause]: ").strip()
            ) not in GRADES:
                if value.lower() == "q":
                    return
                print("Enter 0, 1, 2 or q.")
            notes = input("Reviewer notes (optional): ")
            row.update({GRADE: value, NOTES: notes})
            save_review(path, rows)
    except (EOFError, KeyboardInterrupt):
        print("\nPaused. Completed entries were saved.")
        return
    print(f"{split.capitalize()} split complete." if split else "Worksheet complete.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worksheet", type=Path)
    parser.add_argument(
        "--benchmark", type=Path, help="Directory of a frozen familiar review bundle"
    )
    parser.add_argument(
        "--split",
        choices=("development", "test"),
        help="Grade just one familiar-review split",
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--init", action="store_true", help="Create a fresh blank copy.")
    modes.add_argument(
        "--agreement-with", type=Path, help="Report agreement instead of grading."
    )
    args = parser.parse_args()
    if args.split and (args.benchmark is None or args.init or args.agreement_with):
        parser.error("--split is only available when grading a familiar review.")
    try:
        template = DEFAULT_WORKSHEET
        urls = None
        if args.benchmark is not None:
            manifest = load_bundle(args.benchmark)
            template = args.benchmark / WORKSHEET
            urls = json.loads((args.benchmark / URLS).read_text(encoding="utf-8"))
        else:
            manifest = load_manifest(DIRECTORY)
        worksheet = args.worksheet or template
        digest = manifest["worksheet_sha256_before_review"]
        if args.init:
            rows = load_review(template, digest, require_complete=False)
            with worksheet.open("xb") as stream:
                stream.write(render_rows(rows, blank=True).encode("utf-8"))
            return
        rows = load_review(worksheet, digest, require_complete=False)
        if args.agreement_with:
            if worksheet.resolve().samefile(args.agreement_with):
                raise ValueError("Supply two separate rater worksheets.")
            other = load_review(args.agreement_with, digest, require_complete=False)
            print(json.dumps(agreement(rows, other), indent=2))
        else:
            grade(worksheet, rows, manifest["rubric"], urls=urls, split=args.split)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
