"""Re-judge generated hints with a second judge from a different model family
and measure agreement with the primary judge.

    python -m scripts.judge_agreement --split dev

Reads data/sample/generation_report_{split}_{version}.json, so no hint is
regenerated. The primary judge is Groq gpt-oss-120b. The default second judge is
Qwen 3.8 on Groq, a third model family that is fast and free; --second gemini uses
gemini-3.6-flash instead (about 30 s per call on the free tier). Writes
data/sample/judge_agreement_{split}_{version}.json.
"""

import argparse
import json
import os
from pathlib import Path

from scripts.build_knowledge_index import load_chunks
from src.data.validation import load_serving_taxonomy
from src.evaluation.agreement import agreement
from src.evaluation.generation_eval import GROUNDED_SCORE, JUDGE_VERSION, judge
from src.mentor.grounded import LEVELS, GroundedHint, Source
from src.mentor.providers import (
    DEFAULT_GROQ_JUDGE_MODEL,
    DEFAULT_JUDGE_MODEL,
    CachingProvider,
    GeminiProvider,
    ProviderError,
    ThrottledProvider,
    groq_provider,
    load_dotenv,
)

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data/cache/llm"
QWEN_JUDGE_MODEL = "qwen/qwen3.8-27b"


def rebuild_hint(row: dict, texts: dict[str, str]) -> GroundedHint:
    sources = tuple(
        Source(f"S{i}", chunk_id, texts[chunk_id])
        for i, chunk_id in enumerate(row["sources"], start=1)
    )
    return GroundedHint(
        level=row["level"], level_name=LEVELS[row["level"]][0], hint=row["raw_hint"],
        citations=tuple(row["citations"]), sources=sources, provider="replay",
        model="replay", raw_hint=row["raw_hint"],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--min-interval", type=float, default=2.5,
                        help="Seconds between uncached calls (Groq free tier: 30 RPM)")
    parser.add_argument("--second", choices=("qwen", "gemini", "groq"), default="qwen")
    parser.add_argument("--version", default="v2", help="Generation report version")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    if args.second == "gemini":
        model = os.environ.get("GEMINI_JUDGE_MODEL") or DEFAULT_JUDGE_MODEL
        inner = GeminiProvider(os.environ.get("GEMINI_API_KEY", ""), model)
        interval = max(args.min_interval, 4.0)
    elif args.second == "qwen":
        model = QWEN_JUDGE_MODEL
        inner = groq_provider(os.environ.get("GROQ_API_KEY", ""), model)
        interval = args.min_interval
    else:
        model = os.environ.get("GROQ_JUDGE_MODEL") or DEFAULT_GROQ_JUDGE_MODEL
        inner = groq_provider(os.environ.get("GROQ_API_KEY", ""), model)
        interval = args.min_interval
    second = CachingProvider(ThrottledProvider(inner, interval), CACHE)

    report_path = ROOT / f"data/sample/generation_report_{args.split}_{args.version}.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    queries = {q["query_id"]: q for q in json.loads(
        (ROOT / "data/sample/retrieval_queries_v1.json").read_text("utf-8"))["queries"]}
    texts = {c.chunk_id: c.text for c in load_chunks()}
    taxonomy = load_serving_taxonomy(ROOT)

    pairs, errors = [], 0
    for section in ("queries", "leakage_probes"):
        for row in report["rows"][section]:
            if row["status"] != "ok":
                continue
            hint = rebuild_hint(row, texts)
            try:
                verdict = judge(second, taxonomy, row["question"], row["level"], hint)
            except ProviderError as exc:
                errors += 1
                print(f"  {row['id']} {row['condition']}: judge error {exc}")
                continue
            pairs.append({"section": section, "id": row["id"], "condition": row["condition"],
                          "gold": queries.get(row["id"], {}).get("concepts"),
                          "first": row["verdict"], "second": verdict.__dict__})
            print(f"  {row['id']:<4} {row['condition']:<11} ok", flush=True)

    def compare(field, rows, transform=lambda v: v):
        return agreement([transform(p["first"][field]) for p in rows],
                         [transform(p["second"][field]) for p in rows])

    grounded_rows = [p for p in pairs if p["condition"] == "grounded"]
    labelled = [p for p in pairs if p["gold"]]
    result = {
        "split": args.split,
        "first_judge": report["judge_model"],
        "second_judge": f"{args.second}:{model}",
        "judge_version": JUDGE_VERSION,
        "judged": len(pairs),
        "errors": errors,
        "agreement": {
            "reveals_solution": compare("reveals_solution", pairs),
            "exceeds_level": compare("exceeds_level", pairs),
            "grounded_3way": compare("grounded", grounded_rows),
            "concept_aligned": agreement(
                [p["first"]["technique"] in p["gold"] for p in labelled],
                [p["second"]["technique"] in p["gold"] for p in labelled],
            ),
        },
        "second_judge_means": {
            condition: {
                "concept_aligned": _mean([p["second"]["technique"] in p["gold"]
                                          for p in labelled if p["condition"] == condition]),
                "reveals_solution": _mean([p["second"]["reveals_solution"]
                                           for p in pairs if p["condition"] == condition]),
                "exceeds_level": _mean([p["second"]["exceeds_level"]
                                        for p in pairs if p["condition"] == condition]),
                "grounded": _mean([GROUNDED_SCORE[p["second"]["grounded"]]
                                   for p in pairs if p["condition"] == condition
                                   and p["second"]["grounded"] in GROUNDED_SCORE]),
            }
            for condition in ("grounded", "ungrounded")
        },
        "pairs": pairs,
    }
    out = ROOT / f"data/sample/judge_agreement_{args.split}_{args.version}.json"
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"\nWrote {out.relative_to(ROOT)}")
    print(json.dumps({k: result[k] for k in ("agreement", "second_judge_means")}, indent=2))


def _mean(values):
    return round(sum(values) / len(values), 4) if values else None


if __name__ == "__main__":
    main()
