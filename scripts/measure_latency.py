"""Time uncached grounded hints end to end (retrieval + generation + checks).

    python -m scripts.measure_latency --generator gemini
    python -m scripts.measure_latency --generator ollama

Uses the first N test queries and calls the provider directly, bypassing the
response cache, so every call is a real request. Writes
data/sample/latency_test_{generator}.json.
"""

import argparse
import json
import os
import platform
import statistics
import time
from pathlib import Path

from scripts.build_knowledge_index import MODEL_CACHE, load_chunks, load_problems
from scripts.evaluate_retrieval import QUERIES, load_index
from src.mentor.grounded import (
    PROMPT_VERSION,
    GroundedGenerationError,
    GroundedRetriever,
    generate_grounded_hint,
)
from src.mentor.providers import (
    DEFAULT_GEMINI_MODEL,
    GeminiProvider,
    OllamaProvider,
    ProviderError,
    load_dotenv,
)
from src.retrieval.embeddings import DEFAULT_EMBEDDING_MODEL, FastEmbedEmbedder
from src.retrieval.hybrid import CachingReranker, FastEmbedReranker
from src.retrieval.routing import TitleLinker

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--generator", choices=("gemini", "ollama"), required=True)
    parser.add_argument("--n", type=int, default=10)
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    if args.generator == "gemini":
        model = os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
        provider = GeminiProvider(os.environ.get("GEMINI_API_KEY", ""), model)
        pause = 4.0  # stay under the free tier's per-minute limit; not timed
    else:
        model = os.environ.get("LKS_OLLAMA_MODEL") or "gemma3:4b"
        provider = OllamaProvider("http://127.0.0.1:11434", model, timeout=300.0, num_gpu=99)
        pause = 0.0

    problems = {p.problem_id: p for p in load_problems()}
    index = load_index(load_chunks(), FastEmbedEmbedder(DEFAULT_EMBEDDING_MODEL, cache_dir=str(MODEL_CACHE)))
    retriever = GroundedRetriever(
        index, CachingReranker(FastEmbedReranker(cache_dir=str(MODEL_CACHE))),
        TitleLinker(problems.values()),
    )
    queries = [q for q in json.loads(QUERIES.read_text("utf-8"))["queries"]
               if q["split"] == "test"][: args.n]
    # Warm-up call (model load, connection setup) is excluded from timing.
    warm = queries[0]
    try:
        generate_grounded_hint(warm["query"], warm["level"], retriever, provider,
                               problems.get(warm["anchor_problem"]))
    except (GroundedGenerationError, ProviderError):
        pass

    rows = []
    for q in queries:
        started = time.perf_counter()
        try:
            generate_grounded_hint(q["query"], q["level"], retriever, provider,
                                   problems.get(q["anchor_problem"]))
            status = "ok"
        except (GroundedGenerationError, ProviderError) as exc:
            status = type(exc).__name__
        rows.append({"id": q["query_id"], "status": status,
                     "seconds": round(time.perf_counter() - started, 2)})
        print(f"  {q['query_id']:<4} {status:<24} {rows[-1]['seconds']}s", flush=True)
        time.sleep(pause)

    ok = [r["seconds"] for r in rows if r["status"] == "ok"]
    result = {
        "generator_model": f"{args.generator}:{model}",
        "prompt_version": PROMPT_VERSION,
        "python_version": platform.python_version(),
        "machine": "Ryzen 5 5600H, RTX 3050 Laptop 4 GB, 8 GB RAM" if args.generator == "ollama"
        else "Gemini API free tier, called from the same laptop",
        "n": len(rows),
        "ok": len(ok),
        "median_seconds": round(statistics.median(ok), 2) if ok else None,
        "min_seconds": min(ok, default=None),
        "max_seconds": max(ok, default=None),
        "rows": rows,
    }
    out = ROOT / f"data/sample/latency_test_{args.generator}.json"
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"\nWrote {out.relative_to(ROOT)}: median {result['median_seconds']} s, {len(ok)}/{len(rows)} ok")


if __name__ == "__main__":
    main()
