"""Okapi BM25 over chunk text: the lexical baseline for retrieval evaluation.

Implemented here (about 60 lines) rather than imported so tokenisation and
scoring are fully inspectable and deterministic.
"""

import math
import re
from collections import Counter
from collections.abc import Sequence

import numpy as np

_TOKEN = re.compile(r"[a-z0-9]+")
_STOPWORD_TEXT = (
    "a an and are as at be by can do does for from has have how i if in into is it "
    "its me my of on or so than that the then this to was we what when where which "
    "while who why will with you your"
)
STOPWORDS = frozenset(_STOPWORD_TEXT.split())


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.casefold()) if t not in STOPWORDS]


class BM25Index:
    """Okapi BM25 with the common defaults k1=1.5, b=0.75."""

    def __init__(self, documents: Sequence[str], k1: float = 1.5, b: float = 0.75):
        if not documents:
            raise ValueError("BM25 needs at least one document")
        self.k1, self.b = k1, b
        self._tfs = [Counter(tokenize(doc)) for doc in documents]
        self._lengths = np.array([sum(tf.values()) for tf in self._tfs], dtype=float)
        self._avg_length = float(self._lengths.mean()) or 1.0
        df: Counter[str] = Counter()
        for tf in self._tfs:
            df.update(tf.keys())
        n = len(documents)
        # BM25+ style floor keeps idf positive for terms in most documents.
        self._idf = {
            term: math.log(1 + (n - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def __len__(self) -> int:
        return len(self._tfs)

    def scores(self, query: str) -> np.ndarray:
        """Score every document; zero means no query term matched."""
        terms = tokenize(query)
        result = np.zeros(len(self._tfs))
        norm = self.k1 * (1 - self.b + self.b * self._lengths / self._avg_length)
        for term in set(terms):
            idf = self._idf.get(term)
            if idf is None:
                continue
            tf = np.array([doc_tf.get(term, 0) for doc_tf in self._tfs], dtype=float)
            result += idf * tf * (self.k1 + 1) / (tf + norm)
        return result
