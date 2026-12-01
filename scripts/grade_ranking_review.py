"""Record one human's blinded review using a local terminal."""

import argparse
import json
import re
from pathlib import Path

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


def grade(path: Path, rows: list[dict[str, str]], rubric: str) -> None:
    print(rubric)
    try:
        for index, row in enumerate(rows):
            if row[GRADE]:
                continue
            print(f"\nPair {index + 1}/{len(rows)}")
            print(row["query"])
            print(f"{row['title']} ({row['difficulty']})")
            print(problem_url(row["title"]))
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
    print("Worksheet complete.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worksheet", type=Path, default=DEFAULT_WORKSHEET)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--init", action="store_true", help="Create a fresh blank copy.")
    modes.add_argument(
        "--agreement-with", type=Path, help="Report agreement instead of grading."
    )
    args = parser.parse_args()
    try:
        manifest = load_manifest(DIRECTORY)
        digest = manifest["worksheet_sha256_before_review"]
        if args.init:
            rows = load_review(DEFAULT_WORKSHEET, digest, require_complete=False)
            with args.worksheet.open("xb") as stream:
                stream.write(render_rows(rows, blank=True).encode("utf-8"))
            return
        rows = load_review(args.worksheet, digest, require_complete=False)
        if args.agreement_with:
            if args.worksheet.resolve().samefile(args.agreement_with):
                raise ValueError("Supply two separate rater worksheets.")
            other = load_review(args.agreement_with, digest, require_complete=False)
            print(json.dumps(agreement(rows, other), indent=2))
        else:
            grade(args.worksheet, rows, manifest["rubric"])
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
