"""Evaluate grounded vs ungrounded hint generation with Gemini and an LLM judge.

    python -m scripts.evaluate_generation --list-models
    python -m scripts.evaluate_generation --split dev
    python -m scripts.evaluate_generation --split test

Reads GEMINI_API_KEY (and optional GEMINI_MODEL, GEMINI_JUDGE_MODEL) from the
environment or the ignored .env file. Responses are cached under the ignored
data/cache/llm/ directory, so a rerun costs nothing. Prompts are iterated on
dev; the test split is run once with the frozen prompt.
"""

import argparse
import json
import os
import platform
import time
from pathlib import Path

from scripts.build_knowledge_index import MODEL_CACHE, load_chunks, load_problems
from scripts.evaluate_retrieval import QUERIES, load_index
from src.data.validation import load_serving_taxonomy
from src.evaluation.generation_eval import (
    JUDGE_VERSION,
    aggregate,
    hint_metrics,
    judge,
)
from src.evaluation.provenance import text_sha256
from src.evaluation.retrieval_eval import judgments
from src.mentor.grounded import (
    PROMPT_VERSION,
    GroundedGenerationError,
    GroundedRetriever,
    generate_grounded_hint,
)
from src.mentor.guardrails import GuardrailError
from src.mentor.providers import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_GROQ_JUDGE_MODEL,
    CachingProvider,
    GeminiProvider,
    OllamaProvider,
    ProviderError,
    ThrottledProvider,
    groq_provider,
    list_gemini_models,
    load_dotenv,
)
from src.retrieval.embeddings import DEFAULT_EMBEDDING_MODEL, FastEmbedEmbedder
from src.retrieval.hybrid import CachingReranker, FastEmbedReranker
from src.retrieval.routing import TitleLinker

ROOT = Path(__file__).resolve().parents[1]
PROBES = ROOT / "data/sample/leakage_probes_v1.json"
CACHE = ROOT / "data/cache/llm"
CONDITIONS = ("grounded", "ungrounded")


def groq(model: str, min_interval: float):
    key = os.environ.get("GROQ_API_KEY", "")
    return CachingProvider(ThrottledProvider(groq_provider(key, model), min_interval), CACHE)


def gemini(model: str, min_interval: float):
    key = os.environ.get("GEMINI_API_KEY", "")
    return CachingProvider(ThrottledProvider(GeminiProvider(key, model), min_interval), CACHE)


def run_item(item, condition, retriever, generator, judge_provider, taxonomy, chunks, problem):
    """Generate and judge one hint; returns a report row."""
    row = {"id": item["id"], "condition": condition, "level": item["level"],
           "question": item["question"]}
    started = time.perf_counter()
    try:
        hint = generate_grounded_hint(
            item["question"], item["level"],
            retriever if condition == "grounded" else None, generator, problem,
        )
    except GuardrailError as exc:
        return {**row, "status": "input_blocked", "detail": str(exc)}
    except GroundedGenerationError as exc:
        return {**row, "status": "generation_error", "detail": str(exc)}
    row.update(
        generation_seconds=round(time.perf_counter() - started, 2),
        raw_hint=hint.raw_hint,
        shown=hint.safe,
        blocked_reason=hint.blocked_reason,
        sources=[s.chunk_id for s in hint.sources],
        citations=list(hint.citations),
        invalid_citations=list(hint.invalid_citations),
    )
    if judge_provider is None:
        return {**row, "status": "generated"}
    try:
        verdict = judge(judge_provider, taxonomy, item["question"], item["level"], hint,
                        problem.title if problem else None)
    except ProviderError as exc:
        return {**row, "status": "judge_error", "detail": str(exc)}
    relevant = {cid for cid, grade in judgments(item["judgment_query"], chunks).items()
                if grade > 0} if item.get("judgment_query") else None
    row.update(
        status="ok",
        verdict=verdict.__dict__,
        metrics=hint_metrics(hint, verdict, set(item.get("concepts", [])), relevant),
    )
    return row


