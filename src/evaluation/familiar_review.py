"""Freeze and score a local familiar-problem evaluation without re-running rankers."""

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from random import Random

from src.data.models import Problem
from src.evaluation.provenance import text_sha256
from src.evaluation.review import GRADE, NOTES
from src.evaluation.review_metrics import score_ranking, summarize

MANIFEST = "manifest.json"
WORKSHEET = "ranking_review.csv"
RANKINGS = "frozen_rankings.json"
URLS = "problem_urls.json"
AUDIT = "mapping_audit.csv"
PROTOCOL = "familiar-pooled-review-v1"


def write_json(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


def load_bundle(directory: Path) -> dict:
    manifest = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    if manifest["protocol"] != PROTOCOL:
        raise ValueError("Unknown familiar review protocol.")
    for filename in (RANKINGS, URLS):
        if text_sha256(directory / filename) != manifest["input_sha256"][filename]:
            raise ValueError(
                f"Frozen familiar-review input checksum changed: {filename}"
            )
    return manifest


def worksheet_sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def pool_rows(
    eligible: dict[int, Problem],
    queries: list[dict],
    *,
    seed: int,
    top_k: int,
    random_controls_per_query: int,
) -> list[dict[str, str]]:
    """Use the union of each method's raw top K and uniform out-of-pool controls."""
    rng = Random(seed)
    rows = []
    for query in queries:
        candidates = {
            identifier
            for ranking in query["methods"].values()
            for identifier in ranking[:top_k]
        }
        available = sorted(eligible.keys() - candidates)
        candidates.update(
            rng.sample(available, min(random_controls_per_query, len(available)))
        )
        ordered = sorted(candidates)
        rng.shuffle(ordered)
        for identifier in ordered:
            problem = eligible[identifier]
            rows.append(
                {
                    "query_id": query["id"],
                    "split": query["split"],
                    "query": query["text"],
                    "problem_id": str(identifier),
                    "title": problem.title,
                    "difficulty": problem.difficulty,
                    GRADE: "",
                    NOTES: "",
                }
            )
    return rows


def mapping_sample(
    topics: tuple[Problem, ...],
    eligible: set[int],
    *,
    seed: int,
    n_per_difficulty: int,
    required_concepts: list[str],
) -> list[Problem]:
    """Sample familiar additions by difficulty, including each added taxonomy area."""
    rng = Random(seed)
    candidates = [p for p in topics if p.problem_id in eligible]
    chosen = []
    chosen_ids: set[int] = set()
    for concept in required_concepts:
        matches = [
            p
            for p in candidates
            if concept in p.concepts and p.problem_id not in chosen_ids
        ]
        if not matches:
            raise ValueError(
                f"Missing a familiar example for mapping audit concept {concept}."
            )
        problem = rng.choice(matches)
        chosen.append(problem)
        chosen_ids.add(problem.problem_id)
    for difficulty in ("Easy", "Medium", "Hard"):
        same_level = [p for p in candidates if p.difficulty == difficulty]
        count = n_per_difficulty - sum(p.difficulty == difficulty for p in chosen)
        chosen.extend(
            rng.sample([p for p in same_level if p.problem_id not in chosen_ids], count)
        )
    rng.shuffle(chosen)
    return chosen


def score_bundle(
    rankings: dict,
    rows: list[dict[str, str]],
    *,
    top_k: int,
    split_names: tuple[str, ...] = ("development", "test"),
) -> dict:
    eligible = set(rankings["eligible_problem_ids"])
    grouped: dict[str, dict[int, int]] = defaultdict(dict)
    frozen_queries = {query["id"]: query for query in rankings["queries"]}
    for row in rows:
        query_id, identifier = row["query_id"], int(row["problem_id"])
        query = frozen_queries.get(query_id)
        if query is None or (row["split"], row["query"]) != (
            query["split"],
            query["text"],
        ):
            raise ValueError(
                "Worksheet query or split differs from the frozen rankings."
            )
        if identifier not in eligible or identifier in grouped[query_id]:
            raise ValueError(
                "Worksheet has a duplicate or ineligible problem for a query."
            )
        grouped[query_id][identifier] = int(row[GRADE])
    if grouped.keys() != frozen_queries.keys():
        raise ValueError("Worksheet and frozen rankings must cover the same queries.")

    scored = []
    for query in rankings["queries"]:
        relevance = grouped[query["id"]]
        methods = {}
        for name, ids in query["methods"].items():
            if len(set(ids)) != len(ids) or set(ids) - eligible:
                raise ValueError(f"Invalid eligible ranking for {query['id']}: {name}")
            if set(ids[:top_k]) - relevance.keys():
                raise ValueError(
                    f"Missing pooled top results for {query['id']}: {name}"
                )
            methods[name] = score_ranking(ids, relevance)
        scored.append(
            {
                "query_id": query["id"],
                "split": query["split"],
                "judged_candidates": len(relevance),
                "judged_positives": sum(grade > 0 for grade in relevance.values()),
                "methods": methods,
            }
        )
    splits = {}
    for split in split_names:
        purpose = "diagnostics only" if split == "development" else "held-out evidence"
        selected = [query for query in scored if query["split"] == split]
        if not selected:
            raise ValueError(f"No {split} queries.")
        splits[split] = {"purpose": purpose, **summarize(selected)}
    return {"queries": scored, "splits": splits}
