"""Build the local knowledge index used by retrieval-augmented hints.

    python -m scripts.build_knowledge_index
    python -m scripts.build_knowledge_index --query "next greater element" --level 2

The first run downloads the embedding model (about 70 MB) into
``data/models/``; later runs are offline. Output goes to the ignored
``data/index/`` directory and is rebuilt from tracked sources at any time.
"""

import argparse
import json
from pathlib import Path

from src.data.catalog import read_json
from src.data.models import SERVING_CATALOG_VERSION, SERVING_TAXONOMY_VERSION
from src.data.validation import load_serving_taxonomy
from src.retrieval.corpus import build_corpus
from src.retrieval.embeddings import (
    DEFAULT_EMBEDDING_MODEL,
    FastEmbedEmbedder,
    HashingEmbedder,
)
from src.retrieval.index import KnowledgeIndex, SearchFilter

ROOT = Path(__file__).resolve().parents[1]
NOTES_DIR = ROOT / "data/knowledge/concept_notes"
INDEX_DIR = ROOT / "data/index/knowledge-v1"
MODEL_CACHE = ROOT / "data/models"


def load_problems():
    return read_json(
        ROOT / f"data/sample/catalog_{SERVING_CATALOG_VERSION}.json",
        load_serving_taxonomy(ROOT),
        version=SERVING_CATALOG_VERSION,
        taxonomy_version=SERVING_TAXONOMY_VERSION,
    )


def load_chunks():
    return build_corpus(NOTES_DIR, load_problems(), load_serving_taxonomy(ROOT))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default=DEFAULT_EMBEDDING_MODEL)
    parser.add_argument(
        "--hashing", action="store_true", help="Offline hashing embedder (smoke test only)"
    )
    parser.add_argument("--out", type=Path, default=INDEX_DIR)
    parser.add_argument("--query", help="Run one BM25 and dense search after building")
    parser.add_argument("--level", type=int, default=4, help="Max hint level for --query")
    args = parser.parse_args()

    chunks = load_chunks()
    embedder = (
        HashingEmbedder()
        if args.hashing
        else FastEmbedEmbedder(args.model, cache_dir=str(MODEL_CACHE))
    )
    index = KnowledgeIndex.build(chunks, embedder)
    manifest = index.save(args.out)
    print(json.dumps(manifest, indent=2))

    if args.query:
        search_filter = SearchFilter(max_hint_level=args.level)
        for label, hits in (
            ("BM25", index.search_bm25(args.query, 5, search_filter)),
            ("Dense", index.search_dense(args.query, 5, search_filter)),
        ):
            print(f"\n{label} top 5 for {args.query!r} (hint level <= {args.level}):")
            for hit in hits:
                print(f"  {hit.rank}. {hit.score:6.3f}  {hit.chunk.chunk_id}")


if __name__ == "__main__":
    main()