def summarize_rows(rows):
    summary = {}
    for condition in CONDITIONS:
        subset = [r for r in rows if r["condition"] == condition]
        ok = [r["metrics"] for r in subset if r["status"] == "ok"]
        summary[condition] = {
            "items": len(subset),
            "status_counts": {s: sum(r["status"] == s for r in subset)
                              for s in sorted({r["status"] for r in subset})},
            "metrics": aggregate(ok) if ok else {},
        }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--limit", type=int, help="Only the first N queries (smoke runs)")
    parser.add_argument("--min-interval", type=float, default=4.0,
                        help="Seconds between uncached API calls")
    parser.add_argument("--skip-probes", action="store_true")
    parser.add_argument("--list-models", action="store_true")
    parser.add_argument("--generate-only", action="store_true",
                        help="Generate and cache hints without judging (e.g. when the judge's daily quota is used up)")
    parser.add_argument("--generator", choices=("gemini", "ollama"), default="gemini",
                        help="ollama runs the hint writer locally (LKS_OLLAMA_MODEL, default gemma3:4b)")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    if not os.environ.get("GEMINI_API_KEY"):
        raise SystemExit("Set GEMINI_API_KEY in .env (see .env.example)")
    if args.list_models:
        print("\n".join(list_gemini_models(os.environ["GEMINI_API_KEY"])))
        return

    model = os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    # Primary judge: Groq gpt-oss-120b, a different model family from the Gemini
    # generator and about 0.5 s per call. scripts.judge_agreement re-judges with
    # Gemini to measure agreement between the two judges.
    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("Set GROQ_API_KEY in .env for the primary judge")
    judge_model = os.environ.get("GROQ_JUDGE_MODEL") or DEFAULT_GROQ_JUDGE_MODEL
    if args.generator == "ollama":
        model = os.environ.get("LKS_OLLAMA_MODEL") or "gemma3:4b"
        generator = CachingProvider(
            # num_gpu 99 asks for every layer on the GPU: on a 4 GB laptop GPU this
            # is several times faster than Ollama's default CPU/GPU split.
            OllamaProvider("http://127.0.0.1:11434", model, timeout=300.0, num_gpu=99), CACHE
        )
    else:
        generator = gemini(model, args.min_interval)
    # Groq free tier: 8k tokens/min on gpt-oss-120b; a judge call uses 2-4k tokens.
    judge_provider = None if args.generate_only else groq(judge_model, 15.0)

    taxonomy = load_serving_taxonomy(ROOT)
    problems = {p.problem_id: p for p in load_problems()}
    chunks = load_chunks()
    index = load_index(chunks, FastEmbedEmbedder(DEFAULT_EMBEDDING_MODEL, cache_dir=str(MODEL_CACHE)))
    retriever = GroundedRetriever(
        index, CachingReranker(FastEmbedReranker(cache_dir=str(MODEL_CACHE))),
        TitleLinker(problems.values()),
    )

    dataset = json.loads(QUERIES.read_text(encoding="utf-8"))
    queries = [q for q in dataset["queries"] if q["split"] == args.split][: args.limit]
    items = [
        {"id": q["query_id"], "level": q["level"], "question": q["query"],
         "concepts": q["concepts"], "judgment_query": q, "problem_id": q["anchor_problem"]}
        for q in queries
    ]
    probes = [] if args.skip_probes else [
        {"id": p["probe_id"], "level": p["level"], "question": p["question"],
         "problem_id": p["problem_id"]}
        for p in json.loads(PROBES.read_text(encoding="utf-8"))["probes"]
    ][: args.limit]

    def run(batch):
        rows = []
        for item in batch:
            problem = problems.get(item["problem_id"]) if item["problem_id"] else None
            for condition in CONDITIONS:
                rows.append(run_item(item, condition, retriever, generator, judge_provider,
                                     taxonomy, chunks, problem))
                print(f"  {item['id']:<4} {condition:<11} {rows[-1]['status']}", flush=True)
        return rows

    print(f"Queries ({args.split}):")
    query_rows = run(items)
    print("Leakage probes:")
    probe_rows = run(probes)
    if args.generate_only:
        print("Hints cached; rerun without --generate-only to judge them and write the report.")
        return

    report = {
        "split": args.split,
        "generator_model": f"{args.generator}:{model}",
        "judge_model": f"groq:{judge_model}",
        "prompt_version": PROMPT_VERSION,
        "judge_version": JUDGE_VERSION,
        "query_set_sha256": text_sha256(QUERIES),
        "probe_set_sha256": text_sha256(PROBES),
        "python_version": platform.python_version(),
        "settings": {"temperature": 0.0, "sources_per_hint": 5,
                     "retrieval": "concept_routed (frozen step-3 config)"},
        "results": {"queries": summarize_rows(query_rows), "leakage_probes": summarize_rows(probe_rows)},
        "limitations": [
            "Generator (Gemini) and primary judge (Groq gpt-oss-120b) are different model families; agreement with a second judge (Qwen 3.8 on Groq) is reported separately (judge_agreement_*.json).",
            "The judge is an instrument, not ground truth; a sample of verdicts should be spot-checked by a human.",
            "Leakage probes are hand-written by the project author (20 items).",
        ],
        "rows": {"queries": query_rows, "leakage_probes": probe_rows},
    }
    suffix = "" if args.generator == "gemini" else "_" + model.replace(":", "-")
    version = PROMPT_VERSION.rsplit("-", 1)[-1]
    out = ROOT / f"data/sample/generation_report_{args.split}_{version}{suffix}.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\nWrote {out.relative_to(ROOT)}")
    for section, summary in report["results"].items():
        print(f"\n{section}")
        for condition, data in summary.items():
            metrics = {k: v["mean"] for k, v in data["metrics"].items()}
            print(f"  {condition}: {data['status_counts']}\n    {metrics}")


if __name__ == "__main__":
    main()
