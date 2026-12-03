"""Score a complete human review against pre-grade frozen familiar-pool rankings."""

import argparse
import json
import platform
from pathlib import Path

from src.evaluation.familiar_review import (
    MANIFEST,
    RANKINGS,
    WORKSHEET,
    load_bundle,
    score_bundle,
    write_json,
)
from src.evaluation.provenance import text_sha256
from src.evaluation.review import GRADE, agreement, load_review
from src.evaluation.review_metrics import BOOTSTRAP_RESAMPLES, BOOTSTRAP_SEED, PRIMARY


def build_report(
    directory: Path,
    worksheet: Path,
    second_rater: Path | None = None,
    *,
    test_only: bool = False,
) -> dict:
    manifest = load_bundle(directory)
    digest = manifest["worksheet_sha256_before_review"]
    rows = load_review(worksheet, digest, require_complete=not test_only)
    ratings = None
    if second_rater is not None:
        if worksheet.samefile(second_rater):
            raise ValueError("Supply two separate rater worksheets.")
        other = load_review(second_rater, digest, require_complete=False)
    rankings = json.loads((directory / RANKINGS).read_text(encoding="utf-8"))
    if test_only:
        rows = [row for row in rows if row["split"] == "test"]
        if any(not row[GRADE] for row in rows):
            raise ValueError(
                "Every test pair needs an explicit 0, 1 or 2; blanks are unjudged."
            )
        rankings["queries"] = [q for q in rankings["queries"] if q["split"] == "test"]
    if second_rater is not None:
        if test_only:
            other = [row for row in other if row["split"] == "test"]
        ratings = agreement(rows, other)
    return {
        "protocol": manifest["protocol"],
        "primary_metric": PRIMARY,
        "evaluation_scope": "test only"
        if test_only
        else "test + development diagnostics",
        "eligible_count": manifest["eligible_count"],
        "catalog_version": manifest["catalog_version"],
        "taxonomy_version": manifest["taxonomy_version"],
        "popularity_baseline": manifest["popularity"],
        "bootstrap": {
            "seed": BOOTSTRAP_SEED,
            "resamples": BOOTSTRAP_RESAMPLES,
            "method": "paired query resampling within each split",
            "confidence": 0.95,
        },
        "provenance": {
            "python_version": platform.python_version(),
            "manifest_sha256": text_sha256(directory / MANIFEST),
            "worksheet_sha256": text_sha256(worksheet),
            "second_worksheet_sha256": text_sha256(second_rater)
            if second_rater
            else None,
        },
        "grader_count": 1 + int(bool(ratings and ratings["overlap"])),
        "graders_used_for_ranking_metrics": 1,
        "inter_rater_agreement": ratings,
        **score_bundle(
            rankings,
            rows,
            top_k=manifest["pooling"]["top_k"],
            split_names=("test",) if test_only else ("development", "test"),
        ),
        "limitations": [
            "Evidence is limited to this owner's familiar DSA candidate pool and the authored held-out test queries.",
            "Ranking metrics use the primary worksheet. A second sheet contributes only to inter-rater agreement.",
            "Recall and MAP refer to judged positives. Unjudged candidates are removed before ranking metrics are computed.",
            "Judged@10 measures the fraction of ten original slots with frozen judgments, so short lists can score below one.",
            "The underlying product scoring function is run without personalization or solved-item exclusion.",
            "The supplied-concept oracle is diagnostic and excluded from product evidence.",
            "Popularity and user outcomes remain unmeasured.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", type=Path, required=True)
    parser.add_argument("--worksheet", type=Path)
    parser.add_argument("--second-rater", type=Path)
    parser.add_argument(
        "--test-only",
        action="store_true",
        help="Score the complete test split while development remains optional",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = build_report(
            args.benchmark,
            args.worksheet or args.benchmark / WORKSHEET,
            args.second_rater,
            test_only=args.test_only,
        )
        output = args.output or args.benchmark / "reviewed_ranking_report_v1.json"
        write_json(output, report)
        print(f"Saved {output}")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
