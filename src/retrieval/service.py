"""Load the persisted knowledge index and models for serving grounded hints."""

from collections.abc import Sequence
from pathlib import Path

from src.data.models import Problem
from src.data.validation import load_serving_taxonomy
from src.mentor.grounded import GroundedRetriever
from src.retrieval.corpus import build_corpus
from src.retrieval.embeddings import DEFAULT_EMBEDDING_MODEL, FastEmbedEmbedder
from src.retrieval.hybrid import FastEmbedReranker
from src.retrieval.index import KnowledgeIndex
from src.retrieval.routing import TitleLinker

INDEX_SUBDIR = "data/index/knowledge-v1"
MODEL_SUBDIR = "data/models"
NOTES_SUBDIR = "data/knowledge/concept_notes"


def load_grounded_retriever(root: Path, problems: Sequence[Problem]) -> GroundedRetriever:
    """Load the saved index, refusing it if sources changed (run `make index`)."""
    chunks = build_corpus(root / NOTES_SUBDIR, problems, load_serving_taxonomy(root))
    cache = str(root / MODEL_SUBDIR)
    index = KnowledgeIndex.load(
        root / INDEX_SUBDIR,
        FastEmbedEmbedder(DEFAULT_EMBEDDING_MODEL, cache_dir=cache),
        expected_chunks=chunks,
    )
    return GroundedRetriever(index, FastEmbedReranker(cache_dir=cache), TitleLinker(problems))
