"""Score complete human judgments with the frozen reviewed-ranking protocol."""

import argparse
import hashlib
import json
import platform
from collections import defaultdict
from datetime import date
from pathlib import Path

from src.data.catalog import read_json
from src.data.models import CATALOG_VERSION, TAXONOMY_VERSION, Problem
from src.data.validation import load_taxonomy_ids
from src.evaluation.provenance import text_sha256
from src.evaluation.review import GRADE, agreement, load_manifest, load_review
from src.evaluation.review_metrics import (
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    PRIMARY,
    score_ranking,
    summarize,
)
from src.ranking.query_concepts import rank_from_text, synonym_mapper, taxonomy_mapper
from src.ranking.ranker import rank_problems, tag_overlap_score

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "data/sample"
RANKER_MANIFEST = "review_rankers_v1.json"
ORACLE_FILE = "review_oracle_concepts_v1.json"


def config_sha256(config: dict) -> str:
    encoded = json.dumps(config, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_ranker_manifest(root: Path) -> dict:
    path = root / "data/sample" / RANKER_MANIFEST
    manifest = json.loads(path.read_text(encoding="utf-8"))
    for name, definition in manifest["rankers"].items():
        if (
            config_sha256(definition["configuration"])
            != definition["configuration_sha256"]
        ):
            raise ValueError(f"Frozen {name} configuration checksum changed.")
    for path, checksum in manifest["input_sha256"].items():
        if text_sha256(root / path) != checksum:
            raise ValueError(f"Frozen ranking input checksum changed: {path}")
    return manifest


def load_popularity(
    directory: Path, frozen: dict, catalog_ids: set[int]
) -> tuple[list[int] | None, dict]:
    if frozen["status"] == "unavailable":
        return None, frozen
    path = directory / frozen["file"]
    if text_sha256(path) != frozen["sha256"]:
        raise ValueError("Frozen popularity input checksum changed.")
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    provenance = snapshot["provenance"]
    date.fromisoformat(provenance["snapshot_date"])
    date.fromisoformat(provenance["retrieved_on"])
    if not all(provenance.get(key) for key in ("source", "terms", "date_basis")):
        raise ValueError(
            "Popularity snapshot requires source, terms and date provenance."
        )
    if snapshot["metric"] != "total_submissions":
        raise ValueError("Unsupported popularity metric.")
    counts = {int(key): count for key, count in snapshot["counts"].items()}
    if (
        counts.keys() != catalog_ids
        or len(counts) != len(snapshot["counts"])
        or any(type(count) is not int or count < 0 for count in counts.values())
    ):
        raise ValueError(
            "Popularity snapshot needs a valid count for every catalog ID."
        )
    ranked = sorted(
        catalog_ids, key=lambda problem_id: (-counts[problem_id], problem_id)
    )
    return ranked, {**frozen, "metric": snapshot["metric"], "provenance": provenance}


def evaluate(
    problems: tuple[Problem, ...],
    dataset: dict,
    rows: list[dict[str, str]],
    oracle: dict[str, list[str]],
    taxonomy_path: Path,
    rankers: dict,
    popularity_ids: list[int] | None,
) -> dict:
    tfidf = taxonomy_mapper(taxonomy_path, **rankers["taxonomy_tfidf"]["configuration"])
    synonyms = synonym_mapper(**rankers["curated_synonyms"]["configuration"])
    taxonomy = load_taxonomy_ids(taxonomy_path)
    if any(not concepts or set(concepts) - taxonomy for concepts in oracle.values()):
        raise ValueError("Oracle input must use locked taxonomy concepts.")
    if set(rankers["curated_synonyms"]["configuration"]["phrases"]) - taxonomy:
        raise ValueError("Synonyms must use locked taxonomy concepts.")

    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[row["query_id"]].append(row)
    queries = dataset["queries"]
    if {
        query["id"] for query in queries
    } != grouped.keys() or grouped.keys() != oracle.keys():
        raise ValueError("Query, worksheet and oracle IDs must match.")
    catalog_ids = {p.problem_id for p in problems}
    results = []
    for query in queries:
        query_id, split, text = query["id"], query["split"], query["text"]
        if split not in {"development", "test"}:
            raise ValueError(f"Unknown split: {split}")
        pairs = grouped[query_id]
        if any(row["query"] != text or row["split"] != split for row in pairs):
            raise ValueError(
                "Worksheet query or split differs from frozen query input."
            )
        relevance = {int(row["problem_id"]): int(row[GRADE]) for row in pairs}
        if len(relevance) != len(pairs):
            raise ValueError("Duplicate query and candidate pair.")
        outside_catalog = sorted(relevance.keys() - catalog_ids)
        relevance = {
            key: value for key, value in relevance.items() if key in catalog_ids
        }

        methods = {
            "text_only_product": rank_problems(problems, text, limit=len(problems)),
            "tag_overlap": sorted(
                problems, key=lambda p: (-tag_overlap_score(p, text), p.problem_id)
            ),
            "taxonomy_tfidf": rank_from_text(problems, text, tfidf),
            "curated_synonyms": rank_from_text(problems, text, synonyms),
            "oracle_concepts": rank_problems(
                problems, text, concepts=tuple(oracle[query_id]), limit=len(problems)
            ),
        }
        scores = {
            name: score_ranking([item.problem_id for item in items], relevance)
            for name, items in methods.items()
        }
        if popularity_ids is not None:
            scores["popularity"] = score_ranking(popularity_ids, relevance)
        results.append(
            {
                "query_id": query_id,
                "split": split,
                "judged_candidates_in_catalog": len(relevance),
                "judged_positives_in_catalog": sum(
                    grade > 0 for grade in relevance.values()
                ),
                "judgments_outside_catalog": outside_catalog,
                "methods": scores,
            }
        )
    splits = {}
    for split in ("development", "test"):
        selected = [query for query in results if query["split"] == split]
        if not selected:
            raise ValueError(f"No {split} queries.")
        splits[split] = {
            "purpose": "diagnostics only"
            if split == "development"
            else "held-out evidence",
            **summarize(selected),
        }
    return {"queries": results, "splits": splits}


def build_report(root: Path, worksheet: Path, second_rater: Path | None = None) -> dict:
    directory = root / "data/sample"
    review = load_manifest(directory)
    digest = review["worksheet_sha256_before_review"]
    rows = load_review(worksheet, digest)
    rankers = load_ranker_manifest(root)
    taxonomy_path = root / "docs/CONCEPT_TAXONOMY.md"
    problems = read_json(
        directory / "catalog_mvp-1.0.json", load_taxonomy_ids(taxonomy_path)
    )
    dataset = json.loads(
        (directory / "review_queries_v1.json").read_text(encoding="utf-8")
    )
    oracle = json.loads((directory / ORACLE_FILE).read_text(encoding="utf-8"))
    popularity_ids, popularity = load_popularity(
        directory, rankers["popularity"], {p.problem_id for p in problems}
    )
    rater_agreement = None
    second_hash = None
    if second_rater is not None:
        if worksheet.samefile(second_rater):
            raise ValueError("Supply two separate rater worksheets.")
        second_rows = load_review(second_rater, digest, require_complete=False)
        rater_agreement = agreement(rows, second_rows)
        second_hash = text_sha256(second_rater)
    return {
        "protocol": "human-pooled-review-v1",
        "primary_metric": PRIMARY,
        "bootstrap": {
            "unit": "query",
            "method": "paired percentile intervals within each split",
            "confidence": 0.95,
            "seed": BOOTSTRAP_SEED,
            "resamples": BOOTSTRAP_RESAMPLES,
        },
        "provenance": {
            "python_version": platform.python_version(),
            "queries_version": dataset["version"],
            "query_provenance": dataset["purpose"],
            "catalog_version": CATALOG_VERSION,
            "taxonomy_version": TAXONOMY_VERSION,
            "review_seed": review["seed"],
            "rubric": review["rubric"],
            "review_manifest_sha256": text_sha256(
                directory / "ranking_review_manifest_v1.json"
            ),
            "ranker_manifest_sha256": text_sha256(directory / RANKER_MANIFEST),
            "primary_worksheet_sha256": text_sha256(worksheet),
            "second_worksheet_sha256": second_hash,
            "oracle_input_provenance": oracle["provenance"],
        },
        "grader_count": 1 + int(bool(rater_agreement and rater_agreement["overlap"])),
        "graders_used_for_ranking_metrics": 1,
        "inter_rater_agreement": rater_agreement,
        "popularity_baseline": popularity,
        **evaluate(
            problems,
            dataset,
            rows,
            oracle["concept_ids"],
            taxonomy_path,
            rankers["rankers"],
            popularity_ids,
        ),
        "limitations": [
            "NDCG, recall and MAP are conditional on the judged pool. Unjudged results are removed before scoring; retrieval quality outside the pool is unknown.",
            "Judged@10 is the fraction of ten raw output slots with a frozen grade. Empty slots count as uncovered.",
            "Recall and MAP count grades 1 and 2 as relevant. Queries with no judged positives score zero.",
            "The pool favored the original product and tag-overlap systems. Alternate methods may have different coverage.",
            "Oracle concepts are supplied query inputs for a diagnostic condition and are excluded from product evidence.",
            "Ranking metrics use primary-rater grades only. An optional second worksheet contributes only to agreement on paired grades.",
            "Intervals describe uncertainty across these authored queries. They do not establish effects in user traffic.",
            "Learner history, cold starts, and outcomes after solving are outside this benchmark.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--worksheet", type=Path, default=DIRECTORY / "ranking_review_v1.csv"
    )
    parser.add_argument("--second-rater", type=Path)
    parser.add_argument(
        "--output", type=Path, default=DIRECTORY / "reviewed_ranking_report_v1.json"
    )
    args = parser.parse_args()
    try:
        report = build_report(ROOT, args.worksheet, args.second_rater)
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(report, stream, indent=2)
            stream.write("\n")
        print(f"Saved {args.output}")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
