"""Freeze a private blinded ranking bundle and a stratified concept audit."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.evaluate_reviewed_ranking import load_ranker_manifest
from src.data.catalog import load_seed, read_json
from src.data.models import SERVING_CATALOG_VERSION, SERVING_TAXONOMY_VERSION, Problem
from src.data.practice_export import read_practice_export
from src.data.validation import load_serving_taxonomy, problem_slug
from src.evaluation.familiar_review import (
    AUDIT,
    MANIFEST,
    PROTOCOL,
    RANKINGS,
    URLS,
    WORKSHEET,
    mapping_sample,
    pool_rows,
    worksheet_sha256,
    write_json,
)
from src.evaluation.provenance import text_sha256
from src.evaluation.review import load_manifest, render_rows
from src.ranking.query_concepts import rank_from_text, synonym_mapper, taxonomy_mapper
from src.ranking.ranker import rank_problems, tag_overlap_score

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data/sample"
RAW = ROOT / "data/raw"
PROTOCOL_FILE = SAMPLE / "familiar_review_protocol_v1.json"


def read_object(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def frozen_queries(
    problems: tuple[Problem, ...], protocol: dict, taxonomy: Path
) -> list[dict]:
    source = read_object(SAMPLE / protocol["query_source"])
    selected = set(protocol["query_ids"])
    queries = [q for q in source["queries"] if q["id"] in selected]
    if len(queries) != len(selected):
        raise ValueError("Familiar review references unknown frozen queries.")
    rankers = load_ranker_manifest(ROOT)["rankers"]
    concepts = read_object(SAMPLE / "review_oracle_concepts_v1.json")["concept_ids"]
    tfidf = taxonomy_mapper(taxonomy, **rankers["taxonomy_tfidf"]["configuration"])
    synonyms = synonym_mapper(**rankers["curated_synonyms"]["configuration"])
    result = []
    for query in queries:
        text, limit = query["text"], len(problems)
        methods = {
            "text_only_product": rank_problems(problems, text, limit=limit),
            "tag_overlap": sorted(
                problems, key=lambda p: (-tag_overlap_score(p, text), p.problem_id)
            ),
            "taxonomy_tfidf": rank_from_text(problems, text, tfidf),
            "curated_synonyms": rank_from_text(problems, text, synonyms),
            "oracle_concepts": rank_problems(
                problems, text, limit=limit, concepts=tuple(concepts[query["id"]])
            ),
        }
        result.append(
            {
                **query,
                "methods": {
                    name: [item.problem_id for item in items]
                    for name, items in methods.items()
                },
            }
        )
    return result


def write_audit(path: Path, sampled: list[Problem]) -> None:
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            (
                "problem_id",
                "title",
                "difficulty",
                "problem_url",
                "tags",
                "mapped_concepts",
                "mapping_rationale",
                "mapping_verdict",
                "audit_notes",
            )
        )
        writer.writerows(
            (
                p.problem_id,
                p.title,
                p.difficulty,
                p.source,
                ";".join(p.tags),
                ";".join(p.concepts),
                p.notes,
                "",
                "",
            )
            for p in sampled
        )


def prepare(source: Path, directory: Path) -> dict:
    protocol = read_object(PROTOCOL_FILE)
    if protocol["protocol"] != PROTOCOL or (
        protocol["catalog_version"],
        protocol["taxonomy_version"],
        protocol["pooling"]["top_k"],
    ) != (SERVING_CATALOG_VERSION, SERVING_TAXONOMY_VERSION, 10):
        raise ValueError(
            "Protocol must use its pinned serving catalog, taxonomy and top 10."
        )
    taxonomy_path = ROOT / "docs/CONCEPT_TAXONOMY_V2.md"
    taxonomy = load_serving_taxonomy(ROOT)
    catalog_path = SAMPLE / f"catalog_{SERVING_CATALOG_VERSION}.json"
    catalog = read_json(
        catalog_path,
        taxonomy,
        version=SERVING_CATALOG_VERSION,
        taxonomy_version=SERVING_TAXONOMY_VERSION,
    )
    accepted, _ = read_practice_export(source, (), taxonomy, protocol["frozen_on"])
    catalog_by_id = {p.problem_id: p for p in catalog}
    eligible = {}
    accepted_by_id = {p.problem_id: p for p in accepted}
    for identifier in sorted(catalog_by_id.keys() & accepted_by_id.keys()):
        stored, observed = catalog_by_id[identifier], accepted_by_id[identifier]
        if (stored.title, stored.difficulty, problem_slug(stored)) != (
            observed.title,
            observed.difficulty,
            problem_slug(observed),
        ):
            raise ValueError(f"Accepted export conflicts with catalog ID {identifier}.")
        eligible[identifier] = stored
    problems = tuple(eligible.values())
    if len(problems) < protocol["pooling"]["top_k"]:
        raise ValueError("Too few familiar problems to run the frozen comparison.")
    topics = load_seed(
        SAMPLE / f"problems_topics_{SERVING_CATALOG_VERSION}.psv", taxonomy
    )
    if any(
        not p.tags or not p.concepts or p != catalog_by_id.get(p.problem_id)
        for p in topics
    ):
        raise ValueError("Serving entries differ from the sourced mapping seed.")
    sampled = mapping_sample(topics, set(eligible), **protocol["mapping_audit"])

    queries = frozen_queries(problems, protocol, taxonomy_path)
    rows = pool_rows(eligible, queries, **protocol["pooling"])
    rendered = render_rows(rows)
    covered_by_old_popularity = len(
        {
            int(key)
            for key in read_object(SAMPLE / "review_popularity_v1.json")["counts"]
        }
        & eligible.keys()
    )
    manifest = {
        "protocol": PROTOCOL,
        "frozen_on": protocol["frozen_on"],
        "catalog_version": SERVING_CATALOG_VERSION,
        "taxonomy_version": SERVING_TAXONOMY_VERSION,
        "eligible_count": len(eligible),
        "eligibility_rule": protocol["eligible_pool"],
        "pooling": protocol["pooling"],
        "queries_by_split": dict(Counter(q["split"] for q in queries)),
        "rows_by_split": dict(Counter(row["split"] for row in rows)),
        "method_scope": protocol["baseline_scope"],
        "popularity": {
            "status": "unavailable",
            "eligible_with_archived_submission_counts": covered_by_old_popularity,
            "reason": protocol["popularity"],
        },
        "mapping_audit": {
            **protocol["mapping_audit"],
            "sampled": len(sampled),
            "topic_seed_rows_checked": len(topics),
            "note": "Automated inventory and stratified sample. No human concept-check verdicts.",
        },
        "rubric": load_manifest(SAMPLE)["rubric"],
        "worksheet_sha256_before_review": worksheet_sha256(rendered),
        "source_sha256": {
            "protocol": text_sha256(PROTOCOL_FILE),
            "catalog": text_sha256(catalog_path),
            "taxonomy": text_sha256(taxonomy_path),
            "query_source": text_sha256(SAMPLE / protocol["query_source"]),
            "ranker_configuration": text_sha256(SAMPLE / "review_rankers_v1.json"),
            "oracle_input": text_sha256(SAMPLE / "review_oracle_concepts_v1.json"),
        },
    }
    if directory.exists():
        raise FileExistsError(
            "Familiar review already exists. Preserve it or use a new directory."
        )
    with TemporaryDirectory(dir=directory.parent) as temporary:
        bundle = Path(temporary) / "bundle"
        bundle.mkdir()
        write_json(
            bundle / RANKINGS,
            {"eligible_problem_ids": list(eligible), "queries": queries},
        )
        urls = {
            row[
                "problem_id"
            ]: f"https://leetcode.com/problems/{problem_slug(eligible[int(row['problem_id'])])}/"
            for row in rows
        }
        write_json(bundle / URLS, urls)
        (bundle / WORKSHEET).write_bytes(rendered.encode("utf-8"))
        write_audit(bundle / AUDIT, sampled)
        manifest["input_sha256"] = {
            filename: text_sha256(bundle / filename) for filename in (RANKINGS, URLS)
        }
        write_json(bundle / MANIFEST, manifest)
        bundle.rename(directory)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, required=True, help="CSV path relative to data/raw"
    )
    parser.add_argument("--directory", type=Path, default=RAW / "familiar_review_v1")
    args = parser.parse_args()
    try:
        source = (RAW / args.source).resolve()
        directory = args.directory.resolve()
        raw = RAW.resolve()
        if (
            args.source.is_absolute()
            or raw not in source.parents
            or raw not in directory.parents
        ):
            raise ValueError(
                "Read export and write the review bundle only under data/raw."
            )
        manifest = prepare(source, directory)
        print(
            json.dumps(
                {
                    "directory": str(directory),
                    "eligible": manifest["eligible_count"],
                    "queries": manifest["queries_by_split"],
                    "rows": manifest["rows_by_split"],
                    "mapping_audit": manifest["mapping_audit"]["sampled"],
                    "popularity": manifest["popularity"],
                },
                indent=2,
            )
        )
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
